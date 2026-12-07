#!/usr/bin/env python3
"""
Carte du plan : payload + réponse de l'API -> une page HTML autonome (Leaflet + OpenStreetMap).

Pour la démo au décideur : chaque tournée en couleur, visites numérotées dans l'ordre, horaires au survol,
retards signalés, jobs non planifiés en gris avec leur cause, et les indicateurs clés à côté.
Les tracés sont des lignes droites entre deux arrêts (pas l'itinéraire routier réel).

Usage :
    python3 plan_map.py payload.json payload.response.json -o plan.html
    python3 plan_map.py payload.json --demo -o plan.html     # calcule un plan avec la sandbox locale (simulateur)
Ouvrir plan.html dans un navigateur (connexion internet requise pour le fond de carte).
"""
import argparse
import html
import json
import os
import sys
import threading
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

COLORS = ["#2563eb", "#16a34a", "#ea580c", "#9333ea", "#0891b2", "#db2777", "#ca8a04", "#4f46e5", "#059669", "#dc2626"]
REASONS = {
    "NoPossibleResources": "aucune ressource n'a les compétences requises",
    "NoValidTimeWithinSchedulingWindow": "aucun créneau possible dans la fenêtre",
    "AllPossibleResourcesFull": "toutes les ressources possibles sont pleines",
    "PossibleResourcesNoShiftAtTime": "pas de shift au bon moment",
    "PossibleResourcesDistant": "ressources trop éloignées",
    "PossibleResourcesHaveMaxJobs": "nombre max de jobs atteint",
    "AvailableResourcesLittleTime": "pas assez de temps disponible",
}


def hm(iso):
    return iso[11:16] if isinstance(iso, str) and len(iso) >= 16 else "?"


def dur(value):
    """Durée de la réponse : ISO 8601 (« PT1H30M », format de l'API) ou secondes."""
    if isinstance(value, str):
        import validate_payload as vp
        value = vp.iso_duration_to_seconds(value) or 0
    s = int(value or 0)
    return f"{s // 3600} h {s % 3600 // 60:02d}" if s >= 3600 else f"{s // 60} min"


def build_data(payload, resp):
    loc = {l["id"]: [l["latitude"], l["longitude"]] for l in payload["locations"]}
    jobs = {j["id"]: j for j in payload["jobs"]}
    rtypes = {t["id"]: t for t in payload.get("resource_types", [])}
    routes = []
    for i, r in enumerate(resp.get("routes", [])):
        visits = [s for s in r.get("steps", []) if s.get("type") == "visit"]
        if not visits:
            continue
        res = next((x for x in payload["resources"] if x["id"] == r["resource_id"]), {})
        rt = rtypes.get(res.get("cost_level"), {})
        start = res.get("start_location_id") or rt.get("start_location_id")
        pts, stops = ([loc[start]] if start in loc else []), []
        for n, s in enumerate(visits, 1):
            j = jobs.get(s["job_id"], {})
            tw = j.get("time_window", {})
            late = bool(tw.get("latest_start")) and s["start"] > tw["latest_start"]
            p = loc.get(s.get("location_id") or j.get("location_id"))
            if not p:
                continue
            pts.append(p)
            stops.append({"n": n, "p": p, "job": s["job_id"], "t": f"{hm(s['start'])}–{hm(s['end'])}", "late": late,
                          "win": f"{hm(tw.get('earliest_start'))}–{hm(tw.get('latest_start'))}"})
        end = res.get("end_location_id") or rt.get("end_location_id")
        if end in loc:
            pts.append(loc[end])
        sm = r.get("summary", {})
        routes.append({"id": r["resource_id"], "color": COLORS[len(routes) % len(COLORS)], "pts": pts, "stops": stops,
                       "info": f"{sm.get('jobs', len(stops))} visites · trajet {dur(sm.get('travel_time'))} · "
                               f"{(sm.get('distance_in_metres') or 0) / 1000:.1f} km",
                       "depot": loc.get(start)})
    unalloc = []
    for u in resp.get("unallocated_job_reasons", []):
        j = jobs.get(u["job_id"], {})
        p = loc.get(j.get("location_id"))
        if p:
            unalloc.append({"p": p, "job": u["job_id"], "why": REASONS.get(u.get("unallocated_reason"), u.get("unallocated_reason"))})
    s = resp.get("summary", {})
    kpis = [("Jobs planifiés", f"{s.get('jobs_allocated', '?')} / {s.get('jobs_submitted', '?')}"),
            ("Ressources utilisées", s.get("resources_used", "?")),
            ("Temps de travail", dur(s.get("work_time"))), ("Temps de trajet", dur(s.get("travel_time"))),
            ("Distance", f"{(s.get('distance_in_metres') or 0) / 1000:.1f} km"),
            ("Démarrages en retard", s.get("late_starts", 0))]
    usage = resp.get("usage") or {}
    return {"routes": routes, "unalloc": unalloc, "kpis": kpis, "plan": usage.get("plan"),
            "credits": usage.get("credits_consumed")}


