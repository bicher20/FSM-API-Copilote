#!/usr/bin/env python3
"""
Génère les exemples à grande volumétrie (skill/examples/volumetrie/) : données fictives mais réalistes —
agences réelles, clients groupés autour des villes, mix de prestations, créneaux, compétences, pauses.
Déterministe (graine fixe) : relancer le script redonne exactement les mêmes fichiers.

    python3 build_volume_examples.py          # (ré)écrit les 4 fichiers et les valide

Coût d'un appel réel = 5 + ressources × jobs planifiés crédits (ex. 40 × 800 ≈ 32 000).
"""
import json
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import validate_payload as vp  # noqa: E402

OUT = os.path.join(os.path.dirname(HERE), "examples", "volumetrie")
D1, D2 = "2026-12-14", "2026-12-15"


def t(day, h, m=0):
    return f"{day}T{int(h):02d}:{int(m):02d}:00+01:00"


try:  # masque terre/mer au km près (outil de développement : pip install global-land-mask)
    from global_land_mask import globe as _GLOBE
except ImportError:
    _GLOBE = None


def land_ok(lat, lon):
    """Vrai si le point est à terre : côtes simplifiées ci-dessous, et masque mondial s'il est installé."""
    return on_land(lat, lon) and (_GLOBE is None or bool(_GLOBE.is_land(lat, lon)))


def around(rng, lat, lng, sigma_km):
    """Point tiré autour d'un centre (loi normale, rayon en km), jamais en mer."""
    for _ in range(500):
        p = _draw(rng, lat, lng, sigma_km)
        if land_ok(*p):
            return p
    return (lat, lng)


def _draw(rng, lat, lng, sigma_km):
    r = abs(rng.gauss(0, sigma_km))
    a = rng.uniform(0, 2 * math.pi)
    return (round(lat + r / 111 * math.cos(a), 5),
            round(lng + r / (111 * math.cos(math.radians(lat))) * math.sin(a), 5))


# Côtes simplifiées (longitude, latitude) : un client n'habite pas en mer. Suffisant pour les zones des exemples.
_MED = [(3.0, 42.9), (3.5, 43.27), (3.9, 43.52), (4.2, 43.45), (4.8, 43.38), (5.0, 43.33), (5.3, 43.21), (5.6, 43.16),
        (5.9, 43.10), (6.2, 43.11), (6.6, 43.17), (6.9, 43.42), (7.1, 43.55), (7.3, 43.68), (7.5, 43.76)]
_MANCHE = [(-1.2, 49.36), (-0.6, 49.34), (-0.25, 49.29), (0.0, 49.325), (0.07, 49.365), (0.23, 49.425), (0.4, 49.44)]
_BRETAGNE_SUD = [(-4.5, 47.8), (-4.1, 47.87), (-3.5, 47.76), (-3.0, 47.55), (-2.55, 47.48), (-2.45, 47.28)]


def _interp(line, x):
    for (x0, y0), (x1, y1) in zip(line, line[1:]):
        if x0 <= x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return None


def on_land(lat, lon):
    y = _interp(_MED, lon)
    if y is not None and lat < y and lat < 44:
        return False
    y = _interp(_MANCHE, lon)
    if y is not None and lat > y and (lat < 49.6 or lon < 0.05):  # baie de Seine ; au nord-est, le pays de Caux
        return False
    y = _interp(_BRETAGNE_SUD, lon)
    if y is not None and lat < y and lat < 48:
        return False
    if lon < -4.75 and 47.9 < lat < 48.7:  # pointe du Finistère
        return False
    if lon < -3.9 and lat > 48.62:  # côte nord du Finistère
        return False
    if (lat - 48.315) ** 2 + ((lon + 4.42) * 0.66) ** 2 < 0.06 ** 2:  # rade de Brest
        return False
    return True


def around_land(rng, lat, lng, sigma_km):
    return around(rng, lat, lng, sigma_km)  # garde-fou désormais intégré à around()


def iso(minutes):
    h, m = divmod(int(minutes), 60)
    return "PT" + (f"{h}H" if h else "") + (f"{m}M" if m else "")


def write(name, payload, out=OUT):
    errors, warnings = vp.validate(payload)
    if errors:
        raise SystemExit(f"{name} invalide : {errors[:3]}")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, name + ".json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    jobs, res = len(payload["jobs"]), len(payload["resources"])
    print(f"{name}: {res} ressources, {jobs} jobs, {len(payload['locations'])} lieux — coût max {5 + res * jobs} crédits"
          + (f" ({len(warnings)} avert.)" if warnings else ""))


