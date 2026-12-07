#!/usr/bin/env python3
"""
Sandbox LOCALE du Scheduler API Nomadia (v1) — simulateur, stdlib uniquement.

À QUOI ÇA SERT. Tester une intégration (adaptateur, mode ombre, repli, gestion d'erreurs) sans
clé, sans crédits et sans réseau. Le client pointe NOMADIA_BASE_URL vers ce serveur au lieu de
l'API réelle : le reste de son code ne change pas.

CE QUE C'EST — ET CE QUE CE N'EST PAS.
  * Ce N'EST PAS le moteur Nomadia. Le plan est produit par un algorithme glouton très simple
    (plus proche voisin, vitesse constante). Les tournées, les retards et les jobs non planifiés
    ne sont PAS représentatifs de ce que l'API réelle renverrait : ne JAMAIS s'en servir pour
    chiffrer un gain ou comparer deux plannings. Il valide la FORME des échanges, pas la qualité.
  * Le schéma est celui de la doc publique du 2026-12-03 (voir vendor-docs/). Comme le reste du
    skill, il n'est pas confirmé par un appel réel. Reproduit : auth x-api-key, validation
    stricte (même validateur que doctor.py), codes d'erreur, crédits (5 + ressources × jobs
    planifiés ; geocode 1 par lot de 10), format de réponse summary/routes/unallocated/usage.

Usage :
    python3 scripts/sandbox_server.py                    # écoute sur 127.0.0.1:8787
    python3 scripts/sandbox_server.py --port 9000 --credits 500 --latency 0.5
    export NOMADIA_BASE_URL=http://127.0.0.1:8787/api    # côté client
    export NOMADIA_TEST_API_KEY=sandbox                        # n'importe quelle clé non vide

Clé spéciale : `revoked` -> 401 invalid_api_key.

Injection de pannes (pour tester le repli) — header HTTP `x-sandbox-fail` :
    engine_error (502) · engine_timeout (504) · no_credits (402) · invalid_request (400)
    slow (réponse après 3 s)
Exemple : curl -H "x-sandbox-fail: engine_timeout" ...
Dans le code client on peut aussi définir NOMADIA_SANDBOX_FAIL côté adaptateur (voir
generate_adapter.py) pour envoyer ce header sans toucher au code métier.
"""
import argparse
import hashlib
import json
import math
import os
import sys
import threading
import time
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import validate_payload as vp  # noqa: E402

SPEED_KMH = 40.0
PRIORITY_RANK = {"critical": 3, "high": 2, "normal": 1, "low": 0}
FAILS = {
    "engine_error": (502, "engine_error", "Sandbox : panne moteur simulée."),
    "engine_timeout": (504, "engine_timeout", "Sandbox : délai moteur simulé."),
    "no_credits": (402, "no_credits", "Sandbox : plus de crédits (simulé)."),
    "invalid_request": (400, "invalid_request", "Sandbox : requête invalide simulée."),
}


def _haversine_m(a, b):
    r = 6371000.0
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp, dl = p2 - p1, math.radians(b[1] - a[1])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def _travel_s(dist_m):
    return dist_m * 1.3 / (SPEED_KMH * 1000 / 3600)  # facteur 1,3 : détour routier


def _iso(dt):
    return dt.isoformat()


def _dur(seconds):
    """Durées de la réponse au format de l'API réelle : ISO 8601 (« PT1H23M »), jamais un nombre de secondes."""
    s = int(round(seconds or 0))
    h, m, sec = s // 3600, (s % 3600) // 60, s % 60
    return "PT" + (f"{h}H" if h else "") + (f"{m}M" if m else "") + (f"{sec}S" if sec or not (h or m) else "")


