#!/usr/bin/env python3
"""
Veille de la doc publique du Scheduler API : détecter un changement AVANT qu'un client ne le découvre en prod.

La doc readme.io publie, dans la version Markdown de chaque page de référence (`<page>.md`), la définition
OpenAPI OFFICIELLE de l'API. Ce script la récupère et la compare, schéma par schéma, à celle du skill
(reference/openapi-v1.json, elle-même vérifiée identique au validateur par test_openapi.py) :
  * champs ajoutés / supprimés, champs obligatoires, valeurs d'énumération ;
  * chemins (/v1/schedule, /v1/geocode), serveur, codes de réponse ;
  * pages inaccessibles.
Comparaison exacte (pas d'heuristique) : un écart signalé est un vrai changement de la doc.

Usage :
    python3 doc_watch.py                       # réseau requis ; code 1 si écart
    python3 doc_watch.py --md rapport.md       # rapport Markdown (GitHub Action)
    python3 doc_watch.py --save DOSSIER        # enregistre aussi les OpenAPI officiels (vendor-docs/)
    python3 doc_watch.py --files a.md b.md     # pages .md locales (tests)
"""
import argparse
import json
import os
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_openapi  # noqa: E402

BASE = "https://scheduler-json-api.readme.io/reference/"
SPEC_PAGES = {"schedule": BASE + "post_schedule.md", "geocode": BASE + "post_geocode.md"}
OTHER_PAGES = [BASE + "quick-start.md", BASE + "api-keys.md"]


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "FSM-API-Copilote doc_watch"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", errors="replace")


def extract_openapi(markdown):
    """Bloc ```json contenant "openapi" dans la page Markdown readme.io -> dict."""
    i = markdown.find('"openapi"')
    if i < 0:
        raise ValueError("aucune définition OpenAPI dans la page")
    start = markdown.rfind("```", 0, i)
    end = markdown.find("```", i)
    return json.loads(markdown[markdown.find("\n", start) + 1:end])


def norm(name):
    return name[4:] if name.startswith("JSON") else name


def compare(official_specs, ours=None):
    """official_specs : liste de dicts OpenAPI officiels. -> liste d'écarts (texte)."""
    ours = ours or build_openapi.openapi()
    mine = ours["components"]["schemas"]
    diffs = []
    for spec in official_specs:
        for url in [s.get("url") for s in spec.get("servers", [])]:
            if url not in [s["url"] for s in ours["servers"]]:
                diffs.append(f"serveur : `{url}` (skill : {ours['servers'][0]['url']})")
        for path, ops in spec.get("paths", {}).items():
            if path not in ours["paths"]:
                diffs.append(f"chemin officiel absent du skill : `{path}`")
                continue
            for method, op in ops.items():
                mo = ours["paths"][path].get(method)
                if not mo:
                    diffs.append(f"méthode `{method.upper()} {path}` absente du skill")
                    continue
                a, b = set(op.get("responses", {})), set(mo.get("responses", {}))
                if a != b:
                    diffs.append(f"`{path}` codes de réponse : doc {sorted(a)} / skill {sorted(b)}")
        for name, sch in spec.get("components", {}).get("schemas", {}).items():
            n = norm(name)
            if n not in mine:
                diffs.append(f"schéma officiel inconnu du skill : `{name}`")
                continue
            m = mine[n]
            pa, pb = set(sch.get("properties", {})), set(m.get("properties", {}))
            if pa - pb:
                diffs.append(f"`{name}` : NOUVEAUX champs dans la doc : {', '.join(sorted(pa - pb))}")
            if pb - pa:
                diffs.append(f"`{name}` : champs du skill ABSENTS de la doc : {', '.join(sorted(pb - pa))}")
            for f in sorted(pa & pb):
                a, b = sch["properties"][f], m["properties"][f]
                if "$ref" in a or "$ref" in b or "type" not in a:
                    continue
                ta, tb = a.get("type"), b.get("type")
                fa, fb = a.get("format"), b.get("format")
                fmt_diff = fa in ("duration", "date-time") and fa != fb
                if ta != tb or fmt_diff:
                    diffs.append(f"`{name}.{f}` : type doc {ta}{'/' + fa if fa else ''} / skill {tb}{'/' + fb if fb else ''}")
            ra, rb = set(sch.get("required", [])), set(m.get("required", []))
            if ra != rb:
                diffs.append(f"`{name}` : obligatoires doc {sorted(ra)} / skill {sorted(rb)}")
            if "enum" in sch and set(sch["enum"]) != set(m.get("enum", [])):
                diffs.append(f"`{name}` : valeurs doc {sch['enum']} / skill {m.get('enum')}")
    return sorted(set(diffs))


def render(diffs, failed, md=False):
    out = ["# Veille doc Nomadia Scheduler API", ""] if md else []
    if not diffs and not failed:
        out.append("✅ Aucun écart : l'OpenAPI officiel publié dans la doc est identique au schéma du skill.")
        return "\n".join(out)
    if failed:
        out.append("Pages inaccessibles (à vérifier à la main) :")
        out += [f"- {u} — {e}" for u, e in failed]
        out.append("")
    if diffs:
        out.append("Écarts entre l'OpenAPI officiel et le skill :")
        out += [f"- {d}" for d in diffs]
        out.append("")
    out.append("À faire : mettre à jour vendor-docs/, validate_payload.SCHEMA et build_openapi.py, "
               "puis `python install.py --check`.")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description="Veille de la doc publique (OpenAPI officiel).")
    ap.add_argument("--files", nargs="*", help="pages .md locales au lieu du réseau")
    ap.add_argument("--md")
    ap.add_argument("--save", help="dossier où enregistrer les OpenAPI officiels")
    a = ap.parse_args()
    specs, failed = [], []
    if a.files:
        for p in a.files:
            with open(p, encoding="utf-8") as f:
                specs.append(extract_openapi(f.read()))
    else:
        for key, url in SPEC_PAGES.items():
            try:
                spec = extract_openapi(fetch(url))
                specs.append(spec)
                if a.save:
                    os.makedirs(a.save, exist_ok=True)
                    with open(os.path.join(a.save, f"official-openapi-{key}.json"), "w", encoding="utf-8") as f:
                        json.dump(spec, f, ensure_ascii=False, indent=2)
            except Exception as e:  # noqa: BLE001
                failed.append((url, f"{type(e).__name__}: {e}"))
        for url in OTHER_PAGES:
            try:
                fetch(url)
            except Exception as e:  # noqa: BLE001
                failed.append((url, f"{type(e).__name__}: {e}"))
    diffs = compare(specs) if specs else []
    report = render(diffs, failed, md=bool(a.md))
    print(report)
    if a.md:
        with open(a.md, "w", encoding="utf-8") as f:
            f.write(report + "\n")
    return 1 if (diffs or failed) else 0


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    sys.exit(main())
