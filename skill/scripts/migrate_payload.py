#!/usr/bin/env python3
"""
Migre un payload de l'ANCIEN schéma Scheduler API (skill <= 1.37, sla/requirements/
custom_duration...) vers l'API v1 (time_window/required_skills/duration..., voir
reference/entities.md, table « Correspondance »). CLI, sans dépendance.

Conversion « au mieux » : tout ce qui n'a pas d'équivalent exact est listé dans un rapport
(stderr) au lieu d'être perdu en silence. Le payload produit doit TOUJOURS repasser par
scripts/doctor.py avant un appel réel.

Usage :
    python3 scripts/migrate_payload.py ancien.json -o nouveau.json
    python3 scripts/migrate_payload.py ancien.json --tz +01:00   # ajoute l'offset aux dates naïves
    python3 scripts/migrate_payload.py ancien.json            # JSON sur stdout, rapport sur stderr

Ce qui n'a PAS d'équivalent dans l'API v1 (signalé dans le rapport, pas migré) : pénalités
chiffrées de SLA (`penalty_per_hour` -> approchée par `start_preference: earliest`,
`base_jeopardy_penalty` -> `late_start: forbidden`), `appointment_sla` (sa fenêtre devient le
`time_window`, `priority: high`), `value_per_hour` au niveau du job, `locality`,
`availabilities`/`unavailabilities` sur le job, `duration_in_half_days`, et les champs de
l'offre complète.
"""
import argparse
import json
import sys

PREDEFINED_JOB = {"low", "normal", "high", "critical"}
PREDEFINED_RES = {"low", "standard", "high"}
OFFRE_COMPLETE = {"job_resources", "parts", "job_parts", "resource_parts", "job_resource_parts",
                  "pre_requisite_definitions", "schedule_definitions", "schedule_definition",
                  "job_availability_patterns", "resource_availability_patterns", "day_patterns",
                  "appointment_priority"}
RT_RENAMES = {
    "maximum_jobs_per_shift": "max_jobs_per_shift",
    "minimum_jobs_per_shift": "min_jobs_per_shift",
    "maximum_travel_time_from_start_location": "max_travel_time_from_start_location",
    "maximum_individual_travel_time": "max_individual_travel_time",
    "maximum_travel_time_per_shift": "max_travel_time_per_shift",
}
RT_KEEP = {"start_location_id", "end_location_id", "cost_per_kilometre", "cost_per_hour",
           "pre_shift_travel_period", "post_shift_travel_period", "overtime_period",
           "overtime_cost_multiplier", "shift_penalty", "travel_time_multiplier", "work_time_multiplier"}


