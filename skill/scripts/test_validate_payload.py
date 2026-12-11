"""
Tests automatisés pour validate_payload.py, recommend_improvements.py et migrate_payload.py
(API v1). Exécuter : python3 skill/scripts/test_validate_payload.py
Doit afficher "TOUS LES TESTS PASSENT" (exit 0) ; sinon détaille les échecs (exit 1).

Fige le comportement attendu : un validateur modifié sans test risque de réintroduire un
faux positif/négatif (déjà arrivé une fois sur l'heuristique lat/lng — CHANGELOG 1.2).
Les exemples de examples/offre-complete/ montrent des mécanismes hors API : ils DOIVENT être
refusés par le validateur (l'API v1 rejette les champs inconnus).
"""
import copy
import json
import subprocess
import sys
for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
    getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_DIR / "scripts"))
from migrate_payload import migrate  # noqa: E402
from recommend_improvements import recommend_from_payload, recommend_from_response  # noqa: E402
from validate_payload import validate  # noqa: E402

VALIDATOR = SKILL_DIR / "scripts" / "validate_payload.py"
EXAMPLES_DIR = SKILL_DIR / "examples"

failures = []


def check(name, condition, detail=""):
    print(f"[{'OK' if condition else 'FAIL'}] {name}")
    if not condition:
        failures.append(f"{name}: {detail}")


def load_minimal():
    with open(EXAMPLES_DIR / "01_minimal.json", encoding="utf-8") as f:
        return json.load(f)


def errs(payload):
    return validate(payload)[0]


def warns(payload):
    return validate(payload)[1]


def has(msgs, needle):
    return any(needle in m for m in msgs)


# --- tous les exemples du dossier examples/ sont valides ; ceux d'offre-complete/ sont refusés ---
for p in sorted(EXAMPLES_DIR.glob("*.json")):
    with open(p, encoding="utf-8") as f:
        e, _ = validate(json.load(f))
    check(f"exemple {p.name} valide", not e, "; ".join(e[:3]))
for p in sorted((EXAMPLES_DIR / "offre-complete").glob("*.json")):
    with open(p, encoding="utf-8") as f:
        e, _ = validate(json.load(f))
    check(f"exemple offre-complete/{p.name} refusé (hors API v1)", bool(e))

# --- CLI : exit codes ---
proc = subprocess.run([sys.executable, str(VALIDATOR), "-"], input=json.dumps(load_minimal()), capture_output=True, text=True, encoding="utf-8", errors="replace")
check("CLI : payload valide -> exit 0", proc.returncode == 0, proc.stdout)
bad = load_minimal()
bad["jobs"][0]["location_id"] = "NOPE"
proc = subprocess.run([sys.executable, str(VALIDATOR), "-"], input=json.dumps(bad), capture_output=True, text=True, encoding="utf-8", errors="replace")
check("CLI : payload invalide -> exit 1", proc.returncode == 1, proc.stdout)

# --- références orphelines ---
p = load_minimal(); p["jobs"][0]["location_id"] = "LOC-INEXISTANTE"
check("location_id orpheline détectée", has(errs(p), "location_id"))
p = load_minimal(); p["jobs"][0]["priority"] = "TYPE-INEXISTANT"
check("priority inconnue détectée", has(errs(p), "priority"))
p = load_minimal(); p["jobs"][0]["priority"] = "critical"
check("priority prédéfinie acceptée", not errs(p))
p = load_minimal(); p["resources"][0]["cost_level"] = "INCONNU"
check("cost_level inconnu détecté", has(errs(p), "cost_level"))
p = load_minimal(); p["jobs"][0]["fixed_resource_id"] = "RES-FANTOME"
check("fixed_resource_id orphelin détecté", has(errs(p), "fixed_resource_id"))

# --- champs inconnus = rejetés par l'API v1 ---
p = load_minimal(); p["jobs"][0]["foo"] = 1
check("champ inconnu sur un job détecté", has(errs(p), "foo"))
p = load_minimal(); p["_comment"] = "x"
check("_comment à la racine détecté", has(errs(p), "_comment"))
p = load_minimal(); p["jobs"][0]["sla"] = {"earliest_start_date_time": "x", "latest_start_date_time": "y"}
check("ancien champ sla détecté avec indication de migration", has(errs(p), "time_window"))
p = load_minimal(); p["jobs"][0]["custom_duration"] = "PT1H"
check("ancien champ custom_duration détecté", has(errs(p), "duration"))
p = load_minimal(); p["job_resources"] = [{"job_id": "JOB-1"}]
check("champ offre complète rejeté (erreur, plus un WARN)", has(errs(p), "job_resources"))

# --- obligatoires ---
p = load_minimal(); del p["jobs"][0]["duration"]
check("duration obligatoire", has(errs(p), "duration"))
p = load_minimal(); del p["jobs"][0]["time_window"]
check("time_window obligatoire", has(errs(p), "time_window"))
p = load_minimal(); del p["locations"]
check("locations obligatoire", has(errs(p), "locations"))

