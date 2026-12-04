#!/usr/bin/env python3
"""
Veille de la doc publique du Scheduler API : détecte qu'elle a changé AVANT qu'un client ne le découvre en prod.

La doc a été refondue le 03/12/2026 sans préavis : c'est ce qui fait fuir les intégrateurs. Ce script compare
les pages publiques au schéma connu du skill (validate_payload.SCHEMA) :
  * champ connu du skill introuvable dans la doc   -> probablement supprimé ou renommé ;
  * clé JSON de la doc inconnue du skill            -> probablement un nouveau champ ;
  * page inaccessible                                -> à vérifier à la main.
Heuristique (recherche de texte dans le HTML, y compris le JSON embarqué) : un écart est un signal à vérifier,
pas une certitude. Les faux positifs connus vont dans vendor-docs/doc-watch-ignore.json.

Usage :
    python3 doc_watch.py                    # interroge les pages (réseau requis), code 1 si écart
    python3 doc_watch.py --html a.html b.html   # analyse des fichiers locaux (tests)
    python3 doc_watch.py --md rapport.md    # écrit le rapport Markdown (utilisé par la GitHub Action)
"""
import argparse
import json
import os
import re
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import validate_payload as vp  # noqa: E402

PAGES = ["https://scheduler-json-api.readme.io/reference/post_schedule",
         "https://scheduler-json-api.readme.io/reference/post_geocode",
         "https://scheduler-json-api.readme.io/docs/quick-start"]
IGNORE_FILE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "vendor-docs", "doc-watch-ignore.json")
GEOCODE_FIELDS = {"address_line", "address_line_ext", "post_code", "country_code"}
KEY_RX = re.compile(r'\\?"([a-z][a-z0-9]*(?:_[a-z0-9]+)+)\\?"\s*:')


def known_fields():
    out = set(vp.ROOT_KEYS)
    for allowed, _req in vp.SCHEMA.values():
        out |= {f for f in allowed if "_" in f}
    return {f for f in out if "_" in f} | GEOCODE_FIELDS


def load_ignore():
    try:
        with open(IGNORE_FILE, encoding="utf-8") as f:
            return set(json.load(f).get("ignore", []))
    except (OSError, ValueError):
        return set()


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "FSM-API-Copilote doc_watch"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", errors="replace")


def compare(texts, ignore=frozenset()):
    blob = "\n".join(texts)
    known = known_fields()
    missing = sorted(f for f in known if f not in blob)
    doc_keys = set(KEY_RX.findall(blob))
    new = sorted(k for k in doc_keys - known - set(ignore) if not k.startswith("x_"))
    return {"missing": missing, "new": new}


def render(res, failed, md=False):
    out = ["# Veille doc Nomadia Scheduler API", ""] if md else []
    if not (res["missing"] or res["new"] or failed):
        out.append("Aucun écart détecté entre la doc publique et le schéma du skill.")
        return "\n".join(out)
    if failed:
        out.append("Pages inaccessibles (à vérifier à la main) :")
        out += [f"- {u} — {e}" for u, e in failed]
        out.append("")
    if res["missing"]:
        out.append("Champs connus du skill INTROUVABLES dans la doc (supprimés ou renommés ?) :")
        out += [f"- `{f}`" for f in res["missing"]]
        out.append("")
    if res["new"]:
        out.append("Clés présentes dans la doc mais INCONNUES du skill (nouveaux champs ?) :")
        out += [f"- `{f}`" for f in res["new"]]
        out.append("")
    out.append("À faire : relire la doc, mettre à jour vendor-docs/, validate_payload.SCHEMA, build_openapi.py, "
               "puis `python install.py --check`. Faux positif : l'ajouter à vendor-docs/doc-watch-ignore.json.")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description="Veille de la doc publique.")
    ap.add_argument("--html", nargs="*", help="fichiers HTML locaux au lieu du réseau")
    ap.add_argument("--md", help="écrit le rapport Markdown ici")
    a = ap.parse_args()
    texts, failed = [], []
    if a.html:
        for p in a.html:
            with open(p, encoding="utf-8") as f:
                texts.append(f.read())
    else:
        for u in PAGES:
            try:
                texts.append(fetch(u))
            except Exception as e:  # noqa: BLE001
                failed.append((u, f"{type(e).__name__}: {e}"))
    if not texts:
        res = {"missing": [], "new": []}
    else:
        res = compare(texts, load_ignore())
    report = render(res, failed, md=bool(a.md))
    print(report)
    if a.md:
        with open(a.md, "w", encoding="utf-8") as f:
            f.write(report + "\n")
    return 1 if (res["missing"] or res["new"] or failed) else 0


if __name__ == "__main__":
    sys.exit(main())
