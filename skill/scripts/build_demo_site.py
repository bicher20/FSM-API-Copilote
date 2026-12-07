#!/usr/bin/env python3
"""
Construit le site de démo (GitHub Pages) : les exemples par secteur planifiés par l'API RÉELLE (environnement de
test), une carte par secteur et une page d'accueil avec les indicateurs. Lancé chaque semaine par
.github/workflows/pages.yml : la démo montre toujours ce que l'API répond aujourd'hui.

Usage :
    NOMADIA_TEST_API_KEY=… python3 build_demo_site.py -o site/      # appels réels (~580 crédits)
    python3 build_demo_site.py -o site/ --sandbox                    # aperçu local, plans du SIMULATEUR (marqués)
"""
import argparse
import html
import json
import os
import sys
from datetime import datetime, timezone

for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
    getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import live_check  # noqa: E402
import plan_map  # noqa: E402

SECTORS = [
    ("maintenance_cvc_lyon", "Maintenance chauffage / clim", "Lyon · 6 techniciens · compétences gaz, froid, électricité · urgences"),
    ("soins_domicile_marseille", "Soins infirmiers à domicile", "Marseille · 5 infirmières · insuline avant 7 h 45, sans retard possible"),
    ("livraison_idf", "Livraison d'électroménager", "Île-de-France · 6 camions · créneaux de 2 h · le moins de camions possible"),
    ("btp_bordeaux_2jours", "Chantiers sur deux jours", "Bordeaux · 4 compagnons · chantiers découpables · charge équilibrée"),
]
EX = os.path.join(os.path.dirname(HERE), "examples", "secteurs")


def plan(payload, sandbox):
    if sandbox:
        return plan_map.demo_response(payload)
    key = os.environ.get("NOMADIA_TEST_API_KEY")
    base = os.environ.get("NOMADIA_BASE_URL") or live_check.DEFAULT_URL
    st, body = live_check.post(base, "/v1/schedule", key, payload, timeout=180)
    if st != 200:
        raise RuntimeError(f"HTTP {st} {body.get('code')} {str(body.get('details', ''))[:300]}")
    return body


INDEX = """<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Démo — Scheduler API de Nomadia</title>
<style>
 *{box-sizing:border-box} body{margin:0;font-family:"Segoe UI",Helvetica,Arial,sans-serif;color:#0f172a;background:#f8fafc}
 header{background:linear-gradient(135deg,#1e3a8a,#7c3aed);color:#fff;padding:40px 24px}
 header div,main{max-width:1000px;margin:0 auto} h1{margin:0 0 8px;font-size:28px} header p{margin:0;opacity:.9}
 main{padding:28px 24px} .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px}
 a.card{display:block;background:#fff;border:1px solid #e2e8f0;border-radius:14px;padding:18px;color:inherit;text-decoration:none}
 a.card:hover{border-color:#6366f1;box-shadow:0 4px 18px rgba(99,102,241,.15)}
 .card h2{font-size:17px;margin:0 0 4px} .card p{margin:0 0 12px;color:#475569;font-size:13px}
 .k{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;font-size:12px;color:#475569} .k b{display:block;font-size:18px;color:#1e3a8a;white-space:nowrap}
 .note{margin-top:26px;font-size:13px;color:#475569;line-height:1.5} code{background:#eef2ff;padding:1px 5px;border-radius:4px}
 .badge{display:inline-block;background:__BADGE_BG__;color:#fff;border-radius:6px;padding:2px 8px;font-size:12px;margin-top:10px}
</style></head><body>
<header><div><h1>Des tournées planifiées par l'API Scheduler de Nomadia</h1>
<p>Quatre métiers, des données réalistes, et les plans tels que l'API les renvoie. Cliquez pour voir la carte.</p>
<span class="badge">__BADGE__</span></div></header>
<main><div class="grid">__CARDS__</div>
<div class="note">Mis à jour le __DATE__ (UTC), automatiquement chaque semaine. Payloads : <code>skill/examples/secteurs/</code>.
Les tracés sont des lignes droites entre deux arrêts (pas l'itinéraire routier). Essayer avec vos données :
<a href="https://github.com/bicher20/FSM-API-Copilote">FSM-API-Copilote</a> · contact : Marouane Bicher —
marouane.bicher@nomadia.com — +33 7 80 90 16 25.</div></main></body></html>
"""


def build(out, sandbox=False):
    os.makedirs(out, exist_ok=True)
    cards = []
    for name, title, sub in SECTORS:
        with open(os.path.join(EX, name + ".json"), encoding="utf-8") as f:
            payload = json.load(f)
        resp = plan(payload, sandbox)
        with open(os.path.join(out, name + ".html"), "w", encoding="utf-8") as f:
            f.write(plan_map.render(payload, resp, f"{title} — plan Nomadia"))
        with open(os.path.join(out, name + ".response.json"), "w", encoding="utf-8") as f:
            json.dump(resp, f, ensure_ascii=False)
        s = resp["summary"]
        cards.append(f'<a class="card" href="{name}.html"><h2>{html.escape(title)}</h2><p>{html.escape(sub)}</p><div class="k">'
                     f'<span><b>{s["jobs_allocated"]}/{s["jobs_submitted"]}</b>planifiés</span>'
                     f'<span><b>{s["resources_used"]}</b>ressources</span>'
                     f'<span><b>{(s.get("distance_in_metres") or 0) / 1000:.0f} km</b>trajet</span>'
                     f'<span><b>{s.get("late_starts", 0)}</b>retards</span></div></a>')
        print(f"{name} : {s['jobs_allocated']}/{s['jobs_submitted']} planifiés")
    badge = ("SIMULATEUR local — aperçu non représentatif" if sandbox else "Plans calculés par l'API réelle (environnement de test)")
    page = (INDEX.replace("__CARDS__", "".join(cards)).replace("__BADGE__", badge)
            .replace("__BADGE_BG__", "#b45309" if sandbox else "rgba(255,255,255,.22)")
            .replace("__DATE__", datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M")))
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8") as f:
        f.write(page)
    print(f"Site : {os.path.join(out, 'index.html')}")


def main():
    ap = argparse.ArgumentParser(description="Site de démo (GitHub Pages).")
    ap.add_argument("-o", "--out", default="site")
    ap.add_argument("--sandbox", action="store_true", help="plans du simulateur local (aperçu, sans clé)")
    a = ap.parse_args()
    if not a.sandbox and not os.environ.get("NOMADIA_TEST_API_KEY"):
        print("NOMADIA_TEST_API_KEY absente : utiliser --sandbox pour un aperçu local.")
        return 2
    try:
        build(a.out, a.sandbox)
    except RuntimeError as e:
        print(f"[ERROR] {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