def maintenance_grand_ouest():
    """Réseau de maintenance chauffage / clim / électricité, 4 agences, 2 jours."""
    rng = random.Random(11)
    agences = {"NANTES": (47.2184, -1.5536), "RENNES": (48.1173, -1.6778), "ANGERS": (47.4784, -0.5632),
               "LE-MANS": (48.0061, 0.1996)}
    locs = [{"id": f"AGENCE-{a}", "latitude": la, "longitude": lo} for a, (la, lo) in agences.items()]
    profils = [["Gaz"], ["Gaz", "Froid"], ["Electricite"], ["Electricite", "Froid"], ["Plomberie"], ["Gaz", "Plomberie"]]
    res, rtypes = [], []
    for a in agences:
        rtypes.append({"id": f"tech-{a.lower()}", "start_location_id": f"AGENCE-{a}", "end_location_id": f"AGENCE-{a}",
                       "max_jobs_per_shift": 9, "cost_per_hour": 42, "cost_per_kilometre": 0.38})
        for i in range(12):
            res.append({"id": f"{a[:3]}-T{i + 1:02d}", "cost_level": f"tech-{a.lower()}", "skills": profils[i % len(profils)],
                        "shifts": [{"start": t(d, 8), "end": t(d, 17, 30),
                                    "breaks": [{"earliest_start": t(d, 12), "latest_start": t(d, 13, 30), "duration": "PT45M"}]}
                                   for d in (D1, D2)]})
    prestations = [("Entretien chaudière", ["Gaz"], 60, "normal", 30), ("Dépannage chauffage", ["Gaz"], 90, "high", 18),
                   ("Maintenance clim", ["Froid"], 75, "normal", 12), ("Contrôle électrique", ["Electricite"], 50, "normal", 16),
                   ("Fuite d'eau", ["Plomberie"], 60, "high", 12), ("Suspicion fuite de gaz", ["Gaz"], 45, "critical", 4),
                   ("Pompe à chaleur", ["Froid", "Electricite"], 90, "normal", 8)]
    poids = [p[4] for p in prestations]
    jobs = []
    for k in range(420):
        a = rng.choice(list(agences))
        la, lo = around(rng, *agences[a], 22)
        lid = f"CLI-{k + 1:04d}"
        locs.append({"id": lid, "latitude": la, "longitude": lo})
        lib, sk, du, pr, _ = rng.choices(prestations, poids)[0]
        d = D1 if k % 2 == 0 else D2
        r = rng.random()
        if pr == "critical":
            tw = {"earliest_start": t(d, 8), "latest_start": t(d, 10, 30), "late_start": "forbidden", "start_preference": "earliest"}
        elif r < 0.4:
            h = rng.choice([8, 10, 13, 15])
            tw = {"earliest_start": t(d, h), "latest_start": t(d, h + 2)}
        elif r < 0.7:
            tw = {"earliest_start": t(d, 8), "latest_start": t(d, 12)} if rng.random() < 0.5 else \
                {"earliest_start": t(d, 13), "latest_start": t(d, 16, 30)}
        else:
            tw = {"earliest_start": t(D1, 8), "latest_start": t(D2, 16)}
        jobs.append({"id": f"INT-{k + 1:04d}", "location_id": lid, "duration": iso(du + rng.choice([0, 0, 15])),
                     "time_window": tw, "priority": pr, "required_skills": sk})
    return {"optimization_goal": "maximize_on_time_starts", "locations": locs, "resource_types": rtypes,
            "resources": res, "jobs": jobs}


def livraison_paris():
    """Livraison du dernier kilomètre : 2 hubs, 40 camionnettes, 800 colis sur créneaux de 2 h.
    Comme chez un vrai transporteur, les adresses sont groupées par arrondissement (40 colis chacun) : une
    camionnette peut tenir un secteur toute la journée au lieu de traverser Paris à chaque créneau.
    Dimensionnement mesuré sur l'API réelle : ~16 min entre deux adresses voisines (circulation +35 %) et ~1 h pour
    sortir du hub, soit ~22 colis par camionnette et par jour (40 camionnettes plaçaient 755 colis sur 1 200). Limites constatées :
    50 ressources au plus par requête, et 50 camionnettes × 1 000 colis dépassent le temps de calcul (504)."""
    rng = random.Random(22)
    hubs = {"GENNEVILLIERS": (48.9336, 2.3022), "RUNGIS": (48.7468, 2.3517)}
    locs = [{"id": f"HUB-{h}", "latitude": la, "longitude": lo} for h, (la, lo) in hubs.items()]
    arrondissements = [(48.8625, 2.3363), (48.8683, 2.3428), (48.8630, 2.3600), (48.8543, 2.3576), (48.8445, 2.3507),
                       (48.8491, 2.3328), (48.8562, 2.3121), (48.8727, 2.3125), (48.8770, 2.3375), (48.8761, 2.3607),
                       (48.8590, 2.3800), (48.8350, 2.4000), (48.8283, 2.3623), (48.8292, 2.3266), (48.8401, 2.2930),
                       (48.8604, 2.2700), (48.8873, 2.3067), (48.8925, 2.3484), (48.8871, 2.3848), (48.8634, 2.4012)]
    res, rtypes = [], []
    for h in hubs:
        rtypes.append({"id": f"van-{h.lower()}", "start_location_id": f"HUB-{h}", "end_location_id": f"HUB-{h}",
                       "max_jobs_per_shift": 42, "travel_time_multiplier": 1.35, "cost_per_kilometre": 0.45})
        for i in range(20):
            res.append({"id": f"{h[:3]}-V{i + 1:02d}", "cost_level": f"van-{h.lower()}",
                        "shifts": [{"start": t(D1, 7), "end": t(D1, 19),
                                    "breaks": [{"earliest_start": t(D1, 11, 30), "latest_start": t(D1, 14), "duration": "PT45M"}]}]})
    jobs = []
    for k in range(800):
        n = k % 20
        la, lo = around(rng, *arrondissements[n], 0.7 if n < 11 else 1.0)
        lid = f"ADR-{k + 1:05d}"
        locs.append({"id": lid, "latitude": la, "longitude": lo})
        h = rng.choice([8, 10, 12, 14, 16])
        jobs.append({"id": f"COLIS-{k + 1:05d}", "location_id": lid, "duration": rng.choice(["PT6M", "PT8M", "PT10M", "PT12M"]),
                     "time_window": {"earliest_start": t(D1, h), "latest_start": t(D1, h + 2)}})
    return {"optimization_goal": "minimize_travel", "locations": locs, "resource_types": rtypes, "resources": res, "jobs": jobs}


