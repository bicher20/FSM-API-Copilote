#!/usr/bin/env python3
"""
Indicateurs clés d'un plan de tournées, calculés de la même façon pour tous les plans, pour comparer sur une base
identique (deux scénarios Nomadia, ou Nomadia face à un autre moteur).
Signale aussi les interventions démarrées après la fin de leur créneau (late_start: allowed n'a pas de plafond).

Indicateurs : activités planifiées (sur demandées), durée des activités planifiées, temps de trajet total, distance
totale, shifts utilisés (sur disponibles) ; moyennes par shift (activités, durée, trajet, km) et par activité
(trajet, km) ; taux de remplissage des shifts utilisés (temps sur place + trajet, rapporté à leur durée).

Entrées acceptées pour chaque plan à comparer :
  * une réponse de l'API Nomadia (`*.response.json`), lue avec le payload envoyé ;
  * le plan d'un autre moteur en CSV, une ligne par intervention planifiée, séparateur « , » ou « ; » :
      ressource,intervention,debut,fin,trajet_s,distance_m
    (`trajet_s` et `distance_m` : trajet effectué pour arriver à cette intervention ; dates ISO 8601).

Usage :
    nomadia kpi payload.json reponse.json                         # un plan
    nomadia kpi payload.json nomadia.response.json autre.csv --noms Nomadia,Autre   # comparaison
    options : --json  --csv FICHIER
Rien n'est envoyé nulle part : tout est calculé en local.
"""
import argparse
import csv
import json
import os
import sys
from datetime import datetime

for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents)
    getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from validate_payload import iso_duration_to_seconds  # noqa: E402


def _t(s):
    return datetime.fromisoformat(str(s).replace("Z", "+00:00"))


def _shifts(payload):
    """Shifts disponibles : liste (ressource, début, fin)."""
    out = []
    for r in payload.get("resources", []):
        for sh in r.get("shifts") or []:
            try:
                out.append((r.get("id"), _t(sh["start"]), _t(sh["end"])))
            except (KeyError, ValueError):
                continue
    return out


def visits_from_response(resp):
    """Interventions planifiées d'une réponse Nomadia : (ressource, job, début, fin, trajet_s, distance_m)."""
    rows = []
    for route in resp.get("routes", []):
        travel = dist = 0.0
        for st in route.get("steps", []):
            kind = st.get("type")
            if kind == "travel":
                travel += (_t(st["end"]) - _t(st["start"])).total_seconds() if st.get("start") and st.get("end") else 0
                dist += float(st.get("distance_in_metres") or 0)
            elif kind == "visit":
                rows.append((route.get("resource_id"), st.get("job_id"), _t(st["start"]), _t(st["end"]), travel, dist))
                travel = dist = 0.0
        if rows and (travel or dist):  # retour au dépôt : compté dans la dernière intervention de la tournée
            rid, job, a, b, tr, di = rows[-1]
            if rid == route.get("resource_id"):
                rows[-1] = (rid, job, a, b, tr + travel, di + dist)
    return rows


def visits_from_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        sample = f.read(2048)
        f.seek(0)
        dialect = csv.Sniffer().sniff(sample, delimiters=",;")
        rows = []
        for i, r in enumerate(csv.DictReader(f, dialect=dialect), start=2):
            try:
                rows.append((r["ressource"], r["intervention"], _t(r["debut"]), _t(r["fin"]),
                             float((r.get("trajet_s") or "0").replace(",", ".")),
                             float((r.get("distance_m") or "0").replace(",", "."))))
            except (KeyError, ValueError) as e:
                raise SystemExit(f"{path}, ligne {i} : colonne manquante ou valeur illisible ({e}). Colonnes attendues : "
                                 "ressource,intervention,debut,fin,trajet_s,distance_m")
    return rows


def late_visits(payload, visits):
    """Interventions démarrées après la fin de leur créneau (latest_start) : [(job, ressource, retard_s)]."""
    tws = {j.get("id"): j.get("time_window") or {} for j in payload.get("jobs", [])}
    out = []
    for rid, job, a, _b, _tr, _di in visits:
        latest = tws.get(job, {}).get("latest_start")
        if latest:
            try:
                d = (a - _t(latest)).total_seconds()
            except (ValueError, TypeError):
                continue
            if d > 60:
                out.append((job, rid, d))
    return sorted(out, key=lambda x: -x[2])


