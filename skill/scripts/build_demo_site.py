#!/usr/bin/env python3
"""
Construit le site de démo (GitHub Pages) : des exemples planifiés par l'API RÉELLE (environnement de test),
une page d'accueil animée et, pour chaque exemple, le visualiseur (carte rejouable, planning, analyse).
Lancé par .github/workflows/pages.yml.

Coût : les 4 petits exemples par métier sont recalculés à chaque construction (~600 crédits). Les 9 exemples
à grand ou moyen volume (~110 000 crédits ensemble) ne sont recalculés que si leur fichier a changé ou si on le demande
(--refresh-volume) : sinon on reprend le plan déjà publié sur le site, s'il a été calculé pour le même fichier.

Usage :
    NOMADIA_TEST_API_KEY=… python3 build_demo_site.py -o site/              # appels réels
    NOMADIA_TEST_API_KEY=… python3 build_demo_site.py -o site/ --refresh-volume
    python3 build_demo_site.py -o site/ --sandbox                            # aperçu local, plans du SIMULATEUR (marqués)
"""
import argparse
import html
import json
import os
import shutil
import sys
import urllib.request
from datetime import datetime, timezone

for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents)
    getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import live_check  # noqa: E402
import plan_map  # noqa: E402

EXAMPLES = os.path.join(os.path.dirname(HERE), "examples")
VIEWER = os.path.join(os.path.dirname(HERE), "viewer")
SITE_URL = os.environ.get("NOMADIA_DEMO_URL", "https://bicher20.github.io/FSM-API-Copilote/")

