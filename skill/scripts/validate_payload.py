#!/usr/bin/env python3
"""
Validateur de payload Scheduler API (Nomadia, API v1) — CLI, sans dépendance.

À lancer AVANT tout appel réel : attrape sans consommer de crédits les erreurs que l'API
renverrait en HTTP 400 (`invalid_request`), plus quelques pièges qui donnent un plan
décevant sans erreur (compétences sensibles à la casse, durée plus longue que tout shift...).

Il suit le schéma de reference/entities.md (API v1, doc publique du 03/12/2026). Point clé :
**l'API rejette les champs inconnus**. Tout champ absent du schéma est donc une [ERROR] ici,
y compris les champs de l'ancien schéma (sla, requirements, custom_duration...) — le message
indique le nouveau nom, et scripts/migrate_payload.py convertit un ancien payload.

Usage :
    python3 scripts/validate_payload.py payload.json
    cat payload.json | python3 scripts/validate_payload.py -

Sortie : exit 0 si aucune erreur, 1 sinon. [ERROR] = l'API refusera (ou le plan sera
inexploitable) ; [WARN] = suspect, à vérifier.
"""
import json
import re
import sys
from datetime import datetime

OPTIMIZATION_GOALS = {"minimize_travel", "minimize_resources", "maximize_on_time_starts", "balance_workload"}
PREDEFINED_JOB_TYPES = {"low", "normal", "high", "critical"}
PREDEFINED_RESOURCE_TYPES = {"low", "standard", "high"}
LATE_START = {"forbidden", "allowed"}
START_PREFERENCE = {"none", "earliest"}
MAX_JOBS, MAX_RESOURCES = 2000, 50
MAX_BODY_BYTES = 1_000_000  # 1 Mo, doc quick-start

ROOT_KEYS = {"jobs", "resources", "locations", "resource_types", "job_types", "optimization_goal"}
ROOT_REQUIRED = ("jobs", "resources", "locations")

# entité -> (champs autorisés, champs requis)
SCHEMA = {
    "job": ({"id", "location_id", "duration", "time_window", "priority", "fixed_resource_id",
             "required_skills", "split_allowed", "fixed_start"},
            ("id", "duration", "location_id", "time_window")),
    "time_window": ({"earliest_start", "latest_start", "late_start", "start_preference"},
                    ("earliest_start", "latest_start")),
    "job_type": ({"id", "required_skills", "value_per_hour", "split_allowed"}, ("id",)),
    "resource": ({"id", "cost_level", "max_overtime", "shifts", "unavailabilities", "skills",
                  "start_location_id", "end_location_id"}, ("id",)),
    "resource_type": ({"id", "start_location_id", "end_location_id", "skills", "cost_per_kilometre",
                       "cost_per_hour", "max_travel_time_from_start_location",
                       "max_individual_travel_time", "max_travel_time_per_shift",
                       "travel_time_multiplier", "work_time_multiplier", "min_jobs_per_shift",
                       "max_jobs_per_shift", "pre_shift_travel_period", "post_shift_travel_period",
                       "overtime_period", "overtime_cost_multiplier", "shift_penalty"}, ("id",)),
    "location": ({"id", "latitude", "longitude", "additional_travel_time"},
                 ("id", "latitude", "longitude")),
    "shift": ({"start", "end", "breaks", "start_location_id", "end_location_id"}, ("start", "end")),
    "break": ({"earliest_start", "latest_start", "duration", "fixed_start"}, ()),
    "unavailability": ({"start", "end", "location_id"}, ("start", "end")),
}

DURATION_FIELDS = {"duration", "max_overtime", "additional_travel_time",
                   "max_travel_time_from_start_location", "max_individual_travel_time",
                   "max_travel_time_per_shift", "pre_shift_travel_period",
                   "post_shift_travel_period", "overtime_period"}