# --- formats ---
p = load_minimal(); p["jobs"][0]["duration"] = "30min"
check("durée invalide détectée", has(errs(p), "ISO 8601"))
p = load_minimal(); p["jobs"][0]["time_window"]["earliest_start"] = "demain"
check("date invalide détectée", has(errs(p), "earliest_start"))
p = load_minimal(); tw = p["jobs"][0]["time_window"]; tw["earliest_start"], tw["latest_start"] = tw["latest_start"], tw["earliest_start"]
check("earliest_start > latest_start détecté", has(errs(p), "earliest_start > latest_start"))
p = load_minimal(); sh = p["resources"][0]["shifts"][0]; sh["start"], sh["end"] = sh["end"], sh["start"]
check("shift start>=end détecté", has(errs(p), "start >= end"))
p = load_minimal(); p["jobs"][0]["time_window"]["earliest_start"] = "2026-11-02T08:00:00"
check("date sans offset -> WARN", has(warns(p), "décalage horaire"))
p = load_minimal(); p["optimization_goal"] = "go_fast"
check("optimization_goal invalide détecté", has(errs(p), "optimization_goal"))
p = load_minimal(); p["jobs"][0]["time_window"]["late_start"] = "maybe"
check("late_start invalide détecté", has(errs(p), "late_start"))

# --- coordonnées ---
p = load_minimal()
for loc in p["locations"]:
    loc["latitude"], loc["longitude"] = 48.8566, 2.3522
check("coordonnées Paris légitimes sans erreur (régression 1.2)", not errs(p))
p = load_minimal(); p["locations"][0]["latitude"] = 95.0
check("latitude hors plage détectée", has(errs(p), "latitude"))
p = load_minimal(); p["locations"][0]["longitude"] = 200.0
check("longitude hors plage détectée", has(errs(p), "longitude"))

# --- compétences : casse ---
p = load_minimal(); p["jobs"][0]["required_skills"] = ["Electrical"]; p["resources"][0]["skills"] = ["electrical"]
check("casse des compétences détectée (Electrical vs electrical)", has(errs(p), "casse"))
p = load_minimal(); p["jobs"][0]["required_skills"] = ["electrical"]; p["resources"][0]["skills"] = ["electrical"]
check("compétence identique acceptée", not errs(p))
p = load_minimal(); p["jobs"][0]["required_skills"] = ["plomberie"]
check("compétence que personne n'a -> WARN", has(warns(p), "aucune ressource"))
p = load_minimal(); p["jobs"][0]["required_skills"] = "electrical"
check("required_skills en chaîne -> erreur", has(errs(p), "liste de chaînes"))

# --- limites ---
p = load_minimal(); p["resources"] = p["resources"] * 51
check("plus de 50 ressources détecté", has(errs(p), "too_many_resources"))

# --- unavailability ---
p = load_minimal()
p["resources"][0]["unavailabilities"] = [{"start": "2026-11-02T15:00:00+01:00", "end": "2026-11-02T14:00:00+01:00"}]
check("unavailability start>=end détectée", has(errs(p), "start >= end"))
p = load_minimal()
p["resources"][0]["unavailabilities"] = [{"id": "X", "start": "2026-11-02T14:00:00+01:00", "end": "2026-11-02T15:00:00+01:00"}]
check("id sur unavailability = champ inconnu", has(errs(p), "\"id\""))

# --- durée plus longue que tout shift ---
p = load_minimal(); p["jobs"][0]["duration"] = "PT20H"
check("durée > shift -> WARN", has(warns(p), "plus longue que tout shift"))
p["jobs"][0]["split_allowed"] = True
check("durée > shift mais split_allowed -> pas de WARN", not has(warns(p), "plus longue que tout shift"))

# --- recommandations ---
p = load_minimal(); p["jobs"][0]["duration"] = "PT20H"
check("reco capacité HIGH si charge > 100%", any(r["priority"] == "HIGH" for r in recommend_from_payload(p)))
recs = recommend_from_response(
    {"summary": {"jobs_submitted": 10, "jobs_allocated": 6, "jobs_unallocated": 4, "resources_used": 2,
                 "work_time": "PT6H", "travel_time": "PT3H", "distance_in_metres": 90000, "late_starts": 1},
     "unallocated_job_reasons": [{"job_id": "J1", "unallocated_reason": "NoPossibleResources"}],
     "usage": {"credit_balance": 50}}, None)
check("reco réponse : taux d'allocation HIGH", any("60%" in r["finding"] and r["priority"] == "HIGH" for r in recs))
check("reco réponse : raison d'échec expliquée", any("NoPossibleResources" in r["finding"] for r in recs))
check("reco réponse : ratio trajet", any("ratio trajet" in r["finding"] for r in recs))
check("reco réponse : solde bas", any("solde" in r["finding"] for r in recs))
check("reco réponse : ancien format détecté", "ANCIEN" in recommend_from_response({"allocations": []}, None)[0]["finding"])