def soins_lyon():
    """Soins infirmiers à domicile, métropole de Lyon : 30 infirmières, tournées du matin et du soir."""
    rng = random.Random(33)
    centre = (45.7640, 4.8357)
    locs, res = [], []
    for i in range(30):
        la, lo = around(rng, *centre, 7)
        h = f"DOM-IDE-{i + 1:02d}"
        locs.append({"id": h, "latitude": la, "longitude": lo})
        r = {"id": f"IDE-{i + 1:02d}", "start_location_id": h, "end_location_id": h,
             "shifts": [{"start": t(D1, 6, 30), "end": t(D1, 12, 30)}, {"start": t(D1, 16, 30), "end": t(D1, 20, 30)}]}
        if i % 3 == 0:
            r["skills"] = ["Pansement complexe"]
        res.append(r)
    jobs = []
    for k in range(420):
        la, lo = around(rng, *centre, 8)
        lid = f"PAT-{k + 1:04d}"
        locs.append({"id": lid, "latitude": la, "longitude": lo})
        soir = k % 3 == 2
        r = rng.random()
        if r < 0.22:     # insuline : avant le repas, sans retard possible
            tw = ({"earliest_start": t(D1, 17), "latest_start": t(D1, 18, 30)} if soir else
                  {"earliest_start": t(D1, 7), "latest_start": t(D1, 8, 15)})
            tw["late_start"] = "forbidden"
            j = {"duration": "PT15M", "priority": "critical"}
        elif r < 0.35:
            tw = {"earliest_start": t(D1, 8), "latest_start": t(D1, 11, 30)}
            j = {"duration": "PT40M", "priority": "high", "required_skills": ["Pansement complexe"]}
        else:
            tw = ({"earliest_start": t(D1, 16, 45), "latest_start": t(D1, 19, 45)} if soir else
                  {"earliest_start": t(D1, 7), "latest_start": t(D1, 12)})
            j = {"duration": rng.choice(["PT10M", "PT15M", "PT20M", "PT30M"]), "priority": "normal"}
        jobs.append({"id": f"SOIN-{k + 1:04d}", "location_id": lid, "time_window": tw, **j})
    return {"optimization_goal": "maximize_on_time_starts", "locations": locs, "resources": res, "jobs": jobs}


def fibre_hauts_de_france():
    """Raccordements fibre sur deux jours, 3 dépôts, 36 techniciens, travail en hauteur pour une partie."""
    rng = random.Random(44)
    depots = {"LILLE": (50.6292, 3.0573), "ARRAS": (50.2910, 2.7775), "AMIENS": (49.8941, 2.2958)}
    locs = [{"id": f"DEPOT-{d}", "latitude": la, "longitude": lo} for d, (la, lo) in depots.items()]
    res = []
    for d in depots:
        for i in range(12):
            r = {"id": f"{d[:3]}-F{i + 1:02d}", "start_location_id": f"DEPOT-{d}", "end_location_id": f"DEPOT-{d}",
                 "skills": ["Fibre", "Nacelle"] if i % 2 == 0 else ["Fibre"],
                 "shifts": [{"start": t(x, 7, 30), "end": t(x, 16, 30)} for x in (D1, D2)]}
            if i == 5:
                r["unavailabilities"] = [{"start": t(D2, 7, 30), "end": t(D2, 12)}]
            res.append(r)
    jobs = []
    for k in range(230):
        d = rng.choice(list(depots))
        la, lo = around(rng, *depots[d], 25)
        lid = f"RACC-{k + 1:04d}"
        locs.append({"id": lid, "latitude": la, "longitude": lo})
        aerien = rng.random() < 0.35
        jobs.append({"id": f"FIB-{k + 1:04d}", "location_id": lid,
                     "duration": rng.choice(["PT1H30M", "PT2H", "PT2H30M", "PT3H"]),
                     "time_window": {"earliest_start": t(D1, 7, 30), "latest_start": t(D2, 14)},
                     "required_skills": ["Fibre", "Nacelle"] if aerien else ["Fibre"]})
    return {"optimization_goal": "balance_workload", "locations": locs, "resources": res, "jobs": jobs}


# ---------- autres métiers (examples/metiers/) : volumes moyens, une règle forte par métier ----------
OUT_METIERS = os.path.join(os.path.dirname(HERE), "examples", "metiers")
PAUSE = lambda d: [{"earliest_start": t(d, 12), "latest_start": t(d, 13, 30), "duration": "PT45M"}]  # noqa: E731