# Champs de l'ancien schéma (skill <= 1.37) -> explication de la migration.
LEGACY_HINTS = {
    "sla": "remplacé par `time_window` {earliest_start, latest_start, late_start, start_preference}",
    "appointment_sla": "supprimé — utiliser un `time_window` serré + `priority` \"high\"/\"critical\"",
    "custom_duration": "renommé `duration` (obligatoire sur chaque job)",
    "duration_in_half_days": "supprimé — exprimer en `duration` ISO 8601",
    "job_type_id": "remplacé par `priority` (id d'un job type : low/normal/high/critical ou custom)",
    "resource_type_id": "remplacé par `cost_level` (id d'un resource type : low/standard/high ou custom)",
    "requirements": "renommé `required_skills` (job/job type) ou `skills` (resource/resource type)",
    "fixed_date_time": "renommé `fixed_start`",
    "start_date_time": "renommé `start` (shift, unavailability)",
    "end_date_time": "renommé `end` (shift, unavailability)",
    "earliest_start_date_time": "renommé `earliest_start`",
    "latest_start_date_time": "renommé `latest_start`",
    "maximum_jobs_per_shift": "renommé `max_jobs_per_shift`",
    "minimum_jobs_per_shift": "renommé `min_jobs_per_shift`",
    "maximum_travel_time_from_start_location": "renommé `max_travel_time_from_start_location`",
    "maximum_individual_travel_time": "renommé `max_individual_travel_time`",
    "maximum_travel_time_per_shift": "renommé `max_travel_time_per_shift`",
    "locality": "supprimé (plus de regroupement par locality)",
    "availabilities": "supprimé (plus de fenêtres de disponibilité sur le job — utiliser `time_window`)",
    "unavailabilities": "supprimé sur le job (seules les ressources ont des `unavailabilities`)",
    "value_per_hour": "n'existe plus que sur `job_types[]`",
    "penalty_per_hour": "supprimé — `time_window.start_preference: \"earliest\"` pousse à planifier tôt",
    "base_jeopardy_penalty": "supprimé — voir `time_window.late_start` et `priority`",
    "penalty_per_hour_jeopardy": "supprimé",
}

# Mécanismes de l'offre complète : l'API v1 rejette ces clés (champ inconnu).
OFFRE_COMPLETE_KEYS = {
    "job_resources": "job multi-ressources (reference/offre-complete-nomadia.md §1)",
    "parts": "pièces/stock (§2)", "job_parts": "pièces/stock (§2)", "resource_parts": "pièces/stock (§2)",
    "job_resource_parts": "pièces/stock (§2)",
    "pre_requisite_definitions": "ordre entre jobs (§3)",
    "schedule_definitions": "horizon borné (§4)", "schedule_definition": "horizon borné (§4)",
    "job_availability_patterns": "disponibilité récurrente (§5)",
    "resource_availability_patterns": "disponibilité récurrente (§5)", "day_patterns": "disponibilité récurrente (§5)",
    "appointment_priority": "priorité de rendez-vous dédiée (§6)",
}

_DURATION_RE = re.compile(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?)?")


