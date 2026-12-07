#!/usr/bin/env python3
"""
Génère les exemples à grande volumétrie (skill/examples/volumetrie/) : données fictives mais réalistes —
agences réelles, clients groupés autour des villes, mix de prestations, créneaux, compétences, pauses.
Déterministe (graine fixe) : relancer le script redonne exactement les mêmes fichiers.

    python3 build_volume_examples.py          # (ré)écrit les 4 fichiers et les valide

Coût d'un appel réel = 5 + ressources × jobs planifiés crédits (ex. 40 × 1 200 ≈ 48 000).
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


def around(rng, lat, lng, sigma_km):
    """Point tiré autour d'un centre (loi normale, rayon en km)."""
    r = abs(rng.gauss(0, sigma_km))
    a = rng.uniform(0, 2 * math.pi)
    return (round(lat + r / 111 * math.cos(a), 5),
            round(lng + r / (111 * math.cos(math.radians(lat))) * math.sin(a), 5))


def iso(minutes):
    h, m = divmod(int(minutes), 60)
    return "PT" + (f"{h}H" if h else "") + (f"{m}M" if m else "")


def write(name, payload):
    errors, warnings = vp.validate(payload)
    if errors:
        raise SystemExit(f"{name} invalide : {errors[:3]}")
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name + ".json"), "w", encoding="utf-8") as f:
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
    """Livraison du dernier kilomètre : 2 hubs, 40 camionnettes, 1 200 colis sur créneaux de 2 h."""
    rng = random.Random(22)
    hubs = {"GENNEVILLIERS": (48.9336, 2.3022), "RUNGIS": (48.7468, 2.3517)}
    locs = [{"id": f"HUB-{h}", "latitude": la, "longitude": lo} for h, (la, lo) in hubs.items()]
    quartiers = [(48.8667, 2.3333, 2.2), (48.8566, 2.3522, 2.5), (48.8829, 2.3622, 2.0), (48.8441, 2.3266, 2.4),
                 (48.8356, 2.3725, 2.2), (48.8606, 2.3977, 2.4), (48.8778, 2.3097, 2.3), (48.8917, 2.2381, 3.0),
                 (48.8155, 2.3633, 3.0), (48.8480, 2.4360, 3.0), (48.9000, 2.3800, 2.8), (48.8000, 2.2600, 3.2)]
    res, rtypes = [], []
    for h in hubs:
        rtypes.append({"id": f"van-{h.lower()}", "start_location_id": f"HUB-{h}", "end_location_id": f"HUB-{h}",
                       "max_jobs_per_shift": 42, "travel_time_multiplier": 1.35, "cost_per_kilometre": 0.45})
        for i in range(20):
            res.append({"id": f"{h[:3]}-V{i + 1:02d}", "cost_level": f"van-{h.lower()}",
                        "shifts": [{"start": t(D1, 7), "end": t(D1, 19),
                                    "breaks": [{"earliest_start": t(D1, 11, 30), "latest_start": t(D1, 14), "duration": "PT45M"}]}]})
    jobs = []
    for k in range(1200):
        la, lo, s = rng.choice(quartiers)
        la, lo = around(rng, la, lo, s)
        lid = f"ADR-{k + 1:05d}"
        locs.append({"id": lid, "latitude": la, "longitude": lo})
        h = rng.choice([8, 10, 12, 14, 16])
        jobs.append({"id": f"COLIS-{k + 1:05d}", "location_id": lid, "duration": rng.choice(["PT6M", "PT8M", "PT10M", "PT15M"]),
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


SCENARIOS = {"maintenance_grand_ouest": maintenance_grand_ouest, "livraison_paris_1200": livraison_paris,
             "soins_domicile_lyon": soins_lyon, "fibre_hauts_de_france": fibre_hauts_de_france}

if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    for name, fn in SCENARIOS.items():
        write(name, fn())
