#!/usr/bin/env python3
"""
Générateur de payload de charge (API v1) — CLI, sans dépendance.

Génère un payload Scheduler API réaliste à grande échelle (N jobs, M ressources) pour
challenger l'API sur le volume. Combine, à l'échelle : required_skills/skills (compétence sur
une partie des jobs/ressources), priority (urgences), fenêtres serrées (time_window),
fixed_resource_id sur quelques jobs, pauses, shift_penalty, max_jobs_per_shift.

⚠️ COÛT : un appel schedule coûte 5 + (ressources × jobs planifiés) crédits. Ce script ne
fait AUCUN appel réel : il écrit un fichier JSON local et affiche le coût maximum estimé.
Toujours lancer scripts/doctor.py sur le résultat (gratuit) avant d'envisager un appel réel,
et ne jamais lancer l'appel sans avoir accepté explicitement le coût.

Limites de l'API v1 : 2 000 jobs et 50 ressources par requête, corps ≤ 1 Mo.

Usage :
    python3 scripts/generate_load_test.py --jobs 100 --resources 10 -o payload.json
    python3 scripts/generate_load_test.py --jobs 50 --resources 5 --skill-resource-ratio 0.6 \
        --skill-job-ratio 0.5 --urgent-ratio 0.2 --fixed-ratio 0 --date 2026-12-07 \
        --goal maximize_on_time_starts -o payload.json

Options :
    --jobs N                 interventions à générer (défaut 100, max 2000)
    --resources M            ressources à générer (défaut 10, max 50)
    --seed S                 graine aléatoire (défaut 42)
    --skill-resource-ratio R proportion de ressources habilitées « electrical », 0-1 (défaut 0.3)
    --skill-job-ratio R      proportion de jobs exigeant « electrical », 0-1 (défaut 0.2)
    --urgent-ratio R         proportion de jobs `high` avec fenêtre serrée de 30 min (défaut 0.1)
    --fixed-ratio R          proportion de jobs engagés d'office (fixed_resource_id) (défaut 0.04)
    --goal G                 optimization_goal (défaut : non défini = minimize_travel)
    --date AAAA-MM-JJ        date du planning (défaut 2026-12-07)
    --tz +01:00              décalage horaire des dates (défaut +01:00)
    -o FICHIER               fichier de sortie (défaut stdout)

Aucune clé `_comment` n'est écrite : l'API v1 rejette les champs inconnus.
"""
import argparse
import json
import random
import sys

SECTORS = {
    "NORD": (48.90, 2.35), "SUD": (48.81, 2.35), "EST": (48.856, 2.42),
    "OUEST": (48.856, 2.28), "CENTRE": (48.8566, 2.3522),
}
DEPOT = {"id": "DEPOT", "latitude": 48.8566, "longitude": 2.3522}
GOALS = ("minimize_travel", "minimize_resources", "maximize_on_time_starts", "balance_workload")


