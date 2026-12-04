"""Traduction données du client <-> API Nomadia v1. Piloté par mapping.json (aucune logique métier ici)."""
from datetime import datetime, timedelta, timezone


class MappingError(Exception):
    pass


def get(item, path):
    """Lit un champ sur un dict OU un objet ; chemin pointé accepté ('adresse.lat')."""
    cur = item
    for part in str(path).split("."):
        if cur is None:
            return None
        cur = cur.get(part) if isinstance(cur, dict) else getattr(cur, part, None)
    return cur


def to_iso(value, offset):
    """datetime / chaîne ISO -> ISO 8601 AVEC offset. Date naïve sans offset configuré -> erreur (jamais de supposition)."""
    if value in (None, ""):
        raise MappingError("date manquante")
    dt = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        if not offset or "CONFIRMER" in str(offset):
            raise MappingError("date sans fuseau et 'timezone_offset' non renseigné dans mapping.json")
        sign = -1 if offset.startswith("-") else 1
        hh, mm = offset.lstrip("+-").split(":")
        dt = dt.replace(tzinfo=timezone(sign * timedelta(hours=int(hh), minutes=int(mm))))
    return dt.isoformat()


def to_duration(value, unit):
    if value in (None, ""):
        raise MappingError("durée manquante")
    if unit == "iso":
        return str(value)
    n = float(value)
    secs = {"seconds": 1, "minutes": 60, "hours": 3600}.get(unit)
    if secs is None:
        raise MappingError(f"duration_unit invalide ou non confirmé : {unit!r}")
    s = int(round(n * secs))
    if s <= 0:
        raise MappingError("durée nulle ou négative")
    h, mi, sec = s // 3600, (s % 3600) // 60, s % 60
    return "PT" + (f"{h}H" if h else "") + (f"{mi}M" if mi else "") + (f"{sec}S" if sec else "")


def _coords(item, spec, what):
    lat, lng = get(item, spec["latitude"]), get(item, spec["longitude"])
    if lat in (None, "") or lng in (None, ""):
        raise MappingError(f"{what} sans coordonnées GPS (géocoder d'abord : POST /v1/geocode)")
    return float(lat), float(lng)


def build_payload(jobs, resources, m):
    """-> (payload, skipped, reverse_ids). Les éléments inexploitables sont écartés ET listés — jamais devinés.
    Si mapping["pseudonymize_ids"] est vrai, les ids envoyés à l'API sont opaques (J1, R1...) et `reverse_ids`
    permet de retrouver les vrais ids dans la réponse (parse_plan) : aucun identifiant métier ne sort."""
    off = m.get("timezone_offset")
    jm, rm = m["job"], m["resource"]
    locs, loc_ids, skipped = [], {}, []
    pseudo = bool(m.get("pseudonymize_ids"))
    rmap = {str(get(r, rm["id"])): f"R{i + 1}" for i, r in enumerate(resources)} if pseudo else {}
    jmap = {}

    def jid_out(real):
        if not pseudo:
            return real
        return jmap.setdefault(real, f"J{len(jmap) + 1}")

    def rid_out(real):
        return rmap.get(real, real) if pseudo else real

    def loc_id(lat, lng):
        key = (round(lat, 6), round(lng, 6))
        if key not in loc_ids:
            loc_ids[key] = f"L{len(loc_ids) + 1}"
            locs.append({"id": loc_ids[key], "latitude": lat, "longitude": lng})
        return loc_ids[key]

    out_jobs = []
    for j in jobs:
        jid = str(get(j, jm["id"]))
        try:
            lat, lng = _coords(j, jm, "job")
            job = {"id": jid_out(jid), "location_id": loc_id(lat, lng),
                   "duration": to_duration(get(j, jm["duration"]), jm.get("duration_unit")),
                   "time_window": {"earliest_start": to_iso(get(j, jm["earliest_start"]), off),
                                   "latest_start": to_iso(get(j, jm["latest_start"]), off)}}
            if jm.get("required_skills"):
                sk = get(j, jm["required_skills"])
                if sk:
                    job["required_skills"] = [str(s) for s in (sk if isinstance(sk, (list, tuple, set)) else [sk])]
            pr = jm.get("priority")
            if pr:
                v = get(j, pr["field"] if isinstance(pr, dict) else pr)
                vals = pr.get("values", {}) if isinstance(pr, dict) else {}
                p = vals.get(str(v), v if str(v) in ("low", "normal", "high", "critical") else None)
                if p:
                    job["priority"] = p
            if jm.get("fixed_resource_id"):
                fr = get(j, jm["fixed_resource_id"])
                if fr not in (None, ""):
                    job["fixed_resource_id"] = rid_out(str(fr))
            out_jobs.append(job)
        except (MappingError, ValueError, TypeError) as e:
            skipped.append({"kind": "job", "id": jid, "reason": str(e)})

    out_res = []
    for r in resources:
        rid = str(get(r, rm["id"]))
        try:
            res = {"id": rid_out(rid), "shifts": [{"start": to_iso(get(r, rm["shift_start"]), off),
                                          "end": to_iso(get(r, rm["shift_end"]), off)}]}
            if rm.get("latitude"):
                lat, lng = _coords(r, rm, "ressource")
                depot = loc_id(lat, lng)
                res["start_location_id"] = res["end_location_id"] = depot
            if rm.get("skills"):
                sk = get(r, rm["skills"])
                if sk:
                    res["skills"] = [str(s) for s in (sk if isinstance(sk, (list, tuple, set)) else [sk])]
            out_res.append(res)
        except (MappingError, ValueError, TypeError) as e:
            skipped.append({"kind": "resource", "id": rid, "reason": str(e)})

    payload = {"jobs": out_jobs, "resources": out_res, "locations": locs}
    if m.get("optimization_goal"):
        payload["optimization_goal"] = m["optimization_goal"]
    reverse = {v: k for k, v in {**jmap, **rmap}.items()}
    return payload, skipped, reverse


def parse_plan(resp, reverse=None):
    """Réponse v1 -> plan neutre {assignments, unassigned, kpis, usage}, avec les VRAIS ids du client."""
    real = (lambda x: reverse.get(x, x)) if reverse else (lambda x: x)
    assignments = [{"job_id": real(s["job_id"]), "resource_id": real(r["resource_id"]), "start": s["start"], "end": s["end"]}
                   for r in resp.get("routes", []) for s in r.get("steps", []) if s.get("type") == "visit"]
    return {"assignments": assignments,
            "unassigned": [{"job_id": real(u["job_id"]), "reason": u.get("unallocated_reason")}
                           for u in resp.get("unallocated_job_reasons", [])],
            "kpis": resp.get("summary", {}), "usage": resp.get("usage", {})}
