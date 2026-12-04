#!/usr/bin/env python3
"""
Scanner de code client — étape 1 du MODE INTÉGRATION (stdlib uniquement, lecture seule).

Parcourt le dépôt d'un client et produit un rapport pour préparer l'adaptateur Nomadia :
  * langages et frameworks détectés ;
  * fichiers où l'application planifie / affecte / optimise aujourd'hui (points d'insertion
    probables), et moteurs externes déjà utilisés (OR-Tools, Timefold, Google Routes, ...) ;
  * modèles de données candidats (classes, interfaces, tables SQL) avec leurs champs ;
  * un brouillon de mapping vers le schéma Nomadia v1 (réutilise match_data_model.py) ;
  * ce qui reste à confirmer avec le client.

Ce que le scanner NE fait PAS : il ne modifie RIEN dans le dépôt, ne comprend pas le code (ce
sont des heuristiques : regex + mots-clés FR/EN) et ne remplace pas la lecture du code par
l'agent. Un brouillon de mapping est une hypothèse à faire confirmer, jamais une vérité.

Usage :
    python3 scan_codebase.py /chemin/du/depot                     # rapport lisible
    python3 scan_codebase.py /chemin/du/depot --json rapport.json # + rapport JSON
    python3 scan_codebase.py /chemin/du/depot --mapping nomadia_mapping.json
        -> écrit le brouillon de mapping consommé par generate_adapter.py
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import match_data_model as mdm  # noqa: E402

SKIP_DIRS = {".git", "node_modules", "venv", ".venv", "env", "dist", "build", "__pycache__", "vendor",
             "target", ".idea", ".vscode", ".next", "coverage", ".gradle", "bin", "obj", "migrations"}
LANG_BY_EXT = {".py": "python", ".js": "javascript", ".jsx": "javascript", ".ts": "typescript",
               ".tsx": "typescript", ".java": "java", ".kt": "kotlin", ".cs": "csharp", ".php": "php",
               ".rb": "ruby", ".go": "go", ".sql": "sql"}
MAX_FILES, MAX_BYTES = 6000, 400_000

SCHED_RE = re.compile(r"(planif|schedul|dispatch|affect(?:ation|er)|assign|tourn[ée]e|route|routing|optimi[sz]|"
                      r"rendez[-_ ]?vous|appointment|calendar|agenda)", re.I)
ENGINES = {"ortools": "OR-Tools", "or-tools": "OR-Tools", "timefold": "Timefold", "optaplanner": "OptaPlanner",
           "graphhopper": "GraphHopper", "vroom": "VROOM", "googlemaps": "Google Maps", "routes.googleapis": "Google Routes",
           "mapbox": "Mapbox", "nomadia": "Nomadia", "pulp": "PuLP", "jsprit": "jsprit", "here.com": "HERE"}

PY_CLASS = re.compile(r"^\s*class\s+(\w+)\s*(?:\(([^)]*)\))?\s*:", re.M)
TS_TYPE = re.compile(r"^\s*(?:export\s+)?(?:interface|type|class)\s+(\w+)", re.M)
JVM_CLASS = re.compile(r"^\s*(?:public\s+|final\s+|abstract\s+|data\s+|open\s+)*(?:class|record|struct)\s+(\w+)", re.M)
SQL_TABLE = re.compile(r"create\s+table\s+(?:if\s+not\s+exists\s+)?[`\"\[]?(\w+)[`\"\]]?\s*\(", re.I)
ENTITY_HINT = re.compile(r"(job|task|tache|mission|intervention|visit|visite|rdv|appointment|ticket|work_?order|"
                         r"ordre|technicien|technician|resource|ressource|agent|driver|chauffeur|employee|employe|"
                         r"worker|vehic|address|adresse|location|site|client|customer|shift|horaire|skill|competence)", re.I)


def walk(root):
    n = 0
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in SKIP_DIRS and not d.startswith(".")
                  and not os.path.exists(os.path.join(dp, d, ".nomadia-generated"))]  # nos propres adaptateurs
        for fn in fns:
            if fn.startswith("nomadia_") or (fn == "validate_payload.py" and "nomadia_sandbox_server.py" in fns):
                continue
            ext = os.path.splitext(fn)[1].lower()
            if ext in LANG_BY_EXT or fn in ("package.json", "requirements.txt", "pyproject.toml", "pom.xml",
                                            "composer.json", "go.mod", "Gemfile", "build.gradle"):
                p = os.path.join(dp, fn)
                try:
                    if os.path.getsize(p) > MAX_BYTES:
                        continue
                except OSError:
                    continue
                n += 1
                if n > MAX_FILES:
                    return
                yield p


def read(p):
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def fields_py(block):
    out = []
    for m in re.finditer(r"^\s{2,}(\w+)\s*(?::[^=\n]+)?(?:=|$)", block, re.M):
        if not m.group(1).startswith("_") and m.group(1) not in ("def", "class", "return", "pass", "self"):
            out.append(m.group(1))
    return out


def fields_ts(block):
    return [m.group(1) for m in re.finditer(r"^\s{1,}(?:readonly\s+|public\s+|private\s+)?(\w+)\??\s*:", block, re.M)]


def fields_jvm(block):
    return [m.group(1) for m in re.finditer(
        r"(?:private|public|protected)?\s*(?:final\s+)?[\w<>\[\],?]+\s+(\w+)\s*(?:;|=|\{\s*get)", block)
        if m.group(1) not in ("return", "new", "class")]


def fields_sql(block):
    out = []
    for line in block.split(","):
        m = re.match(r"\s*[`\"\[]?(\w+)[`\"\]]?\s+\w+", line)
        if m and m.group(1).lower() not in ("primary", "foreign", "constraint", "unique", "key", "index", "check"):
            out.append(m.group(1))
    return out


def models_in(path, text, lang):
    found = []
    pats = []
    if lang == "python":
        pats = [(PY_CLASS, fields_py)]
    elif lang in ("typescript", "javascript"):
        pats = [(TS_TYPE, fields_ts)]
    elif lang in ("java", "kotlin", "csharp", "go", "php"):
        pats = [(JVM_CLASS, fields_jvm)]
    elif lang == "sql":
        pats = [(SQL_TABLE, None)]
    for rx, fx in pats:
        for m in rx.finditer(text):
            name = m.group(1)
            if not ENTITY_HINT.search(name):
                continue
            body = text[m.end():m.end() + 2500]
            if lang == "sql":
                body = body.split(");")[0]
                fields = fields_sql(body)
            else:
                nxt = re.search(r"^\S", body, re.M) if lang == "python" else None
                body = body[:nxt.start()] if nxt else body
                fields = fx(body)
            line = text.count("\n", 0, m.start()) + 1
            found.append({"file": path, "line": line, "name": name, "fields": sorted(set(fields))[:60]})
    return found


def entity_of(name):
    r = mdm.match_fields([name])[0]
    ent = r["correspondance_nomadia"]
    return ent.split(".")[0].split(" ")[0] if ent else None


def scan(root):
    langs, hot, engines, models, manifests = {}, [], {}, [], []
    for p in walk(root):
        rel = os.path.relpath(p, root)
        ext = os.path.splitext(p)[1].lower()
        text = read(p)
        if os.path.basename(p) in ("package.json", "requirements.txt", "pyproject.toml", "pom.xml",
                                   "composer.json", "go.mod", "Gemfile", "build.gradle"):
            manifests.append(rel)
        lang = LANG_BY_EXT.get(ext)
        if not lang:
            continue
        langs[lang] = langs.get(lang, 0) + 1
        low = text.lower()
        for k, label in ENGINES.items():
            if k in low:
                engines.setdefault(label, []).append(rel)
        hits = list(SCHED_RE.finditer(text))
        if hits and lang != "sql" and "test" not in rel.lower():
            first = [text.count("\n", 0, h.start()) + 1 for h in hits[:3]]
            hot.append({"file": rel, "score": len(hits), "first_lines": first})
        for mdl in models_in(rel, text, lang):
            mdl["entity_guess"] = entity_of(mdl["name"])
            models.append(mdl)
    hot.sort(key=lambda h: -h["score"])
    main_lang = max(langs, key=langs.get) if langs else None
    return {"root": os.path.abspath(root), "languages": langs, "main_language": main_lang, "manifests": manifests,
            "scheduling_hotspots": hot[:15], "external_engines": {k: sorted(set(v))[:5] for k, v in engines.items()},
            "models": models[:80]}


def draft_mapping(report):
    """Brouillon de mapping (voir generate_adapter.py) + liste de ce qui reste à confirmer."""
    by_ent = {}
    for m in report["models"]:
        if m["entity_guess"] in ("Job", "Resource") and m["fields"]:
            by_ent.setdefault(m["entity_guess"], []).append(m)
    mapping = {"_note": "BROUILLON généré par scan_codebase.py — chaque champ marqué 'A CONFIRMER' doit être validé "
                        "avec le client avant usage. Voir reference/integration-mode.md.",
               "timezone_offset": "A CONFIRMER (ex. +01:00)", "optimization_goal": "minimize_travel"}
    to_confirm = []
    wanted = {
        "Job": {"id": "Job.id", "duration": "Job.duration", "earliest_start": "Job.time_window",
                "latest_start": "Job.time_window", "required_skills": "Job.required_skills", "priority": "Job.priority",
                "latitude": "Location", "longitude": "Location"},
        "Resource": {"id": "Resource.id", "skills": "Resource.skills", "shift_start": "Resource.shifts",
                     "shift_end": "Resource.shifts", "latitude": "Location", "longitude": "Location"},
    }
    for ent, spec in wanted.items():
        key = ent.lower()
        models = by_ent.get(ent)
        entry = {"source": models[0]["name"] if models else "A CONFIRMER"}
        if not models:
            to_confirm.append(f"{ent}: aucun modèle candidat trouvé — demander où vit cette donnée")
        for nf, vocab in spec.items():
            cand = None
            if models:
                for f in models[0]["fields"]:
                    low = f.lower()
                    r = dict(mdm.match_fields([f])[0])
                    r["correspondance_nomadia"] = (r["correspondance_nomadia"] or "").split(" ")[0]
                    if nf == "id" and low in ("id", "uuid", "pk", f"{key}_id"):
                        cand = f
                    elif nf in ("latitude", "longitude"):
                        if (nf == "latitude" and "lat" in low) or (nf == "longitude" and ("lng" in low or "lon" in low)):
                            cand = f
                    elif nf in ("earliest_start", "latest_start"):
                        if r["correspondance_nomadia"] == "Job.time_window":
                            if nf == "earliest_start" and any(t in low for t in ("debut", "start", "begin", "from")):
                                cand = f
                            if nf == "latest_start" and any(t in low for t in ("fin", "end", "until", "to")):
                                cand = f
                    elif nf in ("shift_start", "shift_end"):
                        if any(t in low for t in ("debut", "start", "begin")) and nf == "shift_start":
                            cand = f
                        if any(t in low for t in ("fin", "end")) and nf == "shift_end":
                            cand = f
                    elif nf in ("skills", "required_skills") and r["correspondance_nomadia"] in ("Job.required_skills", "Resource.skills"):
                        cand = f
                    elif r["correspondance_nomadia"] == vocab and r["confiance"] in ("haute", "moyenne") and nf not in ("id",):
                        cand = f
                    if cand:
                        break
            if cand:
                entry[nf] = cand
            else:
                entry[nf] = "A CONFIRMER"
                to_confirm.append(f"{ent}.{nf}: aucun champ évident — à demander au client")
        mapping[key] = entry
    mapping["job"]["duration_unit"] = "A CONFIRMER (minutes | seconds | hours | iso)"
    to_confirm.append("job.duration_unit : unité de la durée dans les données du client")
    to_confirm.append("timezone_offset : fuseau des dates si elles ne portent pas d'offset")
    return mapping, to_confirm


def print_report(r, to_confirm):
    print(f"Dépôt : {r['root']}")
    print("Langages : " + (", ".join(f"{k} ({v})" for k, v in sorted(r['languages'].items(), key=lambda x: -x[1])) or "aucun"))
    try:
        import languages
        k = languages.recommend_for_report(r)
        if k:
            print(f"Client conseillé : skill/snippets/{languages.LANGS[k]['files'][0]} ({languages.LANGS[k]['label']}) "
                  f"— `nomadia.py snippet --lang {k}`")
    except ImportError:
        pass
    if r["external_engines"]:
        print("Moteurs / services détectés : " + ", ".join(f"{k} ({v[0]})" for k, v in r["external_engines"].items()))
    print("\nPoints d'insertion probables (où l'appli planifie aujourd'hui) :")
    for h in r["scheduling_hotspots"][:8] or []:
        print(f"  - {h['file']}  (score {h['score']}, lignes {h['first_lines']})")
    if not r["scheduling_hotspots"]:
        print("  (aucun trouvé — demander au client où se fait la planification)")
    print("\nModèles candidats :")
    for m in r["models"][:20]:
        print(f"  - {m['name']} → {m['entity_guess'] or '?'}  [{m['file']}:{m['line']}]  champs : {', '.join(m['fields'][:12])}")
    if to_confirm:
        print("\nÀ confirmer avec le client :")
        for t in to_confirm:
            print(f"  ? {t}")


def main():
    ap = argparse.ArgumentParser(description="Scanner de code client (lecture seule).")
    ap.add_argument("repo")
    ap.add_argument("--json", help="écrit le rapport JSON ici")
    ap.add_argument("--mapping", help="écrit le brouillon de mapping ici")
    a = ap.parse_args()
    if not os.path.isdir(a.repo):
        print(f"[ERROR] dossier introuvable : {a.repo}")
        sys.exit(1)
    rep = scan(a.repo)
    mapping, to_confirm = draft_mapping(rep)
    rep["mapping_draft"], rep["to_confirm"] = mapping, to_confirm
    print_report(rep, to_confirm)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(rep, f, ensure_ascii=False, indent=2)
        print(f"\nRapport JSON : {a.json}")
    if a.mapping:
        with open(a.mapping, "w", encoding="utf-8") as f:
            json.dump(mapping, f, ensure_ascii=False, indent=2)
        print(f"Brouillon de mapping : {a.mapping}  (à compléter, puis : generate_adapter.py)")


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    main()