def schedule(payload):
    """Planificateur glouton : rend un OutputDataset conforme à la doc v1 (hors usage)."""
    loc = {l["id"]: (l["latitude"], l["longitude"]) for l in payload["locations"]}
    types = {t["id"]: t for t in payload.get("resource_types", [])}
    jtypes = {t["id"]: t for t in payload.get("job_types", [])}

    def skills_of(r):
        return set(r.get("skills", [])) | set(types.get(r.get("cost_level"), {}).get("skills", []))

    routes = []
    for r in payload["resources"]:
        rt = types.get(r.get("cost_level"), {})
        shifts = []
        for s in r.get("shifts", []):
            st, en = vp.parse_dt(s["start"]), vp.parse_dt(s["end"])
            start_loc = s.get("start_location_id") or r.get("start_location_id") or rt.get("start_location_id")
            end_loc = s.get("end_location_id") or r.get("end_location_id") or rt.get("end_location_id")
            shifts.append({"start": st, "end": en, "cursor": st, "pos": start_loc, "end_loc": end_loc,
                           "steps": [], "breaks": list(s.get("breaks", []))})
        routes.append({"res": r, "skills": skills_of(r), "shifts": shifts, "max_jobs": rt.get("max_jobs_per_shift"),
                       "unavail": [(vp.parse_dt(u["start"]), vp.parse_dt(u["end"])) for u in r.get("unavailabilities", [])]})

    def jprio(j):
        return PRIORITY_RANK.get(j.get("priority", "normal"), 1)

    order = sorted(payload["jobs"], key=lambda j: (-jprio(j), j["time_window"]["latest_start"]))
    unallocated, on_time, late = [], 0, 0

    for job in order:
        need = set(job.get("required_skills", [])) | set(jtypes.get(job.get("priority"), {}).get("required_skills", []))
        dur = timedelta(seconds=vp.iso_duration_to_seconds(job["duration"]))
        tw = job["time_window"]
        e_start, l_start = vp.parse_dt(tw["earliest_start"]), vp.parse_dt(tw["latest_start"])
        late_ok = tw.get("late_start", "forbidden") == "allowed"
        best = None
        any_skill = False
        for ri, rt in enumerate(routes):
            if job.get("fixed_resource_id") not in (None, rt["res"]["id"]) or not need <= rt["skills"]:
                continue
            any_skill = True
            for si, sh in enumerate(rt["shifts"]):
                if rt["max_jobs"] and sum(1 for s in sh["steps"] if s["type"] == "visit") >= rt["max_jobs"]:
                    continue
                dist = _haversine_m(loc[sh["pos"]], loc[job["location_id"]]) if sh["pos"] in loc else 0.0
                arrive = sh["cursor"] + timedelta(seconds=_travel_s(dist))
                begin = max(arrive, e_start)
                if any(a < begin + dur and begin < b for a, b in rt["unavail"]):
                    continue
                if begin > l_start and not late_ok:
                    continue
                if begin + dur > sh["end"]:
                    continue
                cand = (begin + dur, dist, ri, si, begin, arrive)
                if best is None or cand[:2] < best[:2]:
                    best = cand
        if best is None:
            unallocated.append({"job_id": job["id"], "unallocated_reason":
                                "NoPossibleResources" if not any_skill else "NoValidTimeWithinSchedulingWindow"})
            continue
        _, dist, ri, si, begin, arrive = best
        sh = routes[ri]["shifts"][si]
        if dist > 0:
            sh["steps"].append({"type": "travel", "start": _iso(sh["cursor"]), "end": _iso(arrive),
                                "start_location_id": sh["pos"], "end_location_id": job["location_id"],
                                "distance_in_metres": round(dist)})
        sh["steps"].append({"type": "visit", "start": _iso(begin), "end": _iso(begin + dur), "job_id": job["id"],
                            "visit_id": 1, "location_id": job["location_id"]})
        sh["cursor"], sh["pos"] = begin + dur, job["location_id"]
        if begin <= l_start:
            on_time += 1
        else:
            late += 1
            routes[ri].setdefault("late", 0)
            routes[ri]["late"] += 1

    out_routes, tot_work, tot_travel, tot_dist, used = [], 0, 0, 0, 0
    for rt in routes:
        steps, work, trav, dist_m, jobs = [], 0, 0, 0, 0
        for sh in rt["shifts"]:
            steps.extend(sh["steps"])
        for s in steps:
            d = (vp.parse_dt(s["end"]) - vp.parse_dt(s["start"])).total_seconds()
            if s["type"] == "visit":
                work += d
                jobs += 1
            elif s["type"] == "travel":
                trav += d
                dist_m += s["distance_in_metres"]
        used += 1 if jobs else 0
        tot_work, tot_travel, tot_dist = tot_work + work, tot_travel + trav, tot_dist + dist_m
        out_routes.append({"resource_id": rt["res"]["id"], "summary": {
            "jobs": jobs, "start": steps[0]["start"] if steps else None, "end": steps[-1]["end"] if steps else None,
            "work_time": _dur(work), "travel_time": _dur(trav), "break_time": _dur(0),
            "distance_in_metres": dist_m, "late_starts": rt.get("late", 0)}, "steps": steps})
    allocated = len(payload["jobs"]) - len(unallocated)
    return {"summary": {"jobs_submitted": len(payload["jobs"]), "jobs_allocated": allocated,
                        "jobs_unallocated": len(unallocated), "resources_used": used, "work_time": _dur(tot_work),
                        "travel_time": _dur(tot_travel), "distance_in_metres": float(tot_dist),
                        "on_time_starts": on_time, "late_starts": late},
            "routes": out_routes, "unallocated_job_reasons": unallocated}, allocated


