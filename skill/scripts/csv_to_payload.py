#!/usr/bin/env python3
"""
Convertit deux fichiers CSV (interventions + techniciens) en payload Scheduler API v1 — CLI,
sans dépendance. Le chemin le plus court entre « j'ai un export Excel » et « j'ai un plan ».

Usage :
    python3 scripts/csv_to_payload.py --template ./mon-projet       # écrit jobs.csv + resources.csv d'exemple
    python3 scripts/csv_to_payload.py jobs.csv resources.csv -o payload.json
    python3 scripts/csv_to_payload.py jobs.csv resources.csv --goal minimize_resources --tz +01:00 -o payload.json

jobs.csv (séparateur , ou ;) — colonnes :
    id, latitude, longitude, duree_min, fenetre_debut, fenetre_fin      (obligatoires)
    competences (séparées par |), priorite (low/normal/high/critical), technicien_impose,
    debut_impose, retard_autorise (oui/non), tot (oui/non : démarrer au plus tôt), decoupable (oui/non)
resources.csv — colonnes :
    id, depart_latitude, depart_longitude, debut_shift, fin_shift       (obligatoires)
    arrivee_latitude, arrivee_longitude (sinon = départ), competences (séparées par |),
    pause_debut, pause_fin, pause_duree_min, cout_niveau (low/standard/high)

Dates : `2026-12-07 08:00`, `2026-12-07T08:00` ou avec offset ; l'offset --tz (défaut +01:00) est
ajouté aux dates qui n'en ont pas. Les adresses doivent déjà être des coordonnées : pour des
adresses postales, géocoder d'abord (POST /geocode, 1 crédit par lot de 10, voir snippets/).

Le résultat doit repasser par scripts/doctor.py avant tout appel réel.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

TEMPLATE_JOBS = """id;latitude;longitude;duree_min;fenetre_debut;fenetre_fin;competences;priorite;technicien_impose;debut_impose;retard_autorise;tot;decoupable
JOB-1;48.8738;2.2950;30;2026-12-07 08:00;2026-12-07 18:00;;;;;;;
JOB-2;48.8462;2.3372;60;2026-12-07 09:00;2026-12-07 12:00;electrical;high;;;non;oui;
JOB-3;48.9000;2.4000;45;2026-12-07 08:00;2026-12-07 17:00;;low;;;oui;;
"""
TEMPLATE_RESOURCES = """id;depart_latitude;depart_longitude;debut_shift;fin_shift;arrivee_latitude;arrivee_longitude;competences;pause_debut;pause_fin;pause_duree_min;cout_niveau
RES-1;48.8566;2.3522;2026-12-07 08:00;2026-12-07 18:00;;;electrical;2026-12-07 12:00;2026-12-07 13:30;45;standard
RES-2;48.8566;2.3522;2026-12-07 08:00;2026-12-07 18:00;;;;2026-12-07 12:00;2026-12-07 13:30;45;
"""
YES = {"oui", "o", "yes", "y", "true", "1", "x"}
NO = {"non", "n", "no", "false", "0"}
GOALS = ("minimize_travel", "minimize_resources", "maximize_on_time_starts", "balance_workload")


class CsvError(Exception):
    pass


def read_rows(path):
    text = Path(path).read_text(encoding="utf-8-sig")
    sample = text[:2000]
    delim = ";" if sample.count(";") > sample.count(",") else ","
    rows = list(csv.DictReader(text.splitlines(), delimiter=delim))
    return [{(k or "").strip().lower(): (v or "").strip() for k, v in r.items()} for r in rows]


def need(row, cols, where):
    for c in cols:
        if not row.get(c):
            raise CsvError(f"{where}: colonne obligatoire « {c} » vide (ligne {row.get('id') or '?'})")


def num(row, col, where):
    try:
        return float(row[col].replace(",", "."))
    except ValueError:
        raise CsvError(f"{where}: « {col} » = « {row[col]} » n'est pas un nombre (ligne {row.get('id')})") from None


def dt(value, tz, where):
    v = value.strip().replace(" ", "T")
    if len(v) == 16:
        v += ":00"
    if "T" not in v:
        raise CsvError(f"{where}: date « {value} » invalide (attendu 2026-12-07 08:00)")
    if not (v.endswith("Z") or "+" in v[10:] or "-" in v[10:]):
        v += tz
    return v


def flag(row, col):
    v = row.get(col, "").lower()
    return True if v in YES else (False if v in NO else None)


def build(jobs_rows, res_rows, tz="+01:00", goal=None):
    locations, loc_ids = [], {}

    def loc(lat, lng, prefix):
        key = (round(lat, 6), round(lng, 6))
        if key not in loc_ids:
            loc_ids[key] = f"{prefix}-{len(loc_ids) + 1}"
            locations.append({"id": loc_ids[key], "latitude": lat, "longitude": lng})
        return loc_ids[key]

    resources = []
    for r in res_rows:
        w = "resources.csv"
        need(r, ("id", "depart_latitude", "depart_longitude", "debut_shift", "fin_shift"), w)
        start = loc(num(r, "depart_latitude", w), num(r, "depart_longitude", w), "LOC")
        end = start
        if r.get("arrivee_latitude") and r.get("arrivee_longitude"):
            end = loc(num(r, "arrivee_latitude", w), num(r, "arrivee_longitude", w), "LOC")
        shift = {"start": dt(r["debut_shift"], tz, w), "end": dt(r["fin_shift"], tz, w)}
        if r.get("pause_debut") and r.get("pause_fin") and r.get("pause_duree_min"):
            shift["breaks"] = [{"earliest_start": dt(r["pause_debut"], tz, w), "latest_start": dt(r["pause_fin"], tz, w),
                                "duration": f"PT{int(float(r['pause_duree_min']))}M"}]
        res = {"id": r["id"], "start_location_id": start, "end_location_id": end, "shifts": [shift]}
        if r.get("competences"):
            res["skills"] = [s.strip() for s in r["competences"].split("|") if s.strip()]
        if r.get("cout_niveau"):
            res["cost_level"] = r["cout_niveau"]
        resources.append(res)

    jobs = []
    for r in jobs_rows:
        w = "jobs.csv"
        need(r, ("id", "latitude", "longitude", "duree_min", "fenetre_debut", "fenetre_fin"), w)
        tw = {"earliest_start": dt(r["fenetre_debut"], tz, w), "latest_start": dt(r["fenetre_fin"], tz, w)}
        if flag(r, "retard_autorise") is True:
            tw["late_start"] = "allowed"
        if flag(r, "tot") is True:
            tw["start_preference"] = "earliest"
        job = {"id": r["id"], "location_id": loc(num(r, "latitude", w), num(r, "longitude", w), "LOC"),
               "duration": f"PT{int(round(num(r, 'duree_min', w)))}M", "time_window": tw}
        if r.get("competences"):
            job["required_skills"] = [s.strip() for s in r["competences"].split("|") if s.strip()]
        if r.get("priorite"):
            job["priority"] = r["priorite"]
        if r.get("technicien_impose"):
            job["fixed_resource_id"] = r["technicien_impose"]
        if r.get("debut_impose"):
            job["fixed_start"] = dt(r["debut_impose"], tz, w)
        if flag(r, "decoupable") is True:
            job["split_allowed"] = True
        jobs.append(job)

    payload = {}
    if goal:
        payload["optimization_goal"] = goal
    payload.update({"locations": locations, "jobs": jobs, "resources": resources})
    return payload


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("jobs_csv", nargs="?")
    ap.add_argument("resources_csv", nargs="?")
    ap.add_argument("-o", "--output")
    ap.add_argument("--tz", default="+01:00", help="décalage ajouté aux dates sans offset (défaut +01:00)")
    ap.add_argument("--goal", choices=GOALS)
    ap.add_argument("--template", metavar="DOSSIER", help="écrit jobs.csv et resources.csv d'exemple dans ce dossier")
    a = ap.parse_args()

    if a.template:
        d = Path(a.template)
        d.mkdir(parents=True, exist_ok=True)
        (d / "jobs.csv").write_text(TEMPLATE_JOBS, encoding="utf-8")
        (d / "resources.csv").write_text(TEMPLATE_RESOURCES, encoding="utf-8")
        print(f"Écrit {d / 'jobs.csv'} et {d / 'resources.csv'} — remplace par tes données, puis :\n"
              f"  python3 scripts/csv_to_payload.py {d / 'jobs.csv'} {d / 'resources.csv'} -o payload.json\n"
              f"  python3 scripts/doctor.py payload.json")
        return
    if not (a.jobs_csv and a.resources_csv):
        ap.print_help()
        sys.exit(2)
    try:
        payload = build(read_rows(a.jobs_csv), read_rows(a.resources_csv), a.tz, a.goal)
    except (CsvError, OSError) as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        sys.exit(1)
    out = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    if a.output:
        Path(a.output).write_text(out, encoding="utf-8")
        print(f"Écrit {a.output} : {len(payload['jobs'])} jobs, {len(payload['resources'])} ressources, "
              f"{len(payload['locations'])} lieux. Prochaine étape : nomadia doctor (ou python scripts/doctor.py) {a.output}", file=sys.stderr)
    else:
        sys.stdout.write(out)


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    main()
