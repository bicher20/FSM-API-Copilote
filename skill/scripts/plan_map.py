#!/usr/bin/env python3
"""
Visualiseur de plan : payload + réponse de l'API -> une page HTML autonome et interactive.

  * carte (Leaflet, fond CARTO) : tournées, dépôts, visites, jobs non planifiés ;
  * relecture de la journée : une frise horaire qu'on lit ou fait glisser, les ressources se déplacent sur la carte ;
  * planning : un Gantt par ressource (visites, trajets, pauses, retards), synchronisé avec la frise ;
  * analyse : activité dans la journée, charge par ressource, ponctualité, causes des non planifiés.
Les tracés sont des lignes droites entre deux arrêts (pas l'itinéraire routier réel).

Usage :
    python3 plan_map.py payload.json payload.response.json -o plan.html
    python3 plan_map.py payload.json --demo -o plan.html     # plan du simulateur local (signalé comme tel)
    python3 plan_map.py payload.json --demo --lang en -o plan.html   # interface en anglais
Le même visualiseur sert au site de démo (build_demo_site.py). Fichiers : skill/viewer/.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import threading
import urllib.request
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
VIEWER = os.path.join(os.path.dirname(HERE), "viewer")
sys.path.insert(0, HERE)
import validate_payload as vp  # noqa: E402

# Palette catégorielle validée (dataviz : ordre fixe, jamais recyclée) — une couleur par agence/dépôt.
PALETTE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
NEUTRAL = "#3d5a80"
REASONS = {
    "NoPossibleResources": "aucune ressource n'a les compétences demandées",
    "NoValidTimeWithinSchedulingWindow": "aucun créneau possible dans la fenêtre",
    "AllPossibleResourcesFull": "toutes les ressources possibles sont complètes",
    "PossibleResourcesNoShiftAtTime": "aucune ressource ne travaille à ce moment",
    "PossibleResourcesDistant": "ressources trop éloignées",
    "PossibleResourcesHaveMaxJobs": "nombre maximal de jobs atteint",
    "AvailableResourcesLittleTime": "pas assez de temps disponible",
    "NoAvailableResourcesMaxTravel": "trop loin pour la distance de trajet maximale des ressources",
    "NoAvailableResourcesMaxTravelInShift": "le trajet maximal par journée serait dépassé",
    "CostsOutweighJobValue": "le coût du trajet dépasse la valeur de l'intervention",
    "LowValue": "valeur de l'intervention trop faible",
    "ZeroValue": "valeur de l'intervention nulle",
    "JobInvalid": "données de l'intervention invalides",
    "InvalidFixedJobsInPossibleRoute": "d'autres interventions imposées (heure ou ressource) bloquent la tournée",
    "ResourceNotPermitted": "ressource non autorisée pour cette intervention",
    "NotCalculated": "raison non calculée (faute de temps)",
    "UnallocatedForOtherReason": "autre raison",
    "Unknown": "raison non précisée par l'API",
}
GOALS = {"minimize_travel": "Réduire les trajets", "minimize_resources": "Utiliser le moins de ressources",
         "maximize_on_time_starts": "Arriver à l'heure", "balance_workload": "Équilibrer la charge"}
PREFIXES = re.compile(r"^(AGENCE|HUB|DEPOT|DÉPÔT|DOM|SITE|ENTREPOT|ENTREPÔT|CABINET)[-_ ]+", re.I)
DAYS = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."]


def _dt(s):
    return datetime.fromisoformat(str(s).replace("Z", "+00:00"))


def _secs(v):
    if isinstance(v, (int, float)):
        return float(v)
    return float(vp.iso_duration_to_seconds(v) or 0) if v else 0.0


def dur(value):
    """Durée lisible ; accepte l'ISO 8601 de l'API (« PT1H30M ») ou des secondes."""
    s = int(_secs(value))
    return f"{s // 3600} h {s % 3600 // 60:02d}" if s >= 3600 else f"{s // 60} min"


def _label(loc_id):
    base = PREFIXES.sub("", str(loc_id)).replace("_", " ").replace("-", " ").strip()
    return base.title() if base.isupper() or base.islower() else base


def payload_hash(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]


def viewmodel(payload, resp, meta=None):
    """Modèle compact consommé par skill/viewer/viewer.js (temps en minutes depuis minuit du premier jour)."""
    meta = dict(meta or {})
    loc = {l["id"]: (round(l["latitude"], 5), round(l["longitude"], 5)) for l in payload["locations"]}
    rtypes = {t["id"]: t for t in payload.get("resource_types", [])}
    jobs = {j["id"]: j for j in payload["jobs"]}
    starts = [_dt(s["start"]) for r in payload["resources"] for s in r.get("shifts", [])] or \
             [_dt(j["time_window"]["earliest_start"]) for j in payload["jobs"]]
    first = min(starts)
    t0 = first.replace(hour=0, minute=0, second=0, microsecond=0)

    def m(s):
        return round((_dt(s) - t0).total_seconds() / 60, 1)

    def depot(r):
        rt = rtypes.get(r.get("cost_level"), {})
        sh = (r.get("shifts") or [{}])[0]
        return r.get("start_location_id") or sh.get("start_location_id") or rt.get("start_location_id")

    depots = {}
    for r in payload["resources"]:
        depots.setdefault(depot(r), []).append(r["id"])
    # chaque ressource part de chez elle : ce ne sont pas des agences, on colore par ressource
    if 1 < len(depots) <= len(PALETTE) and len(depots) < len(payload["resources"]):
        groups = [{"id": d, "label": _label(d), "color": PALETTE[i]} for i, d in enumerate(depots)]
        gof = {rid: d for d, rids in depots.items() for rid in rids}
        color_by = "group"
    elif len(payload["resources"]) <= len(PALETTE):
        groups = [{"id": r["id"], "label": r["id"], "color": PALETTE[i]} for i, r in enumerate(payload["resources"])]
        gof = {r["id"]: r["id"] for r in payload["resources"]}
        color_by = "resource"
    else:
        groups = [{"id": "all", "label": "Toutes les ressources", "color": NEUTRAL}]
        gof = {r["id"]: "all" for r in payload["resources"]}
        color_by = "none"
    gcolor = {g["id"]: g["color"] for g in groups}

    routes = {r["resource_id"]: r for r in resp.get("routes", [])}
    resources = []
    for r in payload["resources"]:
        d = depot(r)
        rt = rtypes.get(r.get("cost_level"), {})
        end = r.get("end_location_id") or rt.get("end_location_id") or d
        route = routes.get(r["id"], {})
        steps, path, pos = [], [], loc.get(d)
        if pos:
            path.append(pos)
        work = trav = dist = 0.0
        late = n = 0
        for s in route.get("steps", []):
            a, b = m(s["start"]), m(s["end"])
            if s.get("type") == "travel":
                p1 = loc.get(s.get("start_location_id"), pos)
                p2 = loc.get(s.get("end_location_id"), p1)
                steps.append(["t", a, b, p1, p2])
                trav += b - a
                dist += float(s.get("distance_in_metres") or 0)
                if p2:
                    pos = p2
            elif s.get("type") == "visit":
                j = jobs.get(s.get("job_id"), {})
                tw = j.get("time_window", {})
                is_late = bool(tw.get("latest_start")) and _dt(s["start"]) > _dt(tw["latest_start"])
                p = loc.get(s.get("location_id") or j.get("location_id"), pos)
                steps.append(["v", a, b, p, s.get("job_id"), int(is_late), j.get("priority", "normal"),
                              m(tw["earliest_start"]) if tw.get("earliest_start") else None,
                              m(tw["latest_start"]) if tw.get("latest_start") else None])
                if p:
                    path.append(p)
                    pos = p
                work += b - a
                late += is_late
                n += 1
            elif s.get("type") == "break":
                steps.append(["b", a, b, pos])
        if n and loc.get(end):
            path.append(loc[end])
        resources.append({"id": r["id"], "group": gof[r["id"]], "color": gcolor[gof[r["id"]]], "depot": loc.get(d),
                          "shifts": [[m(s["start"]), m(s["end"])] for s in r.get("shifts", [])],
                          "steps": steps, "path": path if n else [], "jobs": n, "late": late,
                          "work": round(work), "travel": round(trav), "km": round(dist / 1000, 1),
                          "skills": r.get("skills", [])})

    unalloc = []
    for u in resp.get("unallocated_job_reasons", []):
        j = jobs.get(u["job_id"], {})
        unalloc.append({"job": u["job_id"], "p": loc.get(j.get("location_id")),
                        "reason": REASONS.get(u.get("unallocated_reason"), u.get("unallocated_reason") or "non précisée"),
                        "code": u.get("unallocated_reason")})

    shift_mins = [x for r in resources for s in r["shifts"] for x in s] or [m(first.isoformat()), m(first.isoformat()) + 600]
    horizon = [min(shift_mins), max(shift_mins)]
    ndays = int(horizon[1] // 1440) + 1
    days = [{"label": f"{DAYS[(t0 + timedelta(days=i)).weekday()]} {(t0 + timedelta(days=i)).strftime('%d/%m')}",
             "date": (t0 + timedelta(days=i)).strftime("%Y-%m-%d"),  # le visualiseur en tire le libellé anglais
             "start": i * 1440} for i in range(ndays)]
    s = resp.get("summary", {})
    usage = resp.get("usage") or {}
    kpis = {"allocated": s.get("jobs_allocated", sum(r["jobs"] for r in resources)),
            "submitted": s.get("jobs_submitted", len(payload["jobs"])),
            "used": s.get("resources_used", sum(1 for r in resources if r["jobs"])), "resources": len(resources),
            "work_h": round(_secs(s.get("work_time")) / 3600, 1), "travel_h": round(_secs(s.get("travel_time")) / 3600, 1),
            "km": round(float(s.get("distance_in_metres") or 0) / 1000, 1),
            "late": s.get("late_starts", sum(r["late"] for r in resources)),
            "credits": usage.get("credits_consumed"), "plan": usage.get("plan")}
    meta.setdefault("title", "Plan de tournées")
    meta.setdefault("source", "sandbox" if usage.get("plan") == "sandbox" else "api")
    meta["goal_code"] = payload.get("optimization_goal", "minimize_travel")  # traduit côté navigateur
    meta["goal"] = GOALS.get(meta["goal_code"], meta["goal_code"])
    meta["volumetry"] = {"resources": len(payload["resources"]), "jobs": len(payload["jobs"]), "days": ndays}
    meta["payload_hash"] = payload_hash(payload)
    return {"v": 2, "meta": meta, "kpis": kpis, "groups": groups, "color_by": color_by, "days": days,
            "horizon": horizon, "resources": resources, "unallocated": unalloc}


def _read(name):
    with open(os.path.join(VIEWER, name), encoding="utf-8") as f:
        return f.read()


def _json_for_script(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


BACK = {"fr": "Tous les exemples", "en": "All examples"}
DEFAULT_TITLE = {"fr": "Plan de tournées Nomadia", "en": "Nomadia route plan"}


def page(title, data=None, data_url=None, assets_prefix=None, back_href=None, lang="fr", alt_href=None):
    """Page du visualiseur. Autonome (CSS, JS et données en ligne) si assets_prefix est None.

    lang : langue de l'interface ("fr" ou "en" ; ?lang= dans l'URL l'emporte). alt_href : la même page dans l'autre
    langue (site de démo) ; sans elle, le sélecteur FR | EN recharge la page avec ?lang=."""
    import html as _h
    lang = lang if lang in BACK else "fr"
    alt_lang = "en" if lang == "fr" else "fr"
    tpl = _read("viewer.html")
    if assets_prefix is None:
        css, js = f"<style>{_read('viewer.css')}</style>", f"<script>{_read('viewer.js')}</script>"
    else:
        import hashlib
        v = hashlib.sha256((_read("viewer.css") + _read("viewer.js")).encode()).hexdigest()[:10]  # cache navigateur
        css = f'<link rel="stylesheet" href="{assets_prefix}viewer.css?v={v}">'
        js = f'<script src="{assets_prefix}viewer.js?v={v}" defer></script>'
    boot = (f"<script>window.NOMADIA_PLAN={_json_for_script(data)};</script>" if data is not None else
            f"<script>window.NOMADIA_PLAN_URL={json.dumps(data_url)};</script>")
    back = f'<a class="back" href="{_h.escape(back_href)}" data-i18n="back">{BACK[lang]}</a>' if back_href else ""
    alternate = f'<link rel="alternate" hreflang="{alt_lang}" href="{_h.escape(alt_href)}">' if alt_href else ""
    return (tpl.replace("{{LANG}}", lang).replace("{{ALTERNATE}}", alternate)
            .replace("{{ALT_HREF}}", _h.escape(alt_href or "")).replace("{{ALT_LANG}}", alt_lang)
            .replace("{{TITLE}}", _h.escape(title)).replace("{{CSS}}", css).replace("{{JS}}", js)
            .replace("{{BOOT}}", boot).replace("{{BACK}}", back))


def render(payload, resp, title=None, meta=None, lang="fr"):
    meta = dict(meta or {})
    meta.setdefault("title", title or DEFAULT_TITLE.get(lang, DEFAULT_TITLE["fr"]))
    return page(meta["title"], data=viewmodel(payload, resp, meta), lang=lang)


def demo_response(payload):
    os.environ["SANDBOX_QUIET"] = "1"
    import sandbox_server
    srv = sandbox_server.make_server(0, credits=10 ** 9)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    req = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}/api/v1/schedule", method="POST",
                                 data=json.dumps(payload).encode(), headers={"x-api-key": "demo"})
    try:
        with urllib.request.urlopen(req) as r:
            return json.loads(r.read())
    finally:
        srv.shutdown()


def main():
    ap = argparse.ArgumentParser(description="Visualiseur HTML d'un plan Nomadia.")
    ap.add_argument("payload", nargs="?", help="payload JSON (facultatif avec --demo : exemple complet du skill)")
    ap.add_argument("response", nargs="?")
    ap.add_argument("--demo", action="store_true", help="plan calculé par la sandbox locale (simulateur)")
    ap.add_argument("-o", "--output", default="plan.html")
    ap.add_argument("--title", default=None, help="titre de la page (défaut : « Plan de tournées Nomadia »)")
    ap.add_argument("--lang", choices=("fr", "en"), default="fr", help="langue de l'interface (fr par défaut, en : anglais)")
    a = ap.parse_args()
    if not a.payload:
        if not a.demo:
            ap.error("donner le payload (et sa réponse), ou --demo pour l'exemple complet du skill")
        a.payload = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "11_scenario_complexe.json")
    with open(a.payload, encoding="utf-8") as f:
        payload = json.load(f)
    if a.response:
        with open(a.response, encoding="utf-8") as f:
            resp = json.load(f)
    elif a.demo:
        resp = demo_response(payload)
    else:
        ap.error("donner la réponse de l'API (payload.response.json), ou --demo")
    with open(a.output, "w", encoding="utf-8") as f:
        f.write(render(payload, resp, a.title, lang=a.lang))
    print(f"Plan : {a.output}  (à ouvrir dans un navigateur)")


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    main()