class State:
    def __init__(self, credits, latency):
        self.credits, self.latency, self.lock, self.calls = credits, latency, threading.Lock(), []


# Chef-lieu approximatif de chaque département (simulateur uniquement) : une adresse simulée tombe à
# quelques km du chef-lieu du département de son code postal, pour que les tournées simulées restent lisibles.
_DEPTS = {
    "01": (46.21, 5.23), "02": (49.56, 3.62), "03": (46.57, 3.33), "04": (44.09, 6.24), "05": (44.56, 6.08),
    "06": (43.70, 7.27), "07": (44.74, 4.60), "08": (49.77, 4.72), "09": (42.97, 1.61), "10": (48.30, 4.08),
    "11": (43.21, 2.35), "12": (44.35, 2.57), "13": (43.30, 5.37), "14": (49.18, -0.37), "15": (44.93, 2.44),
    "16": (45.65, 0.16), "17": (46.16, -1.15), "18": (47.08, 2.40), "19": (45.27, 1.77), "20": (41.93, 8.74),
    "21": (47.32, 5.04), "22": (48.51, -2.76), "23": (46.17, 1.87), "24": (45.18, 0.72), "25": (47.24, 6.02),
    "26": (44.93, 4.89), "27": (49.02, 1.15), "28": (48.44, 1.49), "29": (48.00, -4.10), "30": (43.84, 4.36),
    "31": (43.60, 1.44), "32": (43.65, 0.59), "33": (44.84, -0.58), "34": (43.61, 3.88), "35": (48.11, -1.68),
    "36": (46.81, 1.69), "37": (47.39, 0.69), "38": (45.19, 5.72), "39": (46.67, 5.55), "40": (43.89, -0.50),
    "41": (47.59, 1.33), "42": (45.44, 4.39), "43": (45.04, 3.88), "44": (47.22, -1.55), "45": (47.90, 1.91),
    "46": (44.45, 1.44), "47": (44.20, 0.62), "48": (44.52, 3.50), "49": (47.47, -0.55), "50": (49.12, -1.09),
    "51": (48.96, 4.36), "52": (48.11, 5.14), "53": (48.07, -0.77), "54": (48.69, 6.18), "55": (48.77, 5.16),
    "56": (47.66, -2.76), "57": (49.12, 6.18), "58": (46.99, 3.16), "59": (50.63, 3.06), "60": (49.43, 2.08),
    "61": (48.43, 0.09), "62": (50.29, 2.78), "63": (45.78, 3.08), "64": (43.30, -0.37), "65": (43.23, 0.08),
    "66": (42.70, 2.90), "67": (48.57, 7.75), "68": (48.08, 7.36), "69": (45.76, 4.84), "70": (47.62, 6.16),
    "71": (46.31, 4.83), "72": (48.00, 0.20), "73": (45.57, 5.92), "74": (45.90, 6.13), "75": (48.857, 2.352),
    "76": (49.44, 1.10), "77": (48.54, 2.66), "78": (48.80, 2.13), "79": (46.32, -0.46), "80": (49.89, 2.30),
    "81": (43.93, 2.15), "82": (44.02, 1.35), "83": (43.12, 5.93), "84": (43.95, 4.81), "85": (46.67, -1.43),
    "86": (46.58, 0.34), "87": (45.83, 1.26), "88": (48.17, 6.45), "89": (47.80, 3.57), "90": (47.64, 6.86),
    "91": (48.63, 2.44), "92": (48.89, 2.21), "93": (48.91, 2.44), "94": (48.79, 2.46), "95": (49.04, 2.08),
    "971": (16.00, -61.73), "972": (14.60, -61.07), "973": (4.94, -52.33), "974": (-20.88, 55.45),
    "976": (-12.78, 45.23),
}


def _fake_geocode(addr):
    """Position FICTIVE et déterministe (simulateur) : près du chef-lieu du département si le code postal
    est connu, sinon quelque part en France. Score 50, qualité SANDBOX : jamais à prendre pour un vrai géocodage."""
    key = json.dumps(addr, sort_keys=True).encode()
    h = hashlib.sha256(key).digest()
    cp = str(addr.get("post_code") or "").strip()
    base = _DEPTS.get(cp[:3]) or _DEPTS.get(cp[:2]) if len(cp) == 5 and cp.isdigit() else None
    if base:
        spread = 0.03 if cp[:2] == "75" else 0.06
        lat = base[0] + (h[0] / 255 - 0.5) * 2 * spread
        lng = base[1] + (h[1] / 255 - 0.5) * 3 * spread
    else:
        lat, lng = 44.0 + h[0] / 255 * 5, -1.0 + h[1] / 255 * 7
    return {"id": addr.get("id"), "found": True, "latitude": round(lat, 6), "longitude": round(lng, 6),
            "score": 50.0, "quality": "SANDBOX", "address_line": addr.get("address_line"),
            "post_code": addr.get("post_code"), "city": addr.get("city"), "region": addr.get("region"),
            "country_code": addr.get("country_code")}