# --- migration ---
old = {
    "_comment": "x",
    "locations": [{"id": "D", "latitude": 48.85, "longitude": 2.35, "locality": "N"}, {"id": "L", "latitude": 48.86, "longitude": 2.30}],
    "job_types": [{"id": "DEFAULT", "custom_duration": "PT30M"}, {"id": "URG", "custom_duration": "PT1H", "requirements": ["ELEC"]}],
    "jobs": [
        {"id": "A", "job_type_id": "DEFAULT", "location_id": "L",
         "sla": {"earliest_start_date_time": "2026-11-02T08:00:00", "latest_start_date_time": "2026-11-02T18:00:00",
                 "penalty_per_hour": 5, "base_jeopardy_penalty": 100}},
        {"id": "B", "job_type_id": "URG", "location_id": "L", "value_per_hour": 90,
         "sla": {"earliest_start_date_time": "2026-11-02T08:00:00", "latest_start_date_time": "2026-11-02T18:00:00"},
         "fixed_date_time": "2026-11-02T10:00:00"},
    ],
    "resource_types": [{"id": "TECH", "start_location_id": "D", "end_location_id": "D", "requirements": ["ELEC"], "maximum_jobs_per_shift": 8}],
    "resources": [{"id": "R", "resource_type_id": "TECH",
                   "shifts": [{"start_date_time": "2026-11-02T08:00:00", "end_date_time": "2026-11-02T18:00:00"}]}],
}
new, report = migrate(copy.deepcopy(old))
e, _ = validate(new)
check("migration : le résultat passe le validateur", not e, "; ".join(e[:3]))
check("migration : sla -> time_window + start_preference/late_start",
      new["jobs"][0]["time_window"].get("start_preference") == "earliest" and new["jobs"][0]["time_window"].get("late_start") == "forbidden")
check("migration : durée héritée du job type", new["jobs"][0]["duration"] == "PT30M" and new["jobs"][1]["duration"] == "PT1H")
check("migration : job type custom devient priority", new["jobs"][1].get("priority") == "URG")
check("migration : requirements -> required_skills / skills",
      new["resource_types"][0].get("skills") == ["ELEC"] and any(t.get("required_skills") == ["ELEC"] for t in new["job_types"]))
check("migration : renommage max_jobs_per_shift", new["resource_types"][0].get("max_jobs_per_shift") == 8)
check("migration : fixed_date_time -> fixed_start", new["jobs"][1].get("fixed_start") == "2026-11-02T10:00:00")
check("migration : pertes signalées (locality, value_per_hour, _comment)",
      has(report, "locality") and has(report, "value_per_hour") and has(report, "_comment"))

# --- fixations sans alerte côté API : le validateur les signale (restitution du 10/12/2026) ---
fx = load_minimal()
r0 = fx["resources"][0]
r0["skills"] = ["Gaz"]
day = r0["shifts"][0]["start"][:10]
off = r0["shifts"][0]["start"][19:]
j1, j2 = copy.deepcopy(fx["jobs"][0]), copy.deepcopy(fx["jobs"][0])
j1.update(id="FIX-1", duration="PT1H", fixed_resource_id=r0["id"], fixed_start=f"{day}T09:00:00{off}")
j2.update(id="FIX-2", duration="PT1H", fixed_resource_id=r0["id"], fixed_start=f"{day}T09:30:00{off}", required_skills=["Gaz"])
for j in (j1, j2):
    j.pop("time_window", None)
    j["time_window"] = {"earliest_start": f"{day}T08:00:00{off}", "latest_start": f"{day}T16:00:00{off}"}
fx["jobs"] = [j1, j2]
w = warns(fx)
check("fixations : chevauchement sur la même ressource signalé", has(w, "se chevauchent"), "; ".join(w))
j2["required_skills"] = ["Froid"]
check("fixations : compétence manquante signalée", has(warns(fx), "qui n'a pas Froid"), "; ".join(warns(fx)))
j2["required_skills"] = ["Gaz"]
j2["fixed_start"] = f"{day}T23:30:00{off}"
j2["time_window"]["latest_start"] = f"{day}T23:45:00{off}"
check("fixations : heure hors des horaires signalée", has(warns(fx), "hors des horaires"), "; ".join(warns(fx)))
check("fixations : plus de chevauchement une fois écartées", not has(warns(fx), "se chevauchent"))
mix = load_minimal()
mix["jobs"][0]["time_window"]["latest_start"] = mix["jobs"][0]["time_window"]["latest_start"][:19] + "+02:00"
check("fuseaux : décalages mélangés signalés", has(warns(mix), "décalages horaires mélangés"))
check("fuseaux : exemple minimal sans alerte de décalage", not has(warns(load_minimal()), "décalages horaires"))

print()
if failures:
    print(f"ÉCHEC — {len(failures)} test(s) en erreur :")
    for f in failures:
        print(f"  - {f}")
    sys.exit(1)
print("TOUS LES TESTS PASSENT")
