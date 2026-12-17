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

Elle surveille aussi TOUTES les pages de la doc (liste publiée dans llms.txt) : page nouvelle, modifiée
ou supprimée par rapport à la copie de référence (vendor-docs/current/), avec le diff exact du texte et la
liste des fichiers du skill qui mentionnent ce qui a changé (la check-list de mise à jour).

Usage :
    python3 doc_watch.py                       # réseau requis ; code 1 si écart, 3 si seule la référence manque
    python3 doc_watch.py --md rapport.md       # rapport Markdown (GitHub Action)
    python3 doc_watch.py --update-snapshot     # réécrit la référence (vendor-docs/current + empreintes du skill)
    python3 doc_watch.py --save DOSSIER        # enregistre aussi les OpenAPI officiels (vendor-docs/)
    python3 doc_watch.py --files a.md b.md     # pages .md locales (tests)
"""
import argparse
import difflib
import hashlib
import json
import os
import re
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_openapi  # noqa: E402

BASE = "https://scheduler-json-api.readme.io/reference/"
SPEC_PAGES = {"schedule": BASE + "post_schedule.md", "geocode": BASE + "post_geocode.md"}
OTHER_PAGES = [BASE + "quick-start.md", BASE + "api-keys.md"]
LLMS_TXT = "https://scheduler-json-api.readme.io/llms.txt"  # index officiel de toutes les pages de la doc
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SNAP_DIR = os.path.join(ROOT, "vendor-docs", "current")          # textes de référence (dépôt)
SNAP_HASHES = os.path.join(HERE, "..", "reference", "doc-snapshot.json")  # empreintes, livrées avec le skill
IGNORE_FILE = os.path.join(ROOT, "vendor-docs", "doc-watch-ignore.json")
# Fichiers du skill où chercher ce qui a changé (la check-list de mise à jour)
SKILL_FILES = ["skill/SKILL.md", "skill/troubleshooting.md", "skill/reference/entities.md",
               "skill/scripts/validate_payload.py", "skill/scripts/build_openapi.py", "skill/scripts/run.py",
               "skill/scripts/plan_map.py", "skill/scripts/csv_to_payload.py", "skill/ONBOARDING.md"]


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


# ---------------------------------------------------------------- toutes les pages : nouvelles, modifiées, supprimées
def discover_pages(text_llms):
    """URLs des pages listées dans llms.txt (liens Markdown vers des .md de la doc)."""
    urls = re.findall(r"\((https://scheduler-json-api\.readme\.io/[^)\s]+\.md)\)", text_llms)
    return list(dict.fromkeys(urls))


def slug(url):
    return url.rstrip("/").split("/")[-1].removesuffix(".md")


def ignore_lines():
    try:
        with open(IGNORE_FILE, encoding="utf-8") as f:
            return [re.compile(x) for x in json.load(f).get("ignore_lines", [])]
    except (OSError, ValueError):
        return []


def normalize(md, ignored=None):
    """Texte comparable : sans espaces de fin ni lignes datées (horodatage de publication = bruit)."""
    pats = [re.compile(r"(?i)^\s*(updated_?at|created_?at|last[ _-]?updated)\b")] + (ignored or [])
    lines = [ln.rstrip() for ln in md.replace("\r\n", "\n").split("\n")]
    return "\n".join(ln for ln in lines if not any(p.search(ln) for p in pats)).strip() + "\n"


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def page_changes(pages, snap_dir=SNAP_DIR):
    """pages : {url: texte normalisé}. -> (nouvelles, modifiées [(url, diff)], supprimées)."""
    new, changed, removed = [], [], []
    known = {f[:-3] for f in os.listdir(snap_dir) if f.endswith(".md")} if os.path.isdir(snap_dir) else set()
    for url, text in pages.items():
        path = os.path.join(snap_dir, slug(url) + ".md")
        if not os.path.exists(path):
            new.append(url)
            continue
        with open(path, encoding="utf-8") as f:
            old = f.read()
        if old != text:
            diff = list(difflib.unified_diff(old.splitlines(), text.splitlines(), "référence", "doc en ligne",
                                             lineterm="", n=1))
            changed.append((url, diff))
    removed = sorted(known - {slug(u) for u in pages})
    return new, changed, removed


def write_snapshot(pages, snap_dir=SNAP_DIR, hashes_path=SNAP_HASHES):
    os.makedirs(snap_dir, exist_ok=True)
    keep = {slug(u) for u in pages}
    for f in os.listdir(snap_dir):
        if f.endswith(".md") and f[:-3] not in keep:
            os.remove(os.path.join(snap_dir, f))
    for url, text in pages.items():
        with open(os.path.join(snap_dir, slug(url) + ".md"), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    with open(hashes_path, "w", encoding="utf-8") as f:
        json.dump({"_note": "Empreintes des pages de la doc publique au moment de cette version du skill "
                            "(nomadia update s'en sert pour dire si la doc a changé depuis).",
                   "pages": {u: digest(t) for u, t in sorted(pages.items())}}, f, ensure_ascii=False, indent=1)


def changed_terms(diffs, changed):
    """Identifiants touchés : champs cités dans les écarts OpenAPI + identifiants des lignes modifiées."""
    terms = set()
    for d in diffs:
        terms |= set(re.findall(r"`([A-Za-z_][\w.]*)`", d))
        terms |= {t.strip() for t in re.findall(r"[:]\s*([a-z_][a-z0-9_, ]+)$", d) for t in t.split(",")}
    for _u, diff in changed:
        for ln in diff:
            if ln[:1] in "+-" and not ln.startswith(("+++", "---")):
                terms |= set(re.findall(r"\b[a-z]+_[a-z0-9_]+\b", ln))          # champs snake_case
                terms |= set(re.findall(r"\b[A-Z][a-z]+(?:[A-Z][a-z]+){2,}\b", ln))  # codes de raison
                terms |= set(re.findall(r"\b[45]\d\d\b", ln))                    # codes HTTP
    return sorted(t for t in terms if t and len(t) > 2 and "." not in t)


def impact(terms, root=ROOT, files=SKILL_FILES, per_term=4):
    """{terme: ["fichier:ligne", ...]} : où le skill parle de ce qui a changé."""
    out = {}
    for t in terms:
        pat = re.compile(r"\b" + re.escape(t) + r"\b")
        hits = []
        for rel in files:
            try:
                with open(os.path.join(root, rel), encoding="utf-8") as f:
                    for i, ln in enumerate(f, 1):
                        if pat.search(ln):
                            hits.append(f"{rel}:{i}")
                            if len(hits) >= per_term:
                                break
            except OSError:
                continue
            if len(hits) >= per_term:
                break
        out[t] = hits
    return out


def render_pages(new, changed, removed, imp, first_run=False):
    out = []
    if first_run:
        out += ["Référence de la doc créée (première veille) : les pages suivantes sont désormais suivies.",
                *[f"- {u}" for u in new], ""]
        return out
    if new:
        out += ["Pages NOUVELLES dans la doc :", *[f"- {u}" for u in new], ""]
    if removed:
        out += ["Pages SUPPRIMÉES de la doc :", *[f"- {s}" for s in removed], ""]
    for url, diff in changed:
        out += [f"<details><summary>Page modifiée : {url}</summary>", "", "```diff", *diff[:120],
                *(["… (diff tronqué)"] if len(diff) > 120 else []), "```", "</details>", ""]
    if imp:
        out.append("Check-list : où le skill parle de ce qui a changé")
        for t, hits in imp.items():
            out.append(f"- [ ] `{t}` : " + (", ".join(hits) if hits else "**pas mentionné dans le skill** (à ajouter ?)"))
        out.append("")
    return out


def render(diffs, failed, md=False, extra=None):
    out = ["# Veille doc Nomadia Scheduler API", ""] if md else []
    if not diffs and not failed and not extra:
        out.append("✅ Aucun écart : l'OpenAPI officiel et toutes les pages de la doc sont identiques à la référence du skill.")
        return "\n".join(out)
    if failed:
        out.append("Pages inaccessibles (à vérifier à la main) :")
        out += [f"- {u} — {e}" for u, e in failed]
        out.append("")
    if diffs:
        out.append("Écarts entre l'OpenAPI officiel et le skill :")
        out += [f"- {d}" for d in diffs]
        out.append("")
    if extra:
        out += extra
    out.append("À faire : mettre à jour validate_payload.SCHEMA et build_openapi.py si l'API change, puis les "
               "fichiers de la check-list, puis `python install.py --check`. La référence (vendor-docs/current) "
               "est proposée à jour sur la branche de veille.")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description="Veille de la doc publique (OpenAPI officiel).")
    ap.add_argument("--files", nargs="*", help="pages .md locales au lieu du réseau")
    ap.add_argument("--md")
    ap.add_argument("--save", help="dossier où enregistrer les OpenAPI officiels")
    ap.add_argument("--update-snapshot", action="store_true",
                    help="après comparaison, réécrire la référence (vendor-docs/current + reference/doc-snapshot.json)")
    a = ap.parse_args()
    pages = {}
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
        urls = list(SPEC_PAGES.values()) + OTHER_PAGES
        try:
            urls = list(dict.fromkeys(discover_pages(fetch(LLMS_TXT)) + urls))
        except Exception as e:  # noqa: BLE001
            failed.append((LLMS_TXT, f"{type(e).__name__}: {e}"))
        ign = ignore_lines()
        for url in urls:
            try:
                pages[url] = normalize(fetch(url), ign)
            except Exception as e:  # noqa: BLE001
                failed.append((url, f"{type(e).__name__}: {e}"))
    diffs = compare(specs) if specs else []
    extra, first_run, page_drift = None, False, False
    if pages:
        first_run = not os.path.isdir(SNAP_DIR) or not any(f.endswith(".md") for f in os.listdir(SNAP_DIR))
        new, changed, removed = page_changes(pages)
        page_drift = bool(new or changed or removed) and not first_run
        imp = impact(changed_terms(diffs, changed)) if (diffs or changed) else {}
        if new or changed or removed or imp:
            extra = render_pages(new, changed, removed, imp, first_run)
        if a.update_snapshot:
            write_snapshot(pages)
    report = render(diffs, failed, md=bool(a.md), extra=extra)
    print(report)
    if a.md:
        with open(a.md, "w", encoding="utf-8") as f:
            f.write(report + "\n")
    if diffs or failed or page_drift:
        return 1
    return 3 if first_run else 0


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    sys.exit(main())
