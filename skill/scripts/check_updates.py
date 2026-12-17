#!/usr/bin/env python3
"""
Le skill est-il à jour ? Et la doc publique a-t-elle changé depuis cette version ?

    nomadia update            # version installée / dernière version, nouveautés, état de la doc
    nomadia update --quiet    # n'affiche rien si tout est à jour (pour un début de session)
    nomadia update --json     # sortie machine (agents, CI)
    nomadia update --force    # ignorer le cache (une vérification par 24 h sinon)

Deux vérifications, en lecture seule, sans clé ni compte :
  1. dernière version du skill publiée sur GitHub (SKILL.md) et nouveautés du CHANGELOG depuis la vôtre ;
  2. empreinte de chaque page de la doc publique comparée à celle connue de cette version du skill
     (reference/doc-snapshot.json, mise à jour par la veille doc).
Hors ligne : le dit en une ligne et s'arrête, sans erreur. Code de sortie toujours 0 (sauf --strict).
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.request

for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents)
    getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.abspath(os.path.join(HERE, ".."))
REPO = os.environ.get("NOMADIA_SKILL_REPO", "bicher20/FSM-API-Copilote")  # move_repo.py met à jour ce nom
RAW = f"https://raw.githubusercontent.com/{REPO}/main/skill/"
# Une vérification par jour suffit : le skill et la doc changent au plus quelques fois par semaine
CACHE_TTL = 24 * 3600
# Réseau : réponse en quelques secondes ; au-delà, on considère qu'on est hors ligne
TIMEOUT = 8


def cache_path():
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, "nomadia-skill", "update-check.json")


def version_of(skill_md_text):
    m = re.search(r"^version:\s*([\d.]+)", skill_md_text, re.M)
    return m.group(1) if m else None


def vtuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "0"))


def local_version():
    with open(os.path.join(SKILL_DIR, "SKILL.md"), encoding="utf-8") as f:
        return version_of(f.read())


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "FSM-API-Copilote update-check"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return r.read().decode("utf-8", errors="replace")


def news_since(changelog, mine):
    """Titres des entrées du CHANGELOG plus récentes que la version installée."""
    out = []
    for m in re.finditer(r"^## ([\d.]+)\s*[—-]\s*(.+)$", changelog, re.M):
        if vtuple(m.group(1)) > vtuple(mine):
            out.append(f"{m.group(1)} — {m.group(2).strip()}")
    return out


def doc_changes(fetch=get):
    """Pages de la doc dont l'empreinte diffère de celle connue de cette version du skill."""
    sys.path.insert(0, HERE)
    import doc_watch
    try:
        with open(os.path.join(SKILL_DIR, "reference", "doc-snapshot.json"), encoding="utf-8") as f:
            known = json.load(f)["pages"]
    except (OSError, ValueError, KeyError):
        return None  # référence pas encore créée : rien à comparer
    urls = list(known)
    try:
        urls = list(dict.fromkeys(doc_watch.discover_pages(fetch(doc_watch.LLMS_TXT)) + urls))
    except Exception:  # noqa: BLE001
        pass
    ign = doc_watch.ignore_lines()
    changed = []
    for u in urls:
        try:
            h = doc_watch.digest(doc_watch.normalize(fetch(u), ign))
        except Exception:  # noqa: BLE001
            continue
        if known.get(u) != h:
            changed.append(u if u in known else u + " (nouvelle page)")
    return changed


def check(force=False, fetch=get, now=None):
    now = now or time.time()
    mine = local_version()
    cp = cache_path()
    if not force:
        try:
            with open(cp, encoding="utf-8") as f:
                c = json.load(f)
            if now - c.get("checked_at", 0) < CACHE_TTL and c.get("local") == mine:
                return dict(c, cached=True)
        except (OSError, ValueError):
            pass
    res = {"local": mine, "latest": None, "news": [], "doc_changed": None, "online": True, "checked_at": now}
    try:
        res["latest"] = version_of(fetch(RAW + "SKILL.md"))
    except Exception:  # noqa: BLE001
        res["online"] = False
        return res
    if res["latest"] and vtuple(res["latest"]) > vtuple(mine):
        try:
            res["news"] = news_since(fetch(RAW + "CHANGELOG.md"), mine)
        except Exception:  # noqa: BLE001
            pass
    res["doc_changed"] = doc_changes(fetch)
    try:
        os.makedirs(os.path.dirname(cp), exist_ok=True)
        with open(cp, "w", encoding="utf-8") as f:
            json.dump(res, f)
    except OSError:
        pass  # cache facultatif (disque en lecture seule, CI…)
    return res


def lines(r, quiet=False):
    out = []
    if not r["online"]:
        return [] if quiet else ["Vérification des mises à jour impossible (hors ligne ou GitHub injoignable) : rien de bloquant."]
    outdated = r["latest"] and vtuple(r["latest"]) > vtuple(r["local"])
    if outdated:
        out.append(f"Mise à jour du skill disponible : {r['local']} → {r['latest']}.")
        out += [f"  - {n}" for n in r["news"][:8]]
        out.append(f"  Mettre à jour : `git pull` dans le dépôt, ou `pip install -U git+https://github.com/{REPO}`.")
    elif not quiet:
        out.append(f"Skill à jour (version {r['local']}).")
    if r["doc_changed"]:
        out.append("La doc publique du Scheduler API a changé depuis cette version du skill :")
        out += [f"  - {u}" for u in r["doc_changed"][:8]]
        out.append("  Le skill peut être en retard sur la doc : vérifier ces pages, `nomadia watch` donne le détail.")
    elif r["doc_changed"] == [] and not quiet:
        out.append("Doc publique : inchangée depuis cette version du skill.")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Le skill et la doc sont-ils à jour ?")
    ap.add_argument("--quiet", action="store_true", help="rien si tout est à jour")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--force", action="store_true", help="ignorer le cache de 24 h")
    ap.add_argument("--strict", action="store_true", help="code 1 si mise à jour ou doc changée (CI)")
    a = ap.parse_args(argv)
    r = check(force=a.force)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        txt = lines(r, a.quiet)
        if txt:
            print("\n".join(txt))
    late = (r["latest"] and vtuple(r["latest"]) > vtuple(r["local"])) or bool(r["doc_changed"])
    return 1 if (a.strict and late) else 0


if __name__ == "__main__":
    sys.exit(main())
