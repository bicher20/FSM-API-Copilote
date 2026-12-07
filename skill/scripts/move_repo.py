#!/usr/bin/env python3
"""
Met à jour toutes les adresses du dépôt après son transfert (par ex. vers l'organisation GitHub de Nomadia).

GitHub redirige automatiquement l'ancien dépôt (git clone, pages web) vers le nouveau, mais PAS le site
GitHub Pages : l'adresse de la démo change. Ce script réécrit d'un coup les liens du README, du site, du paquet,
des exemples et de la doc. Par défaut il montre seulement ce qu'il changerait.

Usage :
    python3 move_repo.py --to nomadia/FSM-API-Copilote                       # aperçu
    python3 move_repo.py --to nomadia/FSM-API-Copilote --site https://demo-api.nomadia.com/ --apply
"""
import argparse
import os
import re
import sys

for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents)
    getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OLD_REPO = "bicher20/FSM-API-Copilote"
OLD_SITE = "https://bicher20.github.io/FSM-API-Copilote/"
SKIP_DIRS = {".git", "__pycache__", "node_modules", "build", "site"}
SKIP_FILES = {"move_repo.py", "test_move_repo.py"}  # ce script garde l'ancienne adresse comme point de départ
TEXT_EXT = {".md", ".py", ".js", ".ts", ".html", ".css", ".json", ".yml", ".yaml", ".toml", ".txt", ".svg", ".cfg"}


def default_site(repo):
    owner, name = repo.split("/", 1)
    return f"https://{owner.lower()}.github.io/{name}/"


def rewrite(text, new_repo, new_site):
    text = text.replace(OLD_SITE, new_site)
    text = text.replace(OLD_SITE.rstrip("/"), new_site.rstrip("/"))
    return re.sub(re.escape(OLD_REPO), new_repo, text, flags=re.I)


def files(root):
    for d, dirs, names in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.startswith("wt-")]
        for n in names:
            if os.path.splitext(n)[1].lower() in TEXT_EXT and n not in SKIP_FILES:
                yield os.path.join(d, n)


def plan(root, new_repo, new_site):
    out = []
    for path in files(root):
        try:
            with open(path, encoding="utf-8") as f:
                old = f.read()
        except (UnicodeDecodeError, OSError):
            continue
        new = rewrite(old, new_repo, new_site)
        if new != old:
            n = len(re.findall(re.escape(OLD_REPO), old, flags=re.I)) + old.count(OLD_SITE.rstrip("/"))
            out.append((path, new, n))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Réécrit les adresses du dépôt après un transfert.")
    ap.add_argument("--to", required=True, help="nouveau dépôt, forme propriétaire/nom")
    ap.add_argument("--site", help="nouvelle adresse de la démo (défaut : https://<propriétaire>.github.io/<nom>/)")
    ap.add_argument("--apply", action="store_true", help="écrire les fichiers (sinon : aperçu)")
    ap.add_argument("--root", default=ROOT, help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", a.to):
        ap.error("--to doit avoir la forme propriétaire/nom")
    site = a.site or default_site(a.to)
    if not site.endswith("/"):
        site += "/"
    changes = plan(a.root, a.to, site)
    for path, _new, n in changes:
        print(f"{'modifié' if a.apply else 'à modifier'} : {os.path.relpath(path, a.root)} ({n} lien{'s' if n > 1 else ''})")
        if a.apply:
            with open(path, "w", encoding="utf-8") as f:
                f.write(_new)
    print(f"\n{len(changes)} fichier(s). Dépôt : {a.to} ; démo : {site}")
    if not a.apply:
        print("Aperçu seulement : relancer avec --apply pour écrire.")
    else:
        print("Ensuite : lancer les tests, vérifier le secret NOMADIA_TEST_API_KEY, activer Pages, pousser.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