# (fichier, titre, lieu, description, unités) — les unités nomment les ressources et les jobs dans le métier.
VOLUME = [
    ("livraison_paris_800", "Livraison urbaine : 800 colis en une journée", "Paris, 20 arrondissements",
     "40 camionnettes au départ de Gennevilliers et de Rungis, 40 colis par arrondissement, des créneaux de deux "
     "heures et une circulation dense (temps de trajet majorés de 35 %).",
     {"resources": "camionnettes", "jobs": "livraisons", "groups": "Hubs", "short": "800 livraisons à Paris"}),
    ("maintenance_grand_ouest", "Maintenance multi-agences sur deux jours", "Nantes, Rennes, Angers et Le Mans",
     "48 techniciens répartis dans 4 agences, 7 types de prestation qui demandent chacun leurs compétences, "
     "des urgences à traiter le matin et la pause déjeuner.",
     {"resources": "techniciens", "jobs": "interventions", "groups": "Agences"}),
    ("soins_domicile_lyon", "Soins infirmiers à domicile", "Lyon",
     "30 infirmières qui partent de chez elles, une tournée le matin et une le soir, et des injections d'insuline "
     "à heure fixe où aucun retard n'est permis.",
     {"resources": "infirmières", "jobs": "visites"}),
    ("fibre_hauts_de_france", "Raccordements fibre", "Lille, Arras et Amiens",
     "36 techniciens, dont certains équipés d'une nacelle, des interventions de 1 h 30 à 3 h sur deux jours et "
     "une charge répartie équitablement entre eux.",
     {"resources": "techniciens", "jobs": "raccordements", "groups": "Dépôts"}),
]
METIERS = [
    # Maintenance et installation
    ("sav_electromenager_toulouse", "Service après-vente électroménager", "Toulouse",
     "18 techniciens qui partent de chez eux, 120 pannes, un créneau matin ou après-midi promis au client, "
     "les frigos en priorité.", {"resources": "techniciens", "jobs": "dépannages"}),
    ("ascenseurs_idf", "Maintenance d'ascenseurs", "Saint-Denis et Ivry",
     "24 techniciens, 200 visites préventives sur deux jours et 12 personnes bloquées à secourir en moins de 45 min.",
     {"resources": "techniciens", "jobs": "visites", "groups": "Agences"}),
    ("solaire_occitanie", "Pose de panneaux solaires", "Montpellier et Nîmes",
     "10 équipes, chantiers de 3 à 5 h, mise en service par un électricien habilité, charge équilibrée.",
     {"resources": "équipes", "jobs": "chantiers", "groups": "Dépôts"}),
    ("bornes_irve_grand_est", "Bornes de recharge électrique", "Strasbourg, Metz et Nancy",
     "12 techniciens habilités IRVE sur deux jours : installations, entretiens, et pannes de bornes rapides à traiter "
     "le matin par les seuls techniciens P2.", {"resources": "techniciens", "jobs": "interventions", "groups": "Agences"}),
    ("pare_brise_val_de_loire", "Pare-brise à domicile", "Tours, Blois et Orléans",
     "9 techniciens, 55 rendez-vous sur créneau de deux heures ; les remplacements avec caméra à recalibrer vont aux "
     "techniciens équipés.", {"resources": "techniciens", "jobs": "rendez-vous", "groups": "Centres"}),
    ("ramonage_alpes", "Ramonage en montagne", "Grenoble, Annecy et Chambéry",
     "12 ramoneurs sur deux jours, 120 conduits : cheminées, poêles à granulés pour les ramoneurs formés, conduits gaz.",
     {"resources": "ramoneurs", "jobs": "ramonages", "groups": "Agences"}),
    # Hygiène et environnement
    ("proprete_bureaux_lille", "Propreté de bureaux en soirée", "Lille",
     "28 agents de 17 h 30 à 23 h, 110 bureaux à nettoyer après le départ des salariés, vitrerie par des agents formés.",
     {"resources": "agents", "jobs": "bureaux"}),
    ("deratisation_bordeaux", "Dératisation et désinsectisation", "Bordeaux",
     "12 techniciens certifiés, 100 traitements : restaurants avant le service de midi, particuliers sur créneau, "
     "pigeons confiés aux spécialistes.", {"resources": "techniciens", "jobs": "traitements"}),
    ("collecte_bennes_nantes", "Collecte de bennes de chantier", "Nantes et Saint-Nazaire",
     "10 camions dont 2 avec grue, 70 poses, échanges et enlèvements de bennes sur les chantiers.",
     {"resources": "camions", "jobs": "rotations", "groups": "Dépôts"}),
    # Livraison et distribution
    ("distribution_boissons_lyon", "Distribution de boissons aux restaurants", "Lyon",
     "14 chauffeurs, 150 cafés, hôtels et restaurants : la plupart à livrer avant le coup de feu de midi.",
     {"resources": "chauffeurs", "jobs": "livraisons"}),
    ("portage_repas_rouen", "Portage de repas à domicile", "Rouen",
     "18 livreurs, 150 repas pour des personnes âgées, tous avant midi et un quart à heure fixe, sans retard permis.",
     {"resources": "livreurs", "jobs": "repas"}),
    # Visites commerciales
    ("merchandising_paca", "Merchandising en magasin", "Marseille, Toulon et Nice",
     "15 merchandisers, 170 magasins sur deux jours, hypermarchés en priorité, le moins de personnes possible.",
     {"resources": "merchandisers", "jobs": "magasins", "groups": "Secteurs"}),
    ("delegues_pharma_bretagne", "Visites médicales sur une semaine", "Rennes, Brest, Quimper et Vannes",
     "8 délégués qui partent de chez eux, 240 visites du lundi au vendredi : médecins, pharmacies, et rendez-vous "
     "fixés à l'hôpital.", {"resources": "délégués", "jobs": "visites"}),
    # Soins aux animaux
    ("veterinaire_equin_normandie", "Vétérinaires équins", "Caen et Deauville",
     "6 vétérinaires, 40 visites de haras : échographies par la spécialiste, coliques à voir dans l'heure.",
     {"resources": "vétérinaires", "jobs": "visites", "groups": "Cliniques"}),
    ("toilettage_canin_cote_azur", "Toilettage canin à domicile", "Nice, Antibes et Cannes",
     "8 toiletteurs en camion aménagé qui partent de chez eux, 40 rendez-vous de 1 h à 1 h 30 sur créneau.",
     {"resources": "toiletteurs", "jobs": "rendez-vous"}),
]
FAMILIES = {
    "Maintenance et installation": ["sav_electromenager_toulouse", "ascenseurs_idf", "solaire_occitanie", "bornes_irve_grand_est",
                                    "pare_brise_val_de_loire", "ramonage_alpes"],
    "Hygiène et environnement": ["proprete_bureaux_lille", "deratisation_bordeaux", "collecte_bennes_nantes"],
    "Livraison et distribution": ["distribution_boissons_lyon", "portage_repas_rouen"],
    "Visites commerciales": ["merchandising_paca", "delegues_pharma_bretagne"],
    "Soins aux animaux": ["veterinaire_equin_normandie", "toilettage_canin_cote_azur"],
}
SECTORS = [
    ("maintenance_cvc_lyon", "Maintenance chauffage et climatisation", "Lyon",
     "6 techniciens, compétences gaz, froid et électricité, une urgence.", {"resources": "techniciens"}),
    ("soins_domicile_marseille", "Soins infirmiers à domicile", "Marseille",
     "5 infirmières, insuline avant 7 h 45 sans retard possible.", {"resources": "infirmières", "jobs": "visites"}),
    ("livraison_idf", "Livraison d'électroménager", "Île-de-France",
     "6 camions, créneaux de deux heures, le moins de camions possible.", {"resources": "camions", "jobs": "livraisons"}),
    ("btp_bordeaux_2jours", "Chantiers sur deux jours", "Bordeaux",
     "4 compagnons, chantiers découpables, charge équilibrée.", {"resources": "compagnons", "jobs": "chantiers"}),
]
NF = lambda n: f"{n:,.0f}".replace(",", " ")  # noqa: E731  (espace fine insécable, à la française)