def build_payload(n_jobs, n_resources, seed, skill_resource_ratio=0.3, skill_job_ratio=0.2,
                  urgent_ratio=0.1, fixed_ratio=0.04, date="2026-12-07", tz="+01:00", goal=None):
    rng = random.Random(seed)
    names = list(SECTORS)

    locations = [DEPOT]
    for i in range(1, n_jobs + 1):
        lat, lng = SECTORS[names[i % len(names)]]
        locations.append({
            "id": f"LOC-{i}",
            "latitude": round(lat + rng.uniform(-0.02, 0.02), 4),
            "longitude": round(lng + rng.uniform(-0.02, 0.02), 4),
        })

    resource_types = [
        {"id": "TECH_STD", "start_location_id": "DEPOT", "end_location_id": "DEPOT",
         "cost_per_kilometre": 0.4, "cost_per_hour": 15, "shift_penalty": 50, "max_jobs_per_shift": 15},
        {"id": "TECH_ELEC", "start_location_id": "DEPOT", "end_location_id": "DEPOT",
         "cost_per_kilometre": 0.5, "cost_per_hour": 20, "shift_penalty": 50, "max_jobs_per_shift": 15},
    ]

    n_skilled = min(max(1, round(n_resources * skill_resource_ratio)), n_resources)
    skilled = set(rng.sample(range(1, n_resources + 1), n_skilled))
    resources = []
    for i in range(1, n_resources + 1):
        is_skilled = i in skilled
        res = {
            "id": f"RES-{i}",
            "cost_level": "TECH_ELEC" if is_skilled else "TECH_STD",
            "shifts": [{
                "start": f"{date}T08:00:00{tz}",
                "end": f"{date}T18:00:00{tz}",
                "breaks": [{
                    "earliest_start": f"{date}T12:00:00{tz}",
                    "latest_start": f"{date}T13:30:00{tz}",
                    "duration": "PT45M",
                }],
            }],
        }
        if is_skilled:
            res["skills"] = ["electrical"]
        resources.append(res)

    idx = list(range(1, n_jobs + 1))
    skill_jobs = set(rng.sample(idx, min(round(n_jobs * skill_job_ratio), n_jobs)))
    urgent_jobs = set(rng.sample(idx, min(round(n_jobs * urgent_ratio), n_jobs)))
    fixed_jobs = set(rng.sample(idx, min(round(n_jobs * fixed_ratio), n_jobs))) if n_resources else set()

    jobs = []
    for i in idx:
        job = {
            "id": f"JOB-{i}",
            "location_id": f"LOC-{i}",
            "duration": "PT1H" if i in skill_jobs else "PT30M",
            "time_window": {"earliest_start": f"{date}T08:00:00{tz}", "latest_start": f"{date}T17:00:00{tz}"},
        }
        if i in skill_jobs:
            job["required_skills"] = ["electrical"]
        if i in urgent_jobs:
            hour = rng.randint(9, 16)
            job["priority"] = "high"
            job["time_window"] = {
                "earliest_start": f"{date}T{hour:02d}:00:00{tz}",
                "latest_start": f"{date}T{hour:02d}:30:00{tz}",
                "late_start": "forbidden",
                "start_preference": "earliest",
            }
        if i in fixed_jobs:
            job["fixed_resource_id"] = f"RES-{rng.randint(1, n_resources)}"
        jobs.append(job)

    payload = {}
    if goal:
        payload["optimization_goal"] = goal
    payload.update({"locations": locations, "resource_types": resource_types, "jobs": jobs, "resources": resources})
    return payload


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--jobs", type=int, default=100)
    p.add_argument("--resources", type=int, default=10)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--skill-resource-ratio", type=float, default=0.3)
    p.add_argument("--skill-job-ratio", type=float, default=0.2)
    p.add_argument("--urgent-ratio", type=float, default=0.1)
    p.add_argument("--fixed-ratio", type=float, default=0.04)
    p.add_argument("--goal", choices=GOALS)
    p.add_argument("--date", default="2026-12-07")
    p.add_argument("--tz", default="+01:00")
    p.add_argument("-o", "--output")
    a = p.parse_args()

    if not (1 <= a.jobs <= 2000) or not (1 <= a.resources <= 50):
        print("[ERROR] limites de l'API v1 : 1-2000 jobs, 1-50 ressources par requête", file=sys.stderr)
        sys.exit(1)

    payload = build_payload(a.jobs, a.resources, a.seed, a.skill_resource_ratio, a.skill_job_ratio,
                            a.urgent_ratio, a.fixed_ratio, a.date, a.tz, a.goal)
    out = json.dumps(payload, indent=2, ensure_ascii=False)
    if a.output:
        with open(a.output, "w", encoding="utf-8") as f:
            f.write(out + "\n")
        size_kb = len(out.encode("utf-8")) / 1024
        print(f"Écrit : {a.output} ({size_kb:.0f} Ko, limite de l'API : 1 Mo)", file=sys.stderr)
        print(f"Coût MAXIMUM si les {a.jobs} jobs sont alloués : 5 + ({a.resources} x {a.jobs}) = "
              f"{5 + a.resources * a.jobs} crédits (pire cas : jobs planifiés x ressources de la requête). "
              f"Ne jamais lancer l'appel réel sans avoir accepté ce pire cas.", file=sys.stderr)
    else:
        print(out)


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    main()