def sav_electromenager_toulouse():
    """SAV électroménager : 18 techniciens qui partent de chez eux, créneaux matin / après-midi promis au client."""
    rng = random.Random(55)
    centre = (43.6047, 1.4442)
    profils = [["Froid", "Lavage"], ["Lavage", "Cuisson"], ["Froid", "Cuisson"]]
    locs, res = [], []
    for i in range(18):
        la, lo = around(rng, *centre, 12)
        h = f"DOM-TECH-{i + 1:02d}"
        locs.append({"id": h, "latitude": la, "longitude": lo})
        res.append({"id": f"SAV-{i + 1:02d}", "start_location_id": h, "end_location_id": h, "skills": profils[i % 3],
                    "shifts": [{"start": t(D1, 8), "end": t(D1, 18), "breaks": PAUSE(D1)}]})
    pannes = [("Réfrigérateur", "Froid", 60, "high"), ("Congélateur", "Froid", 60, "high"), ("Lave-linge", "Lavage", 50, "normal"),
              ("Lave-vaisselle", "Lavage", 50, "normal"), ("Four", "Cuisson", 45, "normal"), ("Plaque induction", "Cuisson", 40, "normal")]
    jobs = []
    for k in range(120):
        la, lo = around(rng, *centre, 10)
        lid = f"CLI-{k + 1:04d}"
        locs.append({"id": lid, "latitude": la, "longitude": lo})
        lib, sk, du, pr = rng.choice(pannes)
        tw = ({"earliest_start": t(D1, 8), "latest_start": t(D1, 12)} if rng.random() < 0.5 else
              {"earliest_start": t(D1, 13, 30), "latest_start": t(D1, 17)})
        jobs.append({"id": f"SAV-{k + 1:04d}", "location_id": lid, "duration": iso(du), "time_window": tw,
                     "priority": pr, "required_skills": [sk]})
    return {"optimization_goal": "maximize_on_time_starts", "locations": locs, "resources": res, "jobs": jobs}


def ascenseurs_idf():
    """Maintenance d'ascenseurs : visites préventives sur 2 jours et pannes urgentes (personne bloquée)."""
    rng = random.Random(66)
    agences = {"SAINT-DENIS": (48.9362, 2.3574), "IVRY": (48.8156, 2.3849)}
    locs = [{"id": f"AGENCE-{a}", "latitude": la, "longitude": lo} for a, (la, lo) in agences.items()]
    rtypes, res = [], []
    for a in agences:
        rtypes.append({"id": f"asc-{a.lower()}", "start_location_id": f"AGENCE-{a}", "end_location_id": f"AGENCE-{a}",
                       "travel_time_multiplier": 1.3})
        for i in range(12):
            res.append({"id": f"{a[:3]}-A{i + 1:02d}", "cost_level": f"asc-{a.lower()}",
                        "skills": ["Ascenseur", "Hydraulique"] if i % 4 == 0 else ["Ascenseur"],
                        "shifts": [{"start": t(d, 7, 30), "end": t(d, 16, 30), "breaks": PAUSE(d)} for d in (D1, D2)]})
    jobs = []
    for k in range(200):
        a = rng.choice(list(agences))
        la, lo = around(rng, *agences[a], 6)
        lid = f"IMM-{k + 1:04d}"
        locs.append({"id": lid, "latitude": la, "longitude": lo})
        hyd = rng.random() < 0.2
        jobs.append({"id": f"VISITE-{k + 1:04d}", "location_id": lid, "duration": rng.choice(["PT45M", "PT1H", "PT1H15M"]),
                     "time_window": {"earliest_start": t(D1, 7, 30), "latest_start": t(D2, 15, 30)}, "priority": "normal",
                     "required_skills": ["Ascenseur", "Hydraulique"] if hyd else ["Ascenseur"]})
    for k in range(12):
        a = rng.choice(list(agences))
        la, lo = around(rng, *agences[a], 6)
        lid = f"PANNE-{k + 1:02d}"
        locs.append({"id": lid, "latitude": la, "longitude": lo})
        h = rng.choice([8, 9, 10, 13, 14])
        jobs.append({"id": f"BLOQUE-{k + 1:02d}", "location_id": lid, "duration": "PT45M", "priority": "critical",
                     "time_window": {"earliest_start": t(D1, h), "latest_start": t(D1, h, 45), "late_start": "forbidden",
                                     "start_preference": "earliest"}, "required_skills": ["Ascenseur"]})
    return {"optimization_goal": "minimize_travel", "locations": locs, "resource_types": rtypes, "resources": res, "jobs": jobs}


