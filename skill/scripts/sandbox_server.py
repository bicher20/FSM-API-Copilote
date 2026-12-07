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


def _fake_geocode(addr):
    key = json.dumps(addr, sort_keys=True).encode()
    h = hashlib.sha256(key).digest()
    return {"id": addr.get("id"), "found": True,
            "latitude": round(44.0 + h[0] / 255 * 5, 6), "longitude": round(-1.0 + h[1] / 255 * 7, 6),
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