def migrate(old):
    report = []
    new = {}

    def note(msg):
        report.append(msg)

    for k in old:
        if k in OFFRE_COMPLETE:
            note(f"racine: \"{k}\" supprimé (mécanisme de l'offre complète, rejeté par l'API v1) — voir reference/offre-complete-nomadia.md")
        elif k.startswith("_"):
            note(f"racine: \"{k}\" supprimé (l'API rejette les champs inconnus)")
        elif k not in ("locations", "job_types", "resource_types", "jobs", "resources", "optimization_goal"):
            note(f"racine: \"{k}\" inconnu, supprimé")
    if "optimization_goal" in old:
        new["optimization_goal"] = old["optimization_goal"]

    # locations
    new["locations"] = []
    for loc in old.get("locations", []):
        n = {k: loc[k] for k in ("id", "latitude", "longitude", "additional_travel_time") if k in loc}
        if "locality" in loc:
            note(f"location {loc.get('id')}: locality \"{loc['locality']}\" supprimée (plus de regroupement par locality)")
        new["locations"].append(n)

    # job types -> job_types custom ; l'ancien "DEFAULT" devient un override de "normal"
    old_jt = {t.get("id"): t for t in old.get("job_types", [])}
    jt_dur = {}
    new_jt = []
    for t in old.get("job_types", []):
        tid = t.get("id")
        if "custom_duration" in t:
            jt_dur[tid] = t["custom_duration"]
        if t.get("duration_in_half_days"):
            note(f"job_type {tid}: duration_in_half_days supprimé — exprimer en `duration` sur chaque job")
        target = "normal" if tid == "DEFAULT" else tid
        if target in PREDEFINED_JOB and tid != "DEFAULT":
            note(f"job_type {tid}: porte le nom d'un type prédéfini — il le surcharge champ par champ")
        n = {"id": target}
        if t.get("requirements"):
            n["required_skills"] = t["requirements"]
        for k in ("value_per_hour", "split_allowed"):
            if k in t:
                n[k] = t[k]
        if len(n) > 1:
            new_jt.append(n)
        elif tid != "DEFAULT":
            new_jt.append(n)
    if new_jt:
        new["job_types"] = new_jt

    # resource types -> resource_types custom ; "DEFAULT" devient un override de "standard"
    new_rt = []
    for t in old.get("resource_types", []):
        tid = t.get("id")
        n = {"id": "standard" if tid == "DEFAULT" else tid}
        if t.get("requirements"):
            n["skills"] = t["requirements"]
        for k in RT_KEEP:
            if k in t:
                n[k] = t[k]
        for ok, nk in RT_RENAMES.items():
            if ok in t:
                n[nk] = t[ok]
        if "overtime_cost_multiplier" in t:
            pass
        elif any(k in t for k in ("overtime_period",)):
            note(f"resource_type {tid}: overtime_cost_multiplier absent — son défaut est passé de 5 à 1.5 dans l'API v1, fixe-le si tu veux l'ancien coût")
        new_rt.append(n)
    if new_rt:
        new["resource_types"] = new_rt

    # resources
    new["resources"] = []
    for r in old.get("resources", []):
        n = {"id": r.get("id")}
        rt = r.get("resource_type_id")
        if rt and rt != "DEFAULT":
            n["cost_level"] = rt
        if r.get("requirements"):
            n["skills"] = r["requirements"]
        for k in ("start_location_id", "end_location_id"):
            if k in r:
                n[k] = r[k]
        shifts = []
        for sh in r.get("shifts", []):
            ns = {"start": sh.get("start_date_time"), "end": sh.get("end_date_time")}
            for k in ("start_location_id", "end_location_id"):
                if k in sh:
                    ns[k] = sh[k]
            brs = []
            for br in sh.get("breaks", []):
                nb = {}
                for ok, nk in (("earliest_start_date_time", "earliest_start"),
                               ("latest_start_date_time", "latest_start"),
                               ("fixed_date_time", "fixed_start"), ("duration", "duration")):
                    if ok in br:
                        nb[nk] = br[ok]
                brs.append(nb)
            if brs:
                ns["breaks"] = brs
            shifts.append(ns)
        if shifts:
            n["shifts"] = shifts
        uns = []
        for u in r.get("unavailabilities", []):
            nu = {"start": u.get("start_date_time"), "end": u.get("end_date_time")}
            if "location_id" in u:
                nu["location_id"] = u["location_id"]
            uns.append(nu)
        if uns:
            n["unavailabilities"] = uns
        new["resources"].append(n)

    # jobs
    new["jobs"] = []
    for j in old.get("jobs", []):
        jid = j.get("id")
        n = {"id": jid, "location_id": j.get("location_id")}
        jt = j.get("job_type_id")
        # durée
        dur = j.get("custom_duration") or jt_dur.get(jt) or jt_dur.get("DEFAULT")
        if not dur:
            dur = "PT1H"
            note(f"job {jid}: aucune durée (custom_duration absent, ni sur le job type) — `duration` mise à PT1H par défaut, À VÉRIFIER")
        if j.get("duration_in_half_days"):
            note(f"job {jid}: duration_in_half_days supprimé — `duration` reprise de custom_duration/job type, À VÉRIFIER")
        n["duration"] = dur
        # fenêtre
        sla, appt = j.get("sla") or {}, j.get("appointment_sla")
        base = appt if isinstance(appt, dict) else sla
        tw = {"earliest_start": base.get("earliest_start_date_time"),
              "latest_start": base.get("latest_start_date_time")}
        if isinstance(appt, dict):
            note(f"job {jid}: appointment_sla supprimé — sa fenêtre est devenue le time_window (priority high)")
        if (base.get("penalty_per_hour") or 0) > 0:
            tw["start_preference"] = "earliest"
        if (base.get("base_jeopardy_penalty") or 0) > 0:
            tw["late_start"] = "forbidden"
        if base.get("penalty_per_hour_jeopardy"):
            note(f"job {jid}: penalty_per_hour_jeopardy supprimé (pas d'équivalent)")
        tw = {k: v for k, v in tw.items() if v is not None}
        for k in ("earliest_start", "latest_start"):
            if k not in tw:
                note(f"job {jid}: time_window.{k} À COMPLÉTER — absent de l'ancien sla "
                     f"({k.replace('_start', '_start_date_time')} attendu) ; l'API v1 l'exige")
        n["time_window"] = tw
        # priorité = ancien job type
        if isinstance(appt, dict):
            n["priority"] = "high"
        elif jt and jt != "DEFAULT":
            n["priority"] = jt
        if j.get("requirements"):
            n["required_skills"] = j["requirements"]
        for k in ("fixed_resource_id", "split_allowed"):
            if k in j:
                n[k] = j[k]
        if "fixed_date_time" in j:
            n["fixed_start"] = j["fixed_date_time"]
        if "value_per_hour" in j:
            note(f"job {jid}: value_per_hour={j['value_per_hour']} supprimé (n'existe plus que sur job_types[]) — créer un job type dédié si cette valeur compte")
        for k in ("availabilities", "unavailabilities"):
            if j.get(k):
                note(f"job {jid}: {k} supprimé (plus de fenêtres de disponibilité sur le job) — resserrer le time_window si besoin")
        new["jobs"].append(n)
    return new, report


DT_KEYS = {"earliest_start", "latest_start", "start", "end", "fixed_start"}


def add_offset(obj, tz):
    """Ajoute un décalage horaire (ex. +01:00) aux date-time naïfs — la doc v1 attend ISO 8601 avec offset."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in DT_KEYS and isinstance(v, str) and "T" in v and not (v.endswith("Z") or "+" in v[10:] or "-" in v[10:]):
                obj[k] = v + tz
            else:
                add_offset(v, tz)
    elif isinstance(obj, list):
        for x in obj:
            add_offset(x, tz)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input")
    ap.add_argument("-o", "--output")
    ap.add_argument("--tz", help="décalage à ajouter aux dates sans offset, ex. +01:00 (recommandé : la doc v1 attend un offset)")
    args = ap.parse_args()
    try:
        with open(args.input, encoding="utf-8") as f:
            old = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        print(f"[ERROR] {args.input} illisible : {e}", file=sys.stderr)
        sys.exit(1)
    new, report = migrate(old)
    if args.tz:
        add_offset(new, args.tz)
    out = json.dumps(new, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(out)
    else:
        sys.stdout.write(out)
    if report:
        print(f"\n{len(report)} point(s) à relire après migration :", file=sys.stderr)
        for r in report:
            print(f"  - {r}", file=sys.stderr)
    print("Migration terminée — relance scripts/doctor.py sur le résultat avant tout appel réel.", file=sys.stderr)


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    main()