def merchandising_paca():
    """Merchandising en magasin : 15 merchandisers sur 3 secteurs, 170 magasins sur 2 jours, aux heures d'ouverture."""
    rng = random.Random(77)
    secteurs = {"MARSEILLE": (43.2965, 5.3698), "TOULON": (43.1242, 5.9280), "NICE": (43.7102, 7.2620)}
    locs = [{"id": f"SECTEUR-{s_}", "latitude": la, "longitude": lo} for s_, (la, lo) in secteurs.items()]
    res = []
    for s_ in secteurs:
        for i in range(5):
            res.append({"id": f"{s_[:3]}-M{i + 1:02d}", "start_location_id": f"SECTEUR-{s_}", "end_location_id": f"SECTEUR-{s_}",
                        "shifts": [{"start": t(d, 8), "end": t(d, 17, 30), "breaks": PAUSE(d)} for d in (D1, D2)]})
    formats = [("Hypermarché", 90, "high", 2), ("Supermarché", 45, "normal", 5), ("Proximité", 25, "low", 4)]
    jobs = []
    for k in range(170):
        s_ = rng.choice(list(secteurs))
        la, lo = around_land(rng, *secteurs[s_], 14)
        lid = f"MAG-{k + 1:04d}"
        locs.append({"id": lid, "latitude": la, "longitude": lo})
        lib, du, pr, _ = rng.choices(formats, [f[3] for f in formats])[0]
        jobs.append({"id": f"MAG-{k + 1:04d}", "location_id": lid, "duration": iso(du), "priority": pr,
                     "time_window": {"earliest_start": t(D1, 8, 30), "latest_start": t(D2, 16)}})
    return {"optimization_goal": "minimize_resources", "locations": locs, "resources": res, "jobs": jobs}


def solaire_occitanie():
    """Pose de panneaux solaires : 10 équipes, chantiers de 3 à 5 h et mises en service par un électricien habilité."""
    rng = random.Random(88)
    depots = {"MONTPELLIER": (43.6108, 3.8767), "NIMES": (43.8367, 4.3601)}
    locs = [{"id": f"DEPOT-{d}", "latitude": la, "longitude": lo} for d, (la, lo) in depots.items()]
    res = []
    for d in depots:
        for i in range(5):
            res.append({"id": f"{d[:3]}-E{i + 1:02d}", "start_location_id": f"DEPOT-{d}", "end_location_id": f"DEPOT-{d}",
                        "skills": ["Pose", "Habilitation électrique"] if i < 2 else ["Pose"],
                        "shifts": [{"start": t(x, 7, 30), "end": t(x, 17), "breaks": PAUSE(x)} for x in (D1, D2)]})
    jobs = []
    for k in range(30):
        d = rng.choice(list(depots))
        la, lo = around_land(rng, *depots[d], 22)
        lid = f"MAISON-{k + 1:03d}"
        locs.append({"id": lid, "latitude": la, "longitude": lo})
        jobs.append({"id": f"POSE-{k + 1:03d}", "location_id": lid, "duration": rng.choice(["PT3H", "PT4H", "PT5H"]),
                     "time_window": {"earliest_start": t(D1, 7, 30), "latest_start": t(D2, 12)}, "required_skills": ["Pose"]})
        if k % 4 == 0:
            jobs.append({"id": f"MES-{k + 1:03d}", "location_id": lid, "duration": "PT1H30M",
                         "time_window": {"earliest_start": t(D1, 13), "latest_start": t(D2, 15)},
                         "required_skills": ["Habilitation électrique"]})
    return {"optimization_goal": "balance_workload", "locations": locs, "resources": res, "jobs": jobs}


def proprete_bureaux_lille():
    """Propreté de bureaux en soirée : 28 agents, 110 sites à faire après le départ des salariés."""
    rng = random.Random(99)
    agence = (50.6365, 3.0635)
    locs = [{"id": "AGENCE-LILLE", "latitude": agence[0], "longitude": agence[1]}]
    res = [{"id": f"AGT-{i + 1:02d}", "start_location_id": "AGENCE-LILLE", "end_location_id": "AGENCE-LILLE",
            "skills": ["Vitrerie"] if i % 5 == 0 else [], "shifts": [{"start": t(D1, 17, 30), "end": t(D1, 23)}]}
           for i in range(28)]
    for r in res:
        if not r["skills"]:
            del r["skills"]
    jobs = []
    for k in range(110):
        la, lo = around(rng, *agence, 7)
        lid = f"BUREAU-{k + 1:04d}"
        locs.append({"id": lid, "latitude": la, "longitude": lo})
        vitre = rng.random() < 0.15
        j = {"id": f"NET-{k + 1:04d}", "location_id": lid, "duration": rng.choice(["PT30M", "PT45M", "PT1H", "PT1H30M"]),
             "time_window": {"earliest_start": t(D1, 18), "latest_start": t(D1, 21, 30)}}
        if vitre:
            j["required_skills"] = ["Vitrerie"]
        jobs.append(j)
    return {"optimization_goal": "minimize_travel", "locations": locs, "resources": res, "jobs": jobs}


METIERS = {"sav_electromenager_toulouse": sav_electromenager_toulouse, "ascenseurs_idf": ascenseurs_idf,
           "merchandising_paca": merchandising_paca, "solaire_occitanie": solaire_occitanie,
           "proprete_bureaux_lille": proprete_bureaux_lille}


def _team(rng, sites, per_site, prefix, shifts, skills=lambda i: None, home=False, locs=None):
    """Ressources rattachées à des sites (agences, dépôts) ; home=True : chacune part de chez elle, autour du site."""
    res = []
    for s_, (la, lo) in sites.items():
        for i in range(per_site):
            sid = f"SITE-{s_}"
            if home:
                hla, hlo = around_land(rng, la, lo, 8)
                sid = f"DOM-{prefix}-{s_[:3]}{i + 1:02d}"
                locs.append({"id": sid, "latitude": hla, "longitude": hlo})
            r = {"id": f"{s_[:3]}-{prefix}{i + 1:02d}", "start_location_id": sid, "end_location_id": sid, "shifts": shifts}
            sk = skills(i)
            if sk:
                r["skills"] = sk
            res.append(r)
    return res