TEMPLATE = """<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.css">
<script src="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js"></script>
<style>
 *{box-sizing:border-box} body{margin:0;font-family:"Segoe UI",Helvetica,Arial,sans-serif;color:#0f172a;display:flex;height:100vh}
 aside{width:340px;overflow:auto;padding:20px;border-right:1px solid #e2e8f0;background:#f8fafc}
 #map{flex:1} h1{font-size:18px;margin:0 0 4px} .sub{color:#64748b;font-size:12px;margin-bottom:16px}
 .kpis{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:18px}
 .kpi{background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:10px}
 .kpi b{display:block;font-size:18px} .kpi span{font-size:11px;color:#64748b}
 h2{font-size:13px;text-transform:uppercase;letter-spacing:.04em;color:#475569;margin:16px 0 8px}
 .route{display:flex;gap:10px;align-items:flex-start;padding:8px;border-radius:8px;cursor:pointer}
 .route:hover{background:#eef2ff} .dot{width:12px;height:12px;border-radius:50%;margin-top:4px;flex:none}
 .route b{font-size:13px} .route div div{font-size:12px;color:#475569}
 .un{font-size:12px;color:#334155;padding:4px 0} .un b{color:#0f172a}
 .note{font-size:11px;color:#94a3b8;margin-top:18px;line-height:1.4}
 .num{background:#fff;border:2px solid;border-radius:50%;width:24px;height:24px;line-height:20px;text-align:center;font:700 11px/20px sans-serif}
 .late{background:#fee2e2}
 @media (max-width:760px){body{flex-direction:column}aside{width:auto;max-height:45vh;border-right:0;border-bottom:1px solid #e2e8f0}}
</style></head><body>
<aside><h1>__TITLE__</h1><div class="sub">__SUB__</div><div class="kpis" id="kpis"></div>
<h2>Tournées</h2><div id="routes"></div><div id="unwrap"></div>
<div class="note">Lignes droites entre les arrêts (pas l'itinéraire routier). Cercle rouge : démarrage après la fenêtre.
Fond de carte © contributeurs OpenStreetMap.</div></aside>
<div id="map"></div>
<script>
const D = __DATA__;
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
document.getElementById('kpis').innerHTML = D.kpis.map(([k,v]) => `<div class="kpi"><b>${esc(v)}</b><span>${esc(k)}</span></div>`).join('');
const map = L.map('map').setView([46.6, 2.4], 6); L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom: 19,
  attribution: '&copy; OpenStreetMap'}).addTo(map);
const all = [], layers = {};
D.routes.forEach(r => {
  const g = L.layerGroup().addTo(map); layers[r.id] = g;
  if (r.pts.length > 1) L.polyline(r.pts, {color: r.color, weight: 4, opacity: .8}).addTo(g);
  if (r.depot) L.circleMarker(r.depot, {radius: 7, color: '#0f172a', fillColor: r.color, fillOpacity: 1}).bindTooltip(`Dépôt ${esc(r.id)}`).addTo(g);
  r.stops.forEach(s => { all.push(s.p);
    L.marker(s.p, {icon: L.divIcon({className: '', html: `<div class="num ${s.late ? 'late' : ''}" style="border-color:${s.late ? '#dc2626' : r.color}">${s.n}</div>`, iconSize: [24, 24], iconAnchor: [12, 12]})})
     .bindPopup(`<b>${esc(s.job)}</b><br>${esc(r.id)} · visite ${s.n}<br>${esc(s.t)}<br>fenêtre ${esc(s.win)}${s.late ? '<br><b style="color:#dc2626">en retard</b>' : ''}`).addTo(g); });
});
D.unalloc.forEach(u => { all.push(u.p); L.circleMarker(u.p, {radius: 8, color: '#64748b', fillColor: '#cbd5e1', fillOpacity: .9, dashArray: '3'})
  .bindPopup(`<b>${esc(u.job)}</b><br>non planifié : ${esc(u.why)}`).addTo(map); });
D.routes.forEach(r => r.depot && all.push(r.depot));
if (all.length) map.fitBounds(all, {padding: [30, 30]});
document.getElementById('routes').innerHTML = D.routes.map(r => `<div class="route" data-id="${esc(r.id)}"><span class="dot" style="background:${r.color}"></span><div><b>${esc(r.id)}</b><div>${esc(r.info)}</div></div></div>`).join('') || '<div class="un">Aucune tournée.</div>';
document.querySelectorAll('.route').forEach(el => el.onclick = () => { const g = layers[el.dataset.id]; const pts = []; g.eachLayer(l => l.getLatLng ? pts.push(l.getLatLng()) : l.getLatLngs && pts.push(...l.getLatLngs())); if (pts.length) map.fitBounds(pts, {padding: [40, 40]}); });
if (D.unalloc.length) document.getElementById('unwrap').innerHTML = '<h2>Non planifiés</h2>' + D.unalloc.map(u => `<div class="un"><b>${esc(u.job)}</b> — ${esc(u.why)}</div>`).join('');
</script></body></html>
"""


def render(payload, resp, title="Plan de tournées Nomadia"):
    data = build_data(payload, resp)
    sub = "Calculé par l'API Scheduler de Nomadia"
    if data["plan"] == "sandbox":
        sub = "SIMULATEUR local (sandbox) — plan non représentatif du moteur Nomadia"
    elif data["credits"] is not None:
        sub += f" · {data['credits']} crédits"
    return (TEMPLATE.replace("__TITLE__", html.escape(title)).replace("__SUB__", html.escape(sub))
            .replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/")))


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
    ap = argparse.ArgumentParser(description="Carte HTML d'un plan Nomadia.")
    ap.add_argument("payload")
    ap.add_argument("response", nargs="?")
    ap.add_argument("--demo", action="store_true", help="plan calculé par la sandbox locale (simulateur)")
    ap.add_argument("-o", "--output", default="plan.html")
    ap.add_argument("--title", default="Plan de tournées Nomadia")
    a = ap.parse_args()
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
        f.write(render(payload, resp, a.title))
    print(f"Carte : {a.output}  (à ouvrir dans un navigateur)")


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    main()
