"""
Tests de csv_to_payload.py, run.py (dry run uniquement : aucun appel réseau) et install.py.
Exécuter : python3 skill/scripts/test_tools.py — doit afficher "TOUS LES TESTS PASSENT".
"""
import json
import os
import subprocess
import sys
for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
    getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
import tempfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent.parent
sys.path.insert(0, str(SCRIPTS))
from csv_to_payload import TEMPLATE_JOBS_GPS as TEMPLATE_JOBS, TEMPLATE_RESOURCES_GPS as TEMPLATE_RESOURCES, CsvError, build, read_rows  # noqa: E402
from validate_payload import validate  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(f"[{'OK' if cond else 'FAIL'}] {name}")
    if not cond:
        failures.append(f"{name}: {detail}")


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    (tmp / "jobs.csv").write_text(TEMPLATE_JOBS, encoding="utf-8")
    (tmp / "resources.csv").write_text(TEMPLATE_RESOURCES, encoding="utf-8")

    payload = build(read_rows(tmp / "jobs.csv"), read_rows(tmp / "resources.csv"))
    errors, _ = validate(payload)
    check("CSV modèle -> payload valide", not errors, "; ".join(errors[:3]))
    check("CSV : 3 jobs, 2 ressources", len(payload["jobs"]) == 3 and len(payload["resources"]) == 2)
    check("CSV : lieux dédoublonnés (dépôt commun)", len(payload["locations"]) == 4, str(len(payload["locations"])))
    j2 = next(j for j in payload["jobs"] if j["id"] == "JOB-2")
    check("CSV : compétences, priorité, tôt", j2["required_skills"] == ["electrical"] and j2["priority"] == "high"
          and j2["time_window"]["start_preference"] == "earliest")
    check("CSV : retard_autorise=non -> défaut (forbidden)", "late_start" not in j2["time_window"])
    j3 = next(j for j in payload["jobs"] if j["id"] == "JOB-3")
    check("CSV : retard_autorise=oui -> allowed", j3["time_window"]["late_start"] == "allowed")
    check("CSV : durée en ISO 8601", j2["duration"] == "PT60M")
    check("CSV : offset ajouté aux dates", payload["jobs"][0]["time_window"]["earliest_start"].endswith("+01:00"))
    check("CSV : pause convertie", payload["resources"][0]["shifts"][0]["breaks"][0]["duration"] == "PT45M")
    check("CSV : --goal propagé", build(read_rows(tmp / "jobs.csv"), read_rows(tmp / "resources.csv"), goal="minimize_resources")["optimization_goal"] == "minimize_resources")

    # séparateur virgule + colonne manquante
    (tmp / "j2.csv").write_text("id,latitude,longitude,duree_min,fenetre_debut,fenetre_fin\nA,48.8,2.3,30,2026-12-07 08:00,2026-12-07 12:00\n", encoding="utf-8")
    p2 = build(read_rows(tmp / "j2.csv"), read_rows(tmp / "resources.csv"))
    check("CSV : séparateur virgule accepté", len(p2["jobs"]) == 1)
    (tmp / "j3.csv").write_text("id;latitude;longitude;duree_min;fenetre_debut;fenetre_fin\nA;abc;2.3;30;2026-12-07 08:00;2026-12-07 12:00\n", encoding="utf-8")
    try:
        build(read_rows(tmp / "j3.csv"), read_rows(tmp / "resources.csv"))
        check("CSV : latitude non numérique -> erreur claire", False)
    except CsvError as e:
        check("CSV : latitude non numérique -> erreur claire", "latitude" in str(e))

    # run.py : dry run, sans --yes ne contacte rien
    (tmp / "payload.json").write_text(json.dumps(payload), encoding="utf-8")
    p = subprocess.run([sys.executable, "-I", str(SCRIPTS / "run.py"), str(tmp / "payload.json")], capture_output=True, text=True, encoding="utf-8", errors="replace")
    check("run.py dry run : exit 0 + coût affiché", p.returncode == 0 and "coût MAXIMUM" in p.stdout and "Dry run" in p.stdout, p.stdout + p.stderr)
    bad = dict(payload); bad["jobs"] = [dict(payload["jobs"][0], sla={})]
    (tmp / "bad.json").write_text(json.dumps(bad), encoding="utf-8")
    p = subprocess.run([sys.executable, "-I", str(SCRIPTS / "run.py"), str(tmp / "bad.json"), "--yes"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    check("run.py : payload invalide bloqué avant tout appel", p.returncode == 1 and "invalide" in p.stdout, p.stdout)
    env_no_key = {k: v for k, v in os.environ.items() if not k.startswith("NOMADIA_")}  # Windows a besoin de SYSTEMROOT…
    p = subprocess.run([sys.executable, "-I", str(SCRIPTS / "run.py"), str(tmp / "payload.json"), "--yes"], capture_output=True, text=True, encoding="utf-8", errors="replace", env=env_no_key)
    check("run.py --yes sans clé : refuse proprement", p.returncode == 1 and "NOMADIA_TEST_API_KEY" in p.stdout, p.stdout + p.stderr)

    # csv_to_payload CLI + template
    p = subprocess.run([sys.executable, "-I", str(SCRIPTS / "csv_to_payload.py"), "--template", str(tmp / "t")], capture_output=True, text=True, encoding="utf-8", errors="replace")
    check("--template écrit les deux CSV", p.returncode == 0 and (tmp / "t" / "jobs.csv").exists() and (tmp / "t" / "resources.csv").exists(), p.stderr)

    # install.py vers un dossier temporaire
    p = subprocess.run([sys.executable, str(ROOT / "install.py"), "--target", str(tmp / "skills")], capture_output=True, text=True, encoding="utf-8", errors="replace")
    check("install.py copie le skill", p.returncode == 0 and (tmp / "skills" / "nomadia" / "SKILL.md").exists(), p.stdout + p.stderr)

# --- identifiant de requête renvoyé par l'API (à donner au support) ---
import live_check  # noqa: E402
from email.message import Message  # noqa: E402
hdr = Message()
hdr["X-Request-Id"] = " 7f3a-42 "
check("identifiant de requête lu (casse indifférente, espaces retirés)", live_check.request_id(hdr) == "7f3a-42")
check("identifiant de requête absent -> None", live_check.request_id(Message()) is None and live_check.request_id(None) is None)

print()
if failures:
    print(f"ÉCHEC — {len(failures)} test(s) :")
    for f in failures:
        print(f"  - {f}")
    sys.exit(1)
print("TOUS LES TESTS PASSENT")