def _sites(sites):
    return [{"id": f"SITE-{s_}", "latitude": la, "longitude": lo} for s_, (la, lo) in sites.items()]


def _job(rng, jobs, locs, sites, sigma, jid, **fields):
    s_ = rng.choice(list(sites))
    la, lo = around_land(rng, *sites[s_], sigma)
    lid = f"L-{jid}"
    locs.append({"id": lid, "latitude": la, "longitude": lo})
    jobs.append({"id": jid, "location_id": lid, **fields})


def _day(d, a, b, pause=True):
    sh = {"start": t(d, *a), "end": t(d, *b)}
    if pause:
        sh["breaks"] = PAUSE(d)
    return sh


DAYS5 = ["2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18"]


def deratisation_bordeaux():
    """Dératisation et désinsectisation : restaurants avant le service, particuliers sur créneau, pigeons par des spécialistes."""
    rng = random.Random(101)
    sites = {"MERIGNAC": (44.8378, -0.6304)}
    locs = _sites(sites)
    res = _team(rng, sites, 12, "D", [_day(D1, (6, 30), (16, 0))], lambda i: ["Certibiocide", "Pigeons"] if i % 4 == 0 else ["Certibiocide"])
    jobs = []
    for k in range(100):
        r = rng.random()
        if r < 0.35:
            f = {"duration": "PT30M", "priority": "high", "time_window": {"earliest_start": t(D1, 6, 30), "latest_start": t(D1, 10)}}
        elif r < 0.7:
            h = rng.choice([8, 10, 13])
            f = {"duration": "PT45M", "time_window": {"earliest_start": t(D1, h), "latest_start": t(D1, h + 2)}}
        elif r < 0.92:
            f = {"duration": "PT1H", "time_window": {"earliest_start": t(D1, 7), "latest_start": t(D1, 15)}}
        else:
            f = {"duration": "PT1H30M", "time_window": {"earliest_start": t(D1, 8), "latest_start": t(D1, 14)}, "required_skills": ["Pigeons"]}
        f.setdefault("required_skills", ["Certibiocide"])
        _job(rng, jobs, locs, sites, 11, f"TRAIT-{k + 1:04d}", **f)
    return {"optimization_goal": "maximize_on_time_starts", "locations": locs, "resources": res, "jobs": jobs}


def collecte_bennes_nantes():
    """Collecte de bennes de chantier : poser, échanger, enlever, avec quelques camions grue."""
    rng = random.Random(102)
    sites = {"CARQUEFOU": (47.2970, -1.4920), "SAINT-NAZAIRE": (47.2735, -2.2138)}
    locs = _sites(sites)
    res = _team(rng, sites, 5, "C", [_day(D1, (6, 0), (16, 0))], lambda i: ["Grue"] if i < 2 else None)
    ops = [("Échange de benne", "PT50M"), ("Pose de benne", "PT25M"), ("Enlèvement de benne", "PT40M")]
    jobs = []
    for k in range(70):
        lib, du = rng.choice(ops)
        f = {"duration": du, "time_window": {"earliest_start": t(D1, 7, 30), "latest_start": t(D1, 15)}}
        if rng.random() < 0.3:
            h = rng.choice([7, 9, 13])
            f["time_window"] = {"earliest_start": t(D1, h, 30), "latest_start": t(D1, h + 2, 30)}
        if rng.random() < 0.12:
            f["required_skills"] = ["Grue"]
        _job(rng, jobs, locs, sites, 13, f"BENNE-{k + 1:03d}", **f)
    return {"optimization_goal": "minimize_travel", "locations": locs, "resources": res, "jobs": jobs}


def distribution_boissons_lyon():
    """Distribution de boissons aux cafés, hôtels et restaurants : livrer avant le coup de feu de midi."""
    rng = random.Random(103)
    sites = {"CORBAS": (45.6680, 4.9020)}
    locs = _sites(sites)
    res = _team(rng, sites, 14, "L", [_day(D1, (6, 30), (17, 0))])
    jobs = []
    for k in range(150):
        matin = rng.random() < 0.6
        tw = ({"earliest_start": t(D1, 7), "latest_start": t(D1, 11, 30)} if matin else
              {"earliest_start": t(D1, 14, 30), "latest_start": t(D1, 16, 30)})
        _job(rng, jobs, locs, {"LYON": (45.7600, 4.8400)}, 4.5, f"CHR-{k + 1:04d}",
             duration=rng.choice(["PT15M", "PT20M", "PT25M"]), time_window=tw, priority="high" if matin and rng.random() < 0.3 else "normal")
    return {"optimization_goal": "minimize_travel", "locations": locs, "resources": res, "jobs": jobs}