def call_api(payload, timeout):
    key = os.environ.get("NOMADIA_TEST_API_KEY")
    base = os.environ.get("NOMADIA_BASE_URL") or live_check.DEFAULT_URL
    import time
    for wait in (20, 60, 120, None):  # 502 engine_error et 504 sont souvent passagers : on réessaie avant d'abandonner
        st, body = live_check.post(base, "/v1/schedule", key, payload, timeout=timeout)
        if st not in (502, 504) or wait is None:
            break
        print(f"  HTTP {st} {body.get('code', '')} : nouvel essai dans {wait} s")
        time.sleep(wait)
    if st != 200:
        raise RuntimeError(f"HTTP {st} {body.get('code')} {str(body.get('details', ''))[:300]}")
    return body


def previous(name):
    """Plan déjà publié sur le site (modèle du visualiseur), ou None."""
    try:
        req = urllib.request.Request(f"{SITE_URL}data/{name}.json", headers={"User-Agent": "FSM-API-Copilote/site"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())
    except Exception:
        return None


def warn(msg):
    print(("::warning::" if os.environ.get("GITHUB_ACTIONS") else "[ATTENTION] ") + msg)


def plan_for(name, folder, title, place, desc, units, kind, sandbox, refresh_volume):
    with open(os.path.join(EXAMPLES, folder, name + ".json"), encoding="utf-8") as f:
        payload = json.load(f)
    meta = {"title": title, "place": place, "desc": desc, "units": units, "kind": kind,
            "payload_url": f"https://github.com/bicher20/FSM-API-Copilote/blob/main/skill/examples/{folder}/{name}.json"}
    if sandbox:
        meta.update(source="sandbox", computed_at=datetime.now(timezone.utc).strftime("%d/%m/%Y"))
        return plan_map.viewmodel(payload, plan_map.demo_response(payload), meta), "simulateur"
    h = plan_map.payload_hash(payload)
    prev = previous(name)
    same = bool(prev and prev.get("meta", {}).get("source") == "api" and prev["meta"].get("payload_hash") == h)
    if kind == "volume" and same and not refresh_volume:
        prev["meta"].update({k: v for k, v in meta.items()})
        return prev, "repris du site (même fichier)"
    try:
        resp = call_api(payload, timeout=300 if kind == "volume" else 180)
    except RuntimeError as e:
        if same:
            warn(f"{name} : appel en échec ({e}), plan précédent conservé.")
            prev["meta"].update(meta)
            return prev, "précédent conservé"
        warn(f"{name} : appel en échec ({e}), exemple omis.")
        return None, str(e)
    meta.update(source="api", computed_at=datetime.now(timezone.utc).strftime("%d/%m/%Y"))
    return plan_map.viewmodel(payload, resp, meta), "calculé"


# ---------- dessins des tournées (SVG statique et données du canevas d'accueil) ----------

def _project(vm, w, h, pad):
    pts = [p for r in vm["resources"] for p in r["path"]] + [u["p"] for u in vm["unallocated"] if u["p"]]
    if not pts:
        return None
    import math
    lat0 = sum(p[0] for p in pts) / len(pts)
    k = math.cos(math.radians(lat0))
    xs, ys = [p[1] * k for p in pts], [-p[0] for p in pts]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    s = min((w - 2 * pad) / max(x1 - x0, 1e-6), (h - 2 * pad) / max(y1 - y0, 1e-6))
    ox, oy = (w - s * (x1 - x0)) / 2, (h - s * (y1 - y0)) / 2
    return lambda p: (round(ox + (p[1] * k - x0) * s, 1), round(oy + (-p[0] - y0) * s, 1))


def sketch(vm, w, h, pad=14, dots=True):
    pr = _project(vm, w, h, pad)
    out = [f'<svg class="sk" viewBox="0 0 {w} {h}" preserveAspectRatio="xMidYMid meet" aria-hidden="true">']
    if pr:
        for r in vm["resources"]:
            if len(r["path"]) > 1:
                d = " ".join(f"{x},{y}" for x, y in map(pr, r["path"]))
                out.append(f'<polyline points="{d}" fill="none" stroke="{r["color"]}" stroke-width="1.4" '
                           f'stroke-opacity=".8" stroke-linejoin="round"/>')
                if dots:
                    out.append("".join(f'<circle cx="{x}" cy="{y}" r="1.7" fill="{r["color"]}"/>'
                                       for x, y in map(pr, r["path"][1:-1])))
        for u in vm["unallocated"]:
            if u["p"]:
                x, y = pr(u["p"])
                out.append(f'<circle cx="{x}" cy="{y}" r="2" fill="#fff" stroke="#6b7787" stroke-width="1"/>')
        seen = set()
        for r in vm["resources"]:
            if r["depot"] and tuple(r["depot"]) not in seen and len({tuple(x["depot"] or ()) for x in vm["resources"]}) <= 12:
                seen.add(tuple(r["depot"]))
                x, y = pr(r["depot"])
                out.append(f'<rect x="{x - 4}" y="{y - 4}" width="8" height="8" fill="#14213d" stroke="{r["color"]}" stroke-width="2"/>')
    out.append("</svg>")
    return "".join(out)


def hero_data(vm):
    pr = _project(vm, 1400, 1000, 60)
    routes = []
    for r in vm["resources"]:
        if len(r["path"]) > 1:
            flat = []
            for x, y in map(pr, r["path"]):
                flat += [round(x / 1.4), round(y)]
            routes.append({"c": r["color"], "p": flat})
    depots, seen = [], set()
    for r in vm["resources"]:
        if r["depot"] and tuple(r["depot"]) not in seen and len(seen) < 12:
            seen.add(tuple(r["depot"]))
            x, y = pr(r["depot"])
            depots.append([round(x / 1.4), round(y), r["color"]])
    return {"routes": routes, "depots": depots}


def kpi_block(vm):
    k, u = vm["kpis"], vm["meta"].get("units", {})
    pct = round(100 * k["allocated"] / k["submitted"]) if k["submitted"] else 0
    items = [(f'{NF(k["allocated"])}<small> / {NF(k["submitted"])}</small>', f'{u.get("jobs", "interventions")} planifiées ({pct} %)'),
             (f'{NF(k["used"])}<small> / {NF(k["resources"])}</small>', u.get("resources", "ressources")),
             (f'{NF(k["km"])}<small> km</small>', "au total"),
             (NF(k["late"] or 0), "arrivées en retard" if (k["late"] or 0) > 1 else "arrivée en retard")]
    if k.get("credits") is not None:
        items.append((NF(k["credits"]), "crédits"))
    return "".join(f"<div><dt>{html.escape(b)}</dt><dd>{a}</dd></div>" for a, b in items)


def build(out, sandbox=False, refresh_volume=False):
    os.makedirs(os.path.join(out, "data"), exist_ok=True)
    os.makedirs(os.path.join(out, "assets"), exist_ok=True)
    for f in ("viewer.css", "viewer.js"):
        shutil.copy(os.path.join(VIEWER, f), os.path.join(out, "assets", f))
    done = {}
    for kind, folder, items in (("volume", "volumetrie", VOLUME), ("volume", "metiers", METIERS),
                                ("secteur", "secteurs", SECTORS)):
        for name, title, place, desc, units in items:
            vm, how = plan_for(name, folder, title, place, desc, units, kind, sandbox, refresh_volume)
            if vm is None:
                continue
            with open(os.path.join(out, "data", name + ".json"), "w", encoding="utf-8") as f:
                json.dump(vm, f, ensure_ascii=False, separators=(",", ":"))
            with open(os.path.join(out, name + ".html"), "w", encoding="utf-8") as f:
                f.write(plan_map.page(f"{title}, plan Nomadia", data_url=f"data/{name}.json",
                                      assets_prefix="assets/", back_href="./"))
            done[name] = vm
            k = vm["kpis"]
            print(f"{name} : {k['allocated']}/{k['submitted']} planifiés ({how})")
    if not done:
        raise RuntimeError("aucun exemple n'a pu être planifié")

    big = []
    for name, title, place, desc, units in VOLUME:
        vm = done.get(name)
        if not vm:
            big.append(f'<div class="miss"><b>{html.escape(title)}</b> : plan indisponible lors de cette mise à jour.</div>')
            continue
        big.append(f'<a class="row" href="{name}.html">{sketch(vm, 400, 260)}<div class="txt">'
                   f'<h3>{html.escape(title)}</h3><p class="place">{html.escape(place)}</p><p class="desc">{html.escape(desc)}</p>'
                   f'<dl class="kp">{kpi_block(vm)}</dl><span class="open">Rejouer la journée</span></div></a>')
    fam_of = {n: f for f, ns in FAMILIES.items() for n in ns}

    def card(name, title, place, desc):
        vm = done[name]
        k = vm["kpis"]
        u = vm["meta"].get("units", {})
        fam = html.escape(fam_of.get(name, ""))
        return (f'<a class="card" data-f="{fam}" href="{name}.html">{sketch(vm, 150, 110, pad=10)}<div><h3>{html.escape(title)}</h3>'
                f'<p>{html.escape(place)}. {html.escape(desc)}</p><span class="mini">{html.escape(u.get("jobs", "interventions")).capitalize()} '
                f'dans le plan : <b>{NF(k["allocated"])}/{NF(k["submitted"])}</b>, <b>{NF(k["km"])} km</b>, <b>{k["late"] or 0}</b> '
                f'retard{"s" if (k["late"] or 0) > 1 else ""}</span></div></a>')
    more = [card(n, t, p, d) for n, t, p, d, _u in METIERS if n in done]
    present = [f for f, ns in FAMILIES.items() if any(n in done for n in ns)]
    chips = ['<button type="button" aria-pressed="true" data-f="">Tous <span>' + str(len(more)) + '</span></button>'] + [
        f'<button type="button" aria-pressed="false" data-f="{html.escape(f)}">{html.escape(f)} '
        f'<span>{sum(1 for n in FAMILIES[f] if n in done)}</span></button>' for f in present]
    small = []
    for name, title, place, desc, units in SECTORS:
        vm = done.get(name)
        if not vm:
            continue
        k = vm["kpis"]
        small.append(f'<a class="card" href="{name}.html">{sketch(vm, 150, 110, pad=10)}<div><h3>{html.escape(title)}</h3>'
                     f'<p>{html.escape(place)}. {html.escape(desc)}</p><span class="mini"><b>{k["allocated"]}/{k["submitted"]}</b> planifiées, '
                     f'<b>{NF(k["km"])} km</b>, <b>{k["late"] or 0}</b> retard{"s" if (k["late"] or 0) > 1 else ""}</span></div></a>')

    hero_name = "livraison_paris_800" if "livraison_paris_800" in done else max(done, key=lambda n: done[n]["kpis"]["submitted"])
    hv = done[hero_name]
    hk = hv["kpis"]
    totals = [(NF(sum(v["kpis"]["allocated"] for v in done.values())), "interventions planifiées dans ces exemples"),
              (NF(sum(v["kpis"]["resources"] for v in done.values())), "ressources"),
              (NF(max(v["kpis"]["submitted"] for v in done.values())), "jobs dans le plus gros plan")]
    sim = sandbox or any(v["meta"].get("source") != "api" for v in done.values())
    hu = hv["meta"].get("units", {})
    caption = (f'Les {hk["used"]} tournées de {html.escape(hv["meta"]["title"].split(":")[0].strip().lower())}, '
               f'{html.escape(hv["meta"].get("place", ""))}, telles que l\'API les a calculées.')
    page = open(os.path.join(VIEWER, "gallery.html"), encoding="utf-8").read()
    repl = {
        "{{SRC_CLASS}}": " sim" if sim else "",
        "{{SRC_TEXT}}": ("SIMULATEUR local : aperçu de mise en page, pas un vrai calcul d'optimisation" if sim else
                         "Plans calculés par l'API Nomadia (environnement de test)"),
        "{{TOTALS}}": "".join(f"<div><dt>{b}</dt><dd>{a}</dd></div>" for a, b in totals),
        "{{HERO_HREF}}": f"{hero_name}.html",
        "{{HERO_SHORT}}": html.escape(hu.get("short") or hv["meta"]["title"].lower()),
        "{{HERO_ALT}}": html.escape(f'{hk["used"]} tournées tracées sur un fond clair, une couleur par dépôt'),
        "{{HERO_CAPTION}}": caption,
        "{{BIG}}": "".join(big), "{{SMALL}}": "".join(small), "{{MORE}}": "".join(more), "{{CHIPS}}": "".join(chips), "{{NMORE}}": str(len(more)),
        "{{DATE}}": datetime.now(timezone.utc).strftime("%d/%m/%Y à %H:%M"),
        "{{HERO_DATA}}": json.dumps(hero_data(hv), separators=(",", ":")),
    }
    for a, b in repl.items():
        page = page.replace(a, b)
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8") as f:
        f.write(page)
    print(f"Site : {os.path.join(out, 'index.html')}")
    return done


def main():
    ap = argparse.ArgumentParser(description="Site de démo (GitHub Pages).")
    ap.add_argument("-o", "--out", default="site")
    ap.add_argument("--sandbox", action="store_true", help="plans du simulateur local (aperçu, sans clé)")
    ap.add_argument("--refresh-volume", action="store_true",
                    help="recalcule aussi les grands exemples (~110 000 crédits) même si leur fichier n'a pas changé")
    a = ap.parse_args()
    if not a.sandbox and not os.environ.get("NOMADIA_TEST_API_KEY"):
        print("NOMADIA_TEST_API_KEY absente : utiliser --sandbox pour un aperçu local.")
        return 2
    try:
        build(a.out, a.sandbox, a.refresh_volume)
    except RuntimeError as e:
        print(f"[ERROR] {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
