#!/usr/bin/env python3
"""
Découpe un payload qui dépasse les limites de l'API v1 (50 ressources, 2 000 jobs par appel) en lots valides.

Méthode (simple et explicable) :
  1. ressources regroupées par zone géographique (tri le long de l'axe le plus étendu de leurs points de
     départ), en groupes de ≤ --max-resources ;
  2. chaque job est rattaché au groupe le plus proche dont une ressource possède TOUTES ses compétences
     (job épinglé à une ressource : le groupe de cette ressource) ;
  3. chaque lot ne garde que les locations, types et objectifs dont il a besoin, puis il est validé.

À DIRE AU CLIENT : découper DÉGRADE l'optimisation (un technicien d'un lot ne peut pas prendre un job d'un
autre lot). C'est un contournement de limite, pas une fonctionnalité. Si un groupe dépasse 2 000 jobs, le script
s'arrête : il faut découper la SOURCE (par jour ou par agence), jamais partager des techniciens entre lots
(double réservation).

Usage :
    python3 split_batches.py gros_payload.json -o lots/          # écrit lots/lot_01.json, lot_02.json...
    options : --max-resources 50  --max-jobs 2000
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import validate_payload as vp  # noqa: E402


class SplitError(Exception):
    pass


def _res_point(r, types, loc):
    lid = r.get("start_location_id") or types.get(r.get("cost_level"), {}).get("start_location_id")
    if not lid:
        for sh in r.get("shifts", []):
            lid = lid or sh.get("start_location_id")
    return loc.get(lid)


def split(payload, max_resources=50, max_jobs=2000):
    loc = {l["id"]: (l["latitude"], l["longitude"]) for l in payload["locations"]}
    types = {t["id"]: t for t in payload.get("resource_types", [])}
    jtypes = {t["id"]: t for t in payload.get("job_types", [])}
    res = payload["resources"]
    if len(res) <= max_resources and len(payload["jobs"]) <= max_jobs:
        return [payload], []
    pts = [_res_point(r, types, loc) for r in res]
    known = [p for p in pts if p]
    if known:
        lat_span = max(p[0] for p in known) - min(p[0] for p in known)
        lng_span = max(p[1] for p in known) - min(p[1] for p in known)
        axis = 0 if lat_span >= lng_span else 1
    else:
        axis = 0
    order = sorted(range(len(res)), key=lambda i: (pts[i] is None, pts[i][axis] if pts[i] else 0))
    n_groups = max(1, math.ceil(len(res) / max_resources))
    size = math.ceil(len(res) / n_groups)
    groups = [order[k:k + size] for k in range(0, len(order), size)]

    def skills(r):
        return set(r.get("skills", [])) | set(types.get(r.get("cost_level"), {}).get("skills", []))

    gskills = [[skills(res[i]) for i in g] for g in groups]
    gcent = []
    for g in groups:
        p = [pts[i] for i in g if pts[i]]
        gcent.append((sum(x[0] for x in p) / len(p), sum(x[1] for x in p) / len(p)) if p else None)
    res_group = {res[i]["id"]: gi for gi, g in enumerate(groups) for i in g}

    gjobs, notes = [[] for _ in groups], []
    for j in payload["jobs"]:
        if j.get("fixed_resource_id") in res_group:
            gjobs[res_group[j["fixed_resource_id"]]].append(j)
            continue
        need = set(j.get("required_skills", [])) | set(jtypes.get(j.get("priority"), {}).get("required_skills", []))
        cands = [gi for gi in range(len(groups)) if any(need <= s for s in gskills[gi])]
        if not cands:
            cands = list(range(len(groups)))
            notes.append(f"job {j['id']} : aucune ressource n'a ses compétences — laissé dans le lot le plus proche")
        p = loc.get(j["location_id"])
        best = min(cands, key=lambda gi: (math.dist(p, gcent[gi]) if p and gcent[gi] else 0, len(gjobs[gi])))
        gjobs[best].append(j)

    batches = []
    for gi, g in enumerate(groups):
        if len(gjobs[gi]) > max_jobs:
            raise SplitError(f"le lot {gi + 1} aurait {len(gjobs[gi])} jobs (> {max_jobs}) : découper la source par jour "
                             "ou par agence ; on ne partage jamais un technicien entre deux lots (double réservation)")
        rs = [res[i] for i in g]
        used_types = {r.get("cost_level") for r in rs} | {j.get("priority") for j in gjobs[gi]}
        b = {"jobs": gjobs[gi], "resources": rs}
        rts = [t for t in payload.get("resource_types", []) if t["id"] in used_types]
        jts = [t for t in payload.get("job_types", []) if t["id"] in used_types]
        if rts:
            b["resource_types"] = rts
        if jts:
            b["job_types"] = jts
        if "optimization_goal" in payload:
            b["optimization_goal"] = payload["optimization_goal"]
        needed = set()
        for j in b["jobs"]:
            needed.add(j["location_id"])
        for r in rs:
            needed |= {r.get("start_location_id"), r.get("end_location_id")}
            for sh in r.get("shifts", []):
                needed |= {sh.get("start_location_id"), sh.get("end_location_id")}
            needed |= {u.get("location_id") for u in r.get("unavailabilities", [])}
        for t in rts:
            needed |= {t.get("start_location_id"), t.get("end_location_id")}
        b["locations"] = [l for l in payload["locations"] if l["id"] in needed]
        batches.append(b)
    for k, b in enumerate(batches, 1):
        errs, _ = vp.validate(b)
        if errs:
            raise SplitError(f"lot {k} invalide après découpage : {errs[0]}")
    notes.insert(0, f"{len(batches)} lots : l'optimisation ne traverse pas les lots (un technicien ne prend que les jobs de son lot)")
    return batches, notes


def main():
    ap = argparse.ArgumentParser(description="Découpe un payload en lots ≤ 50 ressources / 2 000 jobs.")
    ap.add_argument("payload")
    ap.add_argument("-o", "--out", default="lots")
    ap.add_argument("--max-resources", type=int, default=50)
    ap.add_argument("--max-jobs", type=int, default=2000)
    a = ap.parse_args()
    with open(a.payload, encoding="utf-8") as f:
        payload = json.load(f)
    try:
        batches, notes = split(payload, a.max_resources, a.max_jobs)
    except SplitError as e:
        print(f"[ERROR] {e}")
        return 1
    if len(batches) == 1:
        print("Aucun découpage nécessaire : le payload respecte déjà les limites.")
        return 0
    os.makedirs(a.out, exist_ok=True)
    for k, b in enumerate(batches, 1):
        p = os.path.join(a.out, f"lot_{k:02d}.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(b, f, ensure_ascii=False, indent=2)
        print(f"  {p} : {len(b['resources'])} ressources, {len(b['jobs'])} jobs")
    for n in notes:
        print(f"  ⚠️  {n}")
    return 0


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    sys.exit(main())