def delegues_pharma_bretagne():
    """Visites médicales sur une semaine : 8 délégués, médecins, pharmacies et services hospitaliers."""
    rng = random.Random(104)
    sites = {"RENNES": (48.1173, -1.6778), "BREST": (48.3904, -4.4861), "QUIMPER": (47.9960, -4.1020), "VANNES": (47.6582, -2.7608)}
    locs = _sites(sites)
    res = _team(rng, sites, 2, "P", [_day(d, (8, 30), (18, 0)) for d in DAYS5], home=True, locs=locs)
    jobs = []
    for k in range(240):
        r = rng.random()
        if r < 0.15:
            d = rng.choice(DAYS5)
            h = rng.choice([9, 11, 14, 16])
            f = {"duration": "PT45M", "priority": "high", "time_window": {"earliest_start": t(d, h), "latest_start": t(d, h, 30)}}
        elif r < 0.7:
            d = rng.choice(DAYS5)
            f = {"duration": "PT20M", "time_window": ({"earliest_start": t(d, 9), "latest_start": t(d, 12)} if rng.random() < 0.5 else
                                                      {"earliest_start": t(DAYS5[0], 9), "latest_start": t(DAYS5[-1], 17)})}
        else:
            f = {"duration": "PT15M", "priority": "low", "time_window": {"earliest_start": t(DAYS5[0], 9), "latest_start": t(DAYS5[-1], 17, 30)}}
        _job(rng, jobs, locs, sites, 18, f"VIS-{k + 1:04d}", **f)
    return {"optimization_goal": "minimize_travel", "locations": locs, "resources": res, "jobs": jobs}


def portage_repas_rouen():
    """Portage de repas à domicile pour personnes âgées : tout livrer avant midi, certains à heure fixe."""
    rng = random.Random(105)
    sites = {"CUISINE-ROUEN": (49.4431, 1.0993)}
    locs = _sites(sites)
    res = _team(rng, sites, 18, "R", [_day(D1, (8, 30), (13, 0), pause=False)])
    jobs = []
    for k in range(150):
        fixe = rng.random() < 0.25
        tw = {"earliest_start": t(D1, 9), "latest_start": t(D1, 12)}
        if fixe:
            h, m = rng.choice([(10, 0), (10, 30), (11, 0)])
            tw = {"earliest_start": t(D1, h, m), "latest_start": t(D1, h, m + 20), "late_start": "forbidden"}
        _job(rng, jobs, locs, sites, 6, f"REPAS-{k + 1:04d}", duration=rng.choice(["PT5M", "PT6M", "PT8M"]), time_window=tw,
             priority="high" if fixe else "normal")
    return {"optimization_goal": "maximize_on_time_starts", "locations": locs, "resources": res, "jobs": jobs}


def bornes_irve_grand_est():
    """Installation et dépannage de bornes de recharge : habilitation IRVE, bornes rapides réservées aux techniciens P2."""
    rng = random.Random(106)
    sites = {"STRASBOURG": (48.5734, 7.7521), "METZ": (49.1193, 6.1757), "NANCY": (48.6921, 6.1844)}
    locs = _sites(sites)
    res = _team(rng, sites, 4, "B", [_day(d, (8, 0), (17, 30)) for d in (D1, D2)],
                lambda i: ["IRVE", "IRVE P2"] if i % 2 == 0 else ["IRVE"])
    jobs = []
    for k in range(80):
        r = rng.random()
        if r < 0.3:
            f = {"duration": "PT3H", "required_skills": ["IRVE"]}
        elif r < 0.45:
            f = {"duration": "PT4H", "required_skills": ["IRVE P2"]}
        elif r < 0.85:
            f = {"duration": "PT1H", "required_skills": ["IRVE"]}
        else:
            f = {"duration": "PT1H30M", "required_skills": ["IRVE P2"], "priority": "critical",
                 "time_window": {"earliest_start": t(D1, 8), "latest_start": t(D1, 12)}}
        f.setdefault("time_window", {"earliest_start": t(D1, 8), "latest_start": t(D2, 15)})
        _job(rng, jobs, locs, sites, 20, f"IRVE-{k + 1:03d}", **f)
    return {"optimization_goal": "minimize_travel", "locations": locs, "resources": res, "jobs": jobs}


def ramonage_alpes():
    """Ramonage avant l'hiver en montagne : cheminées, poêles à granulés (formation dédiée), conduits gaz."""
    rng = random.Random(107)
    sites = {"GRENOBLE": (45.1885, 5.7245), "ANNECY": (45.8992, 6.1294), "CHAMBERY": (45.5646, 5.9178)}
    locs = _sites(sites)
    res = _team(rng, sites, 4, "R", [_day(d, (8, 0), (17, 30)) for d in (D1, D2)], lambda i: ["Granulés"] if i % 2 == 0 else None)
    jobs = []
    for k in range(120):
        r = rng.random()
        f = ({"duration": "PT45M"} if r < 0.5 else {"duration": "PT1H", "required_skills": ["Granulés"]} if r < 0.8 else {"duration": "PT30M"})
        if rng.random() < 0.4:
            d = rng.choice([D1, D2])
            f["time_window"] = ({"earliest_start": t(d, 8), "latest_start": t(d, 12)} if rng.random() < 0.5 else
                                {"earliest_start": t(d, 13, 30), "latest_start": t(d, 16, 30)})
        else:
            f["time_window"] = {"earliest_start": t(D1, 8), "latest_start": t(D2, 16, 30)}
        _job(rng, jobs, locs, sites, 14, f"RAMO-{k + 1:04d}", **f)
    return {"optimization_goal": "minimize_travel", "locations": locs, "resources": res, "jobs": jobs}