def make_handler(state):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            if os.environ.get("SANDBOX_QUIET") != "1":
                sys.stderr.write("[sandbox] " + (a[0] % a[1:]) + "\n")

        def _send(self, status, body):
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _err(self, status, code, msg, **extra):
            self._send(status, {"code": code, "error": msg, **extra})

        def do_GET(self):
            if self.path.rstrip("/") in ("", "/api", "/health"):
                return self._send(200, {"status": "ok", "sandbox": True, "credits": state.credits})
            self._err(404, "invalid_request", "Sandbox : route inconnue.")

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(n)
            key = self.headers.get("x-api-key", "")
            if not key or key == "revoked":
                return self._err(401, "invalid_api_key", "Clé API manquante ou révoquée.")
            fail = self.headers.get("x-sandbox-fail")
            if fail == "slow":
                time.sleep(3)
            elif fail in FAILS:
                s, c, m = FAILS[fail]
                return self._err(s, c, m)
            if state.latency:
                time.sleep(state.latency)
            try:
                body = json.loads(raw or b"{}")
            except json.JSONDecodeError as e:
                return self._err(400, "invalid_request", f"JSON invalide : {e}")
            path = self.path.split("?")[0].rstrip("/")
            if path in ("/api/v1/schedule", "/api/schedule"):
                errors, _ = vp.validate(body)
                if errors:
                    return self._err(400, "invalid_request", "Requête invalide.", details=errors[:50])
                plan, allocated = schedule(body)
                cost = 5 + len(body["resources"]) * allocated
                with state.lock:
                    if state.credits < cost:
                        return self._err(402, "no_credits", "Sandbox : crédits insuffisants.")
                    state.credits -= cost
                    state.calls.append(("schedule", cost))
                    bal = state.credits
                plan["usage"] = {"credits_consumed": cost, "credits_out_of_plan": 0, "credit_balance": bal,
                                 "plan": "sandbox", "credits_expire_on": None}
                return self._send(200, plan)
            if path in ("/api/v1/geocode", "/api/geocode"):
                addrs = body.get("addresses")
                if not isinstance(addrs, list) or not 1 <= len(addrs) <= 100:
                    return self._err(400, "invalid_request", "addresses : 1 à 100 éléments.")
                cost = math.ceil(len(addrs) / 10)
                with state.lock:
                    if state.credits < cost:
                        return self._err(402, "no_credits", "Sandbox : crédits insuffisants.")
                    state.credits -= cost
                    state.calls.append(("geocode", cost))
                return self._send(200, {"results": [_fake_geocode(a) for a in addrs],
                                        "usage": {"credits_consumed": cost, "credits_out_of_plan": 0,
                                                  "credit_balance": state.credits, "plan": "sandbox",
                                                  "credits_expire_on": None}})
            self._err(404, "invalid_request", "Sandbox : route inconnue.")

    return H


def make_server(port=0, credits=1000, latency=0.0, host="127.0.0.1"):
    """Pour les tests : serveur prêt à `serve_forever()` dans un thread. port=0 -> port libre."""
    state = State(credits, latency)
    srv = ThreadingHTTPServer((host, port), make_handler(state))
    srv.state = state
    return srv


def main():
    ap = argparse.ArgumentParser(description="Sandbox locale du Scheduler API Nomadia (simulateur).")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--credits", type=int, default=1000, help="crédits simulés au départ (défaut 1000)")
    ap.add_argument("--latency", type=float, default=0.0, help="latence ajoutée à chaque appel, en secondes")
    a = ap.parse_args()
    srv = make_server(a.port, a.credits, a.latency, a.host)
    print(f"Sandbox Nomadia (SIMULATEUR — pas le moteur réel) sur http://{a.host}:{a.port}/api\n"
          f"  côté client : NOMADIA_BASE_URL=http://{a.host}:{a.port}/api  NOMADIA_TEST_API_KEY=sandbox\n"
          f"  crédits simulés : {a.credits} · Ctrl+C pour arrêter")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\narrêt.")


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    main()