def compute(payload, visits):
    shifts = _shifts(payload)
    submitted = len(payload.get("jobs", []))
    work = sum((b - a).total_seconds() for _r, _j, a, b, _t2, _d in visits)
    travel = sum(v[4] for v in visits)
    dist = sum(v[5] for v in visits)
    used = set()
    for rid, _j, a, _b, _tr, _di in visits:
        for k, (sr, s0, s1) in enumerate(shifts):
            if sr == rid and s0 <= a < s1:
                used.add(k)
                break
        else:
            used.add((rid, a.date()))  # pas de shift connu (autre moteur) : un shift par ressource et par jour
    used_time = sum((shifts[k][2] - shifts[k][1]).total_seconds() for k in used if isinstance(k, int))
    late = late_visits(payload, visits)
    n, ns = len(visits), len(used)
    per = lambda x, d: (x / d) if d else None  # noqa: E731
    return {
        "activites_planifiees": n, "activites_demandees": submitted,
        "taux_planification": per(n, submitted),
        "duree_planifiee_h": work / 3600, "trajet_h": travel / 3600, "distance_km": dist / 1000,
        "shifts_utilises": ns, "shifts_disponibles": len(shifts) or None,
        "par_shift": {"activites": per(n, ns), "duree_h": per(work / 3600, ns), "trajet_h": per(travel / 3600, ns),
                      "distance_km": per(dist / 1000, ns)},
        "par_activite": {"trajet_min": per(travel / 60, n), "distance_km": per(dist / 1000, n),
                         "duree_min": per(work / 60, n)},
        "remplissage_shifts": per(work + travel, used_time) if used_time else None,
        "demarrages_apres_creneau": len(late),
        "retard_max_h": (late[0][2] / 3600) if late else 0.0,
        "retards_plus_24h": sum(1 for x in late if x[2] >= 86400),
    }


def _fmt(v, kind=""):
    if v is None:
        return "–"
    if kind == "%":
        return f"{v * 100:.1f} %".replace(".", ",")
    if isinstance(v, int):
        return f"{v:,}".replace(",", " ")
    return f"{v:,.1f}".replace(",", " ").replace(".", ",")


ROWS = [("Activités planifiées", lambda k: f"{_fmt(k['activites_planifiees'])} / {_fmt(k['activites_demandees'])}"),
        ("Taux de planification", lambda k: _fmt(k["taux_planification"], "%")),
        ("Durée des activités planifiées (h)", lambda k: _fmt(k["duree_planifiee_h"])),
        ("Temps de trajet total (h)", lambda k: _fmt(k["trajet_h"])),
        ("Distance totale (km)", lambda k: _fmt(k["distance_km"])),
        ("Shifts utilisés", lambda k: _fmt(k["shifts_utilises"]) + (f" / {_fmt(k['shifts_disponibles'])}" if k["shifts_disponibles"] else "")),
        ("Remplissage des shifts utilisés", lambda k: _fmt(k["remplissage_shifts"], "%")),
        ("Par shift : activités", lambda k: _fmt(k["par_shift"]["activites"])),
        ("Par shift : durée planifiée (h)", lambda k: _fmt(k["par_shift"]["duree_h"])),
        ("Par shift : trajet (h)", lambda k: _fmt(k["par_shift"]["trajet_h"])),
        ("Par shift : distance (km)", lambda k: _fmt(k["par_shift"]["distance_km"])),
        ("Par activité : durée (min)", lambda k: _fmt(k["par_activite"]["duree_min"])),
        ("Par activité : trajet (min)", lambda k: _fmt(k["par_activite"]["trajet_min"])),
        ("Par activité : distance (km)", lambda k: _fmt(k["par_activite"]["distance_km"])),
        ("Démarrages après le créneau", lambda k: _fmt(k["demarrages_apres_creneau"])
         + (f" (dont {k['retards_plus_24h']} à plus de 24 h)" if k["retards_plus_24h"] else "")),
        ("Retard maximal (h)", lambda k: _fmt(k["retard_max_h"]))]


def table(names, results):
    w0 = max(len(r[0]) for r in ROWS)
    cols = [[f(k) for _l, f in ROWS] for k in results]
    ws = [max(len(n), *(len(c) for c in col)) for n, col in zip(names, cols)]
    lines = [" " * w0 + "  " + "  ".join(n.rjust(w) for n, w in zip(names, ws))]
    for i, (label, _f) in enumerate(ROWS):
        lines.append(label.ljust(w0) + "  " + "  ".join(col[i].rjust(w) for col, w in zip(cols, ws)))
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Indicateurs clés d'un ou plusieurs plans (comparaison à base identique).")
    ap.add_argument("payload", help="payload envoyé (jobs, ressources, shifts)")
    ap.add_argument("plans", nargs="+", help="réponse Nomadia (.json) ou plan d'un autre moteur (.csv)")
    ap.add_argument("--noms", help="noms des colonnes, séparés par des virgules")
    ap.add_argument("--json", action="store_true", help="sortie JSON")
    ap.add_argument("--csv", help="écrire aussi un CSV (indicateur ; plan 1 ; plan 2 …)")
    a = ap.parse_args(argv)
    with open(a.payload, encoding="utf-8") as f:
        payload = json.load(f)
    names = a.noms.split(",") if a.noms else [os.path.splitext(os.path.basename(p))[0].replace(".response", "") for p in a.plans]
    if len(names) != len(a.plans):
        ap.error("--noms : autant de noms que de plans")
    results = []
    for p in a.plans:
        if p.lower().endswith(".csv"):
            visits = visits_from_csv(p)
        else:
            with open(p, encoding="utf-8") as f:
                visits = visits_from_response(json.load(f))
        results.append(compute(payload, visits))
    if a.json:
        print(json.dumps(dict(zip(names, results)), ensure_ascii=False, indent=2))
    else:
        print(table(names, results))
    if a.csv:
        with open(a.csv, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["indicateur"] + names)
            for label, fn in ROWS:
                w.writerow([label] + [fn(k) for k in results])
        print(f"\nCSV écrit : {a.csv}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