def pare_brise_val_de_loire():
    """Pare-brise à domicile ou au bureau : remplacement avec recalibrage des caméras, réparation d'impact en 30 min."""
    rng = random.Random(108)
    sites = {"TOURS": (47.3941, 0.6848), "BLOIS": (47.5861, 1.3359), "ORLEANS": (47.9030, 1.9093)}
    locs = _sites(sites)
    res = _team(rng, sites, 3, "V", [_day(D1, (8, 0), (18, 0))], lambda i: ["Calibrage ADAS"] if i < 2 else None)
    jobs = []
    for k in range(55):
        r = rng.random()
        f = ({"duration": "PT1H30M", "required_skills": ["Calibrage ADAS"]} if r < 0.35 else
             {"duration": "PT1H15M"} if r < 0.6 else {"duration": "PT30M"})
        h = rng.choice([8, 10, 13, 15])
        f["time_window"] = {"earliest_start": t(D1, h), "latest_start": t(D1, h + 2)}
        _job(rng, jobs, locs, sites, 15, f"VITRE-{k + 1:03d}", **f)
    return {"optimization_goal": "maximize_on_time_starts", "locations": locs, "resources": res, "jobs": jobs}


def toilettage_canin_cote_azur():
    """Toilettage canin en camion aménagé : rendez-vous de 1 h à 1 h 30, toiletteurs qui partent de chez eux."""
    rng = random.Random(109)
    sites = {"NICE": (43.7102, 7.2620), "ANTIBES": (43.5804, 7.1251), "CANNES": (43.5528, 7.0174)}
    locs = []
    res = _team(rng, {"NICE": sites["NICE"], "ANTIBES": sites["ANTIBES"]}, 4, "T", [_day(D1, (8, 30), (18, 30))], home=True, locs=locs)
    jobs = []
    for k in range(40):
        h = rng.choice([9, 11, 14, 16])
        _job(rng, jobs, locs, sites, 5, f"CHIEN-{k + 1:03d}", duration=rng.choice(["PT1H", "PT1H15M", "PT1H30M"]),
             time_window={"earliest_start": t(D1, h), "latest_start": t(D1, h + 2)})
    return {"optimization_goal": "maximize_on_time_starts", "locations": locs, "resources": res, "jobs": jobs}


def veterinaire_equin_normandie():
    """Vétérinaires équins : tournée des haras, échographies par les spécialistes, coliques à voir dans l'heure."""
    rng = random.Random(110)
    sites = {"CAEN": (49.1829, -0.3707), "DEAUVILLE": (49.3450, 0.0850)}
    locs = _sites(sites)
    res = _team(rng, sites, 3, "E", [_day(D1, (8, 0), (19, 0))], lambda i: ["Reproduction"] if i == 0 else None)
    jobs = []
    for k in range(40):
        r = rng.random()
        if r < 0.1:
            h = rng.choice([9, 11, 14])
            f = {"duration": "PT1H", "priority": "critical",
                 "time_window": {"earliest_start": t(D1, h), "latest_start": t(D1, h + 1), "late_start": "forbidden", "start_preference": "earliest"}}
        elif r < 0.35:
            f = {"duration": "PT45M", "required_skills": ["Reproduction"], "time_window": {"earliest_start": t(D1, 8, 30), "latest_start": t(D1, 16)}}
        else:
            f = {"duration": rng.choice(["PT30M", "PT45M"]), "time_window": {"earliest_start": t(D1, 8, 30), "latest_start": t(D1, 17, 30)}}
        _job(rng, jobs, locs, sites, 22, f"HARAS-{k + 1:03d}", **f)
    return {"optimization_goal": "minimize_travel", "locations": locs, "resources": res, "jobs": jobs}


METIERS.update({"deratisation_bordeaux": deratisation_bordeaux, "collecte_bennes_nantes": collecte_bennes_nantes,
                "distribution_boissons_lyon": distribution_boissons_lyon, "delegues_pharma_bretagne": delegues_pharma_bretagne,
                "portage_repas_rouen": portage_repas_rouen, "bornes_irve_grand_est": bornes_irve_grand_est,
                "ramonage_alpes": ramonage_alpes, "pare_brise_val_de_loire": pare_brise_val_de_loire,
                "toilettage_canin_cote_azur": toilettage_canin_cote_azur, "veterinaire_equin_normandie": veterinaire_equin_normandie})


SCENARIOS = {"maintenance_grand_ouest": maintenance_grand_ouest, "livraison_paris_800": livraison_paris,
             "soins_domicile_lyon": soins_lyon, "fibre_hauts_de_france": fibre_hauts_de_france}

if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    if _GLOBE is None:
        print("[ATTENTION] global-land-mask absent : côtes vérifiées grossièrement seulement "
              "(pip install global-land-mask avant de régénérer).")
    for name, fn in SCENARIOS.items():
        write(name, fn())
    for name, fn in METIERS.items():
        write(name, fn(), OUT_METIERS)