def iso_duration_to_seconds(s):
    """Durée ISO 8601 (PT1H30M, P1D...) -> secondes, ou None si invalide."""
    if not isinstance(s, str) or not s.startswith("P") or s in ("P", "PT"):
        return None
    m = _DURATION_RE.fullmatch(s)
    if not m:
        return None
    d, h, mi, se = (float(x) if x else 0 for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + se


def parse_dt(s):
    """date-time ISO 8601 -> datetime, ou None si invalide."""
    if not isinstance(s, str):
        return None
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        return None


def _has_offset(dt):
    return dt is not None and dt.tzinfo is not None


def _cmp(a, b):
    """Compare deux datetimes ; naïf vs avec offset -> None (non comparable)."""
    if a is None or b is None or _has_offset(a) != _has_offset(b):
        return None
    return (a > b) - (a < b)


def validate(payload):
    errors, warnings = [], []
    if not isinstance(payload, dict):
        return ["le payload doit être un objet JSON"], warnings

    def unknown_keys(label, obj, kind):
        allowed, required = SCHEMA[kind]
        for k in obj:
            if k in allowed:
                continue
            hint = LEGACY_HINTS.get(k) or OFFRE_COMPLETE_KEYS.get(k)
            if k in OFFRE_COMPLETE_KEYS:
                errors.append(f"{label}: champ \"{k}\" inconnu — mécanisme de l'offre complète "
                              f"({hint}), rejeté par l'API v1 (400). Voir reference/offre-complete-nomadia.md")
            elif k in LEGACY_HINTS and LEGACY_HINTS[k]:
                errors.append(f"{label}: champ \"{k}\" de l'ancien schéma — {hint} "
                              f"(scripts/migrate_payload.py convertit un ancien payload)")
            else:
                errors.append(f"{label}: champ \"{k}\" inconnu — l'API rejette les champs inconnus (400). "
                              f"Champs valides : {', '.join(sorted(allowed))}")
        for k in required:
            if obj.get(k) in (None, ""):
                errors.append(f"{label}: champ obligatoire \"{k}\" manquant")

    def check_durations(label, obj):
        for f in DURATION_FIELDS & obj.keys():
            if obj[f] is not None and iso_duration_to_seconds(obj[f]) is None:
                errors.append(f"{label}: {f} \"{obj[f]}\" n'est pas une durée ISO 8601 valide (ex. PT30M, PT1H30M)")

    def check_dt(label, field, value):
        dt = parse_dt(value)
        if value is not None and dt is None:
            errors.append(f"{label}: {field} \"{value}\" n'est pas une date ISO 8601 valide")
        elif dt is not None and not _has_offset(dt):
            warnings.append(f"{label}: {field} \"{value}\" sans décalage horaire — la doc indique "
                            f"ISO 8601 avec offset (ex. 2026-11-02T08:00:00+01:00)")
        return dt

    def check_skills(label, field, value):
        if value is None:
            return []
        if not isinstance(value, list) or any(not isinstance(x, str) for x in value):
            errors.append(f"{label}: {field} doit être une liste de chaînes (ex. [\"electrical\"])")
            return []
        return value

    def check_unique_ids(kind, items):
        seen = set()
        for it in items:
            i = it.get("id") if isinstance(it, dict) else None
            if i in seen:
                errors.append(f"{kind}: id \"{i}\" en double")
            seen.add(i)
        return seen

    # --- racine ---------------------------------------------------------------------------
    for k in payload:
        if k in ROOT_KEYS:
            continue
        if k in OFFRE_COMPLETE_KEYS:
            errors.append(f"payload: clé \"{k}\" inconnue — mécanisme de l'offre complète "
                          f"({OFFRE_COMPLETE_KEYS[k]}), rejeté par l'API v1. Voir reference/offre-complete-nomadia.md")
        elif k.startswith("_"):
            errors.append(f"payload: clé \"{k}\" (commentaire ?) — l'API rejette tout champ inconnu, "
                          f"y compris un `_comment`. Retire-la avant l'appel")
        else:
            errors.append(f"payload: clé racine \"{k}\" inconnue — l'API rejette les champs inconnus. "
                          f"Clés valides : {', '.join(sorted(ROOT_KEYS))}")
    for k in ROOT_REQUIRED:
        if not isinstance(payload.get(k), list):
            errors.append(f"payload: \"{k}\" obligatoire (liste)")
    goal = payload.get("optimization_goal")
    if goal is not None and goal not in OPTIMIZATION_GOALS:
        errors.append(f"optimization_goal \"{goal}\" invalide — valeurs : {', '.join(sorted(OPTIMIZATION_GOALS))}")

    locations = [x for x in payload.get("locations") or [] if isinstance(x, dict)]
    jobs = [x for x in payload.get("jobs") or [] if isinstance(x, dict)]
    resources = [x for x in payload.get("resources") or [] if isinstance(x, dict)]
    job_types = [x for x in payload.get("job_types") or [] if isinstance(x, dict)]
    resource_types = [x for x in payload.get("resource_types") or [] if isinstance(x, dict)]

    if len(jobs) > MAX_JOBS:
        errors.append(f"{len(jobs)} jobs > limite de {MAX_JOBS} par requête (400 too_many_jobs) — découper en lots")
    if len(resources) > MAX_RESOURCES:
        errors.append(f"{len(resources)} ressources > limite de {MAX_RESOURCES} par requête (400 too_many_resources)")
    try:
        size = len(json.dumps(payload).encode("utf-8"))
        if size > MAX_BODY_BYTES:
            errors.append(f"corps de {size} octets > 1 Mo — rejeté avant l'API, sans corps JSON d'erreur")
    except (TypeError, ValueError):
        pass

    loc_ids = check_unique_ids("location", locations)
    job_ids = check_unique_ids("job", jobs)
    resource_ids = check_unique_ids("resource", resources)
    job_type_ids = check_unique_ids("job_type", job_types)
    res_type_ids = check_unique_ids("resource_type", resource_types)
    jt_by_id = {t.get("id"): t for t in job_types}
    rt_by_id = {t.get("id"): t for t in resource_types}
    if not job_ids and payload.get("jobs") == []:
        warnings.append("jobs est vide — l'appel coûterait 5 crédits sans rien planifier")

    # --- locations ------------------------------------------------------------------------
    for loc in locations:
        label = f"location {loc.get('id')}"
        unknown_keys(label, loc, "location")
        check_durations(label, loc)
        lat, lng = loc.get("latitude"), loc.get("longitude")
        for name, v, lim in (("latitude", lat, 90), ("longitude", lng, 180)):
            if v is not None and (not isinstance(v, (int, float)) or isinstance(v, bool)):
                errors.append(f"{label}: {name} doit être un nombre")
            elif isinstance(v, (int, float)) and abs(v) > lim:
                errors.append(f"{label}: {name}={v} hors plage [-{lim},{lim}] -> lat/lng probablement inversées")

    # --- job types ------------------------------------------------------------------------
    for jt in job_types:
        label = f"job_type {jt.get('id')}"
        unknown_keys(label, jt, "job_type")
        check_skills(label, "required_skills", jt.get("required_skills"))
        v = jt.get("value_per_hour")
        if v is not None and (not isinstance(v, (int, float)) or v < 0):
            errors.append(f"{label}: value_per_hour doit être un nombre >= 0")
        if v == 0:
            warnings.append(f"{label}: value_per_hour = 0 -> ses jobs risquent de ne jamais être planifiés (ZeroValue)")

    # --- resource types -------------------------------------------------------------------
    for rt in resource_types:
        label = f"resource_type {rt.get('id')}"
        unknown_keys(label, rt, "resource_type")
        check_durations(label, rt)
        check_skills(label, "skills", rt.get("skills"))
        for key in ("start_location_id", "end_location_id"):
            if rt.get(key) and rt[key] not in loc_ids:
                errors.append(f"{label}: {key} \"{rt[key]}\" absent de locations[]")
        lo, hi = rt.get("min_jobs_per_shift"), rt.get("max_jobs_per_shift")
        if isinstance(lo, int) and isinstance(hi, int) and lo > hi:
            errors.append(f"{label}: min_jobs_per_shift ({lo}) > max_jobs_per_shift ({hi})")

    # --- compétences effectives des ressources --------------------------------------------
    resource_skills = set()
    for r in resources:
        rt = rt_by_id.get(r.get("cost_level"), {})
        resource_skills |= set(r.get("skills") or []) | set(rt.get("skills") or [])
    lower_map = {}
    for s in resource_skills:
        lower_map.setdefault(s.lower(), set()).add(s)

    # --- resources ------------------------------------------------------------------------
    longest_shift = 0.0
    for r in resources:
        rid = r.get("id", "<sans id>")
        label = f"resource {rid}"
        unknown_keys(label, r, "resource")
        check_durations(label, r)
        check_skills(label, "skills", r.get("skills"))
        cl = r.get("cost_level")
        if cl is not None and cl not in PREDEFINED_RESOURCE_TYPES and cl not in res_type_ids:
            errors.append(f"{label}: cost_level \"{cl}\" ni prédéfini (low/standard/high) ni présent dans resource_types[]")
        rt = rt_by_id.get(cl, {})
        for key in ("start_location_id", "end_location_id"):
            val = r.get(key)
            if val and val not in loc_ids:
                errors.append(f"{label}: {key} \"{val}\" absent de locations[]")
            elif not val and not rt.get(key):
                warnings.append(f"{label}: {key} non défini (ni sur la ressource ni sur son resource_type) — "
                                f"point de départ/arrivée indéterminé")

        shifts = [s for s in r.get("shifts") or [] if isinstance(s, dict)]
        if not shifts:
            warnings.append(f"{label}: aucun shift défini -> ne pourra jamais être affectée")
        for i, sh in enumerate(shifts):
            slabel = f"{label} shift #{i + 1}"
            unknown_keys(slabel, sh, "shift")
            s, e = check_dt(slabel, "start", sh.get("start")), check_dt(slabel, "end", sh.get("end"))
            c = _cmp(s, e)
            if c is not None and c >= 0:
                errors.append(f"{slabel}: start >= end ({sh.get('start')} >= {sh.get('end')})")
            elif s and e and c is not None:
                longest_shift = max(longest_shift, (e - s).total_seconds())
            for key in ("start_location_id", "end_location_id"):
                if sh.get(key) and sh[key] not in loc_ids:
                    errors.append(f"{slabel}: {key} \"{sh[key]}\" absent de locations[]")
            for j, br in enumerate(b for b in sh.get("breaks") or [] if isinstance(b, dict)):
                blabel = f"{slabel} break #{j + 1}"
                unknown_keys(blabel, br, "break")
                check_durations(blabel, br)
                be = check_dt(blabel, "earliest_start", br.get("earliest_start"))
                bl = check_dt(blabel, "latest_start", br.get("latest_start"))
                c = _cmp(be, bl)
                if c is not None and c > 0:
                    errors.append(f"{blabel}: earliest_start > latest_start")
                check_dt(blabel, "fixed_start", br.get("fixed_start"))
                if br.get("duration") is None:
                    warnings.append(f"{blabel}: pas de duration — la pause risque d'être ignorée ou refusée")
        for i, un in enumerate(u for u in r.get("unavailabilities") or [] if isinstance(u, dict)):
            ulabel = f"{label} unavailability #{i + 1}"
            unknown_keys(ulabel, un, "unavailability")
            s, e = check_dt(ulabel, "start", un.get("start")), check_dt(ulabel, "end", un.get("end"))
            c = _cmp(s, e)
            if c is not None and c >= 0:
                errors.append(f"{ulabel}: start >= end ({un.get('start')} >= {un.get('end')})")
            if un.get("location_id") and un["location_id"] not in loc_ids:
                errors.append(f"{ulabel}: location_id \"{un['location_id']}\" absent de locations[]")

    # --- jobs -----------------------------------------------------------------------------
    for job in jobs:
        jid = job.get("id", "<sans id>")
        label = f"job {jid}"
        unknown_keys(label, job, "job")
        check_durations(label, job)
        if job.get("location_id") and job["location_id"] not in loc_ids:
            errors.append(f"{label}: location_id \"{job['location_id']}\" absent de locations[]")
        pr = job.get("priority")
        if pr is not None and pr not in PREDEFINED_JOB_TYPES and pr not in job_type_ids:
            errors.append(f"{label}: priority \"{pr}\" ni prédéfinie (low/normal/high/critical) ni présente dans job_types[]")
        if job.get("fixed_resource_id") and job["fixed_resource_id"] not in resource_ids:
            errors.append(f"{label}: fixed_resource_id \"{job['fixed_resource_id']}\" absent de resources[]")

        tw = job.get("time_window")
        s = e = None
        if isinstance(tw, dict):
            twl = f"{label} time_window"
            unknown_keys(twl, tw, "time_window")
            s, e = check_dt(twl, "earliest_start", tw.get("earliest_start")), check_dt(twl, "latest_start", tw.get("latest_start"))
            c = _cmp(s, e)
            if c is not None and c > 0:
                errors.append(f"{twl}: earliest_start > latest_start")
            if tw.get("late_start") is not None and tw["late_start"] not in LATE_START:
                errors.append(f"{twl}: late_start \"{tw['late_start']}\" invalide — valeurs : forbidden, allowed")
            if tw.get("start_preference") is not None and tw["start_preference"] not in START_PREFERENCE:
                errors.append(f"{twl}: start_preference \"{tw['start_preference']}\" invalide — valeurs : none, earliest")
        elif tw is not None:
            errors.append(f"{label}: time_window doit être un objet {{earliest_start, latest_start}}")

        fs = check_dt(label, "fixed_start", job.get("fixed_start"))
        if fs and s and e and _cmp(fs, s) is not None and (_cmp(fs, s) < 0 or _cmp(fs, e) > 0):
            warnings.append(f"{label}: fixed_start hors de sa time_window — conflit possible (InvalidFixedJobsInPossibleRoute)")

        req = check_skills(label, "required_skills", job.get("required_skills"))
        req = list(req) + list((jt_by_id.get(pr) or {}).get("required_skills") or [])
        for sk in req:
            if sk in resource_skills:
                continue
            near = lower_map.get(sk.lower())
            if near:
                errors.append(f"{label}: compétence \"{sk}\" absente des ressources, mais \"{sorted(near)[0]}\" "
                              f"existe — la casse compte (\"Electrical\" ≠ \"electrical\"), le job ne serait pas planifié")
            else:
                warnings.append(f"{label}: compétence \"{sk}\" possédée par aucune ressource -> job jamais planifié")

        dur = iso_duration_to_seconds(job.get("duration"))
        split_ok = job.get("split_allowed") or (jt_by_id.get(pr) or {}).get("split_allowed")
        if dur and longest_shift and dur > longest_shift and not split_ok:
            warnings.append(f"{label}: duration {job['duration']} plus longue que tout shift "
                            f"({longest_shift / 3600:.1f} h max) et split_allowed absent -> jamais planifié")

    # --- fixations manuelles : l'API les applique en priorité absolue, sans aucune alerte ----
    # (chevauchement, compétence manquante, hors horaires) : on les signale avant l'appel.
    res_by_id = {r.get("id"): r for r in resources if isinstance(r, dict)}
    pinned = {}
    for job in jobs:
        rid, fs = job.get("fixed_resource_id"), parse_dt(job.get("fixed_start"))
        if not rid or rid not in res_by_id:
            continue
        r = res_by_id[rid]
        rtype = rt_by_id.get(r.get("cost_level")) or {}
        have = set(r.get("skills") or []) | set((rtype or {}).get("skills") or [])
        need = set(job.get("required_skills") or []) | set((jt_by_id.get(job.get("priority")) or {}).get("required_skills") or [])
        if need - have:
            warnings.append(f"job {job.get('id')}: fixé sur {rid}, qui n'a pas {', '.join(sorted(need - have))} — "
                            f"l'API applique la fixation sans le signaler")
        if fs is None:
            continue
        dur = iso_duration_to_seconds(job.get("duration")) or 0
        shifts = [(parse_dt(sh.get("start")), parse_dt(sh.get("end"))) for sh in (r.get("shifts") or []) if isinstance(sh, dict)]
        if shifts and not any(a_ and b_ and _cmp(a_, fs) is not None and _cmp(a_, fs) <= 0 and _cmp(fs, b_) < 0 for a_, b_ in shifts):
            warnings.append(f"job {job.get('id')}: fixed_start {job.get('fixed_start')} hors des horaires de {rid} — "
                            f"l'API applique la fixation sans le signaler")
        pinned.setdefault(rid, []).append((fs, dur, job.get("id")))
    for rid, lst in pinned.items():
        try:
            lst.sort(key=lambda x: x[0].timestamp() if x[0].tzinfo else x[0].replace().timestamp())
        except (TypeError, ValueError, OverflowError):
            continue
        for (a_, da, ja), (b_, _db, jb) in zip(lst, lst[1:]):
            if a_.tzinfo is not None and b_.tzinfo is not None and (b_ - a_).total_seconds() < da:
                warnings.append(f"jobs {ja} et {jb}: fixés sur {rid} à des heures qui se chevauchent — "
                                f"l'API ne le signale pas, le planning serait intenable")

    # --- décalages horaires : un même payload doit parler d'un seul fuseau, heure d'été comprise --------
    offsets = set(re.findall(r'"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?([+-]\d{2}:\d{2}|Z)"', json.dumps(payload)))
    if len(offsets) > 1:
        warnings.append(f"décalages horaires mélangés ({', '.join(sorted(offsets))}) : vérifie qu'ils correspondent bien "
                        f"à l'heure locale de chaque date (heure d'été +02:00 / hiver +01:00 en France) — l'API ne convertit rien")

    # --- retard autorisé : aucun plafond côté API ---------------------------------------
    late_ok = [j.get("id") for j in jobs if isinstance(j.get("time_window"), dict)
               and j["time_window"].get("late_start") == "allowed"]
    if late_ok:
        ex = ", ".join(str(i) for i in late_ok[:3]) + ("…" if len(late_ok) > 3 else "")
        warnings.append(f"{len(late_ok)} job(s) avec late_start: allowed ({ex}) — le retard n'a pas de plafond : un "
                        "démarrage peut glisser de plusieurs heures, voire à un autre jour. Garder `forbidden` sur les "
                        "rendez-vous promis ; sinon contrôler les retards dans la réponse (nomadia kpi les liste)")

    # --- cohérence globale ----------------------------------------------------------------
    if jobs and resources and not any(r.get("shifts") for r in resources):
        errors.append("aucune ressource n'a de shift — rien ne pourra être planifié")
    return errors, warnings


def main():
    if len(sys.argv) == 2 and sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0)
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    try:
        src = sys.stdin.read() if sys.argv[1] == "-" else open(sys.argv[1], encoding="utf-8").read()
    except OSError as e:
        print(f"[ERROR] fichier illisible : {sys.argv[1]} ({e.strerror or e})")
        sys.exit(1)
    try:
        payload = json.loads(src)
    except json.JSONDecodeError as e:
        print(f"[ERROR] JSON invalide : {e}")
        sys.exit(1)

    errors, warnings = validate(payload)
    for w in warnings:
        print(f"[WARN] {w}")
    for e in errors:
        print(f"[ERROR] {e}")

    if errors:
        print(f"\n{len(errors)} erreur(s) bloquante(s), {len(warnings)} avertissement(s). Corrige avant d'appeler l'API.")
        sys.exit(1)
    if warnings:
        print(f"\n0 erreur bloquante, {len(warnings)} avertissement(s) à vérifier.")
    else:
        print("\nPayload valide — rien à signaler.")
    sys.exit(0)


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    main()
