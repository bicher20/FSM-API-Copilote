#!/usr/bin/env python3
"""Matrices de temps de trajet et de distances AVEC TRAFIC (NextBillion Distance Matrix « flexible ») pour les
payloads de démo d'un dossier, à plusieurs heures d'un lundi type. Elles servent aux pages de comparaison
(Nomadia, Nomadia amélioré, VROOM) : tous les plans y sont évalués sur ces mêmes temps.

    NEXTBILLION_API_KEY=… python tools/matrices_nextbillion.py site-extra/scenarios-rdv site/scenarios-rdv URL_PUBLIEE

Seuls les payloads `*__base.json` sont traités (mêmes lieux pour toutes les variantes d'un exemple). Une matrice
déjà publiée pour les mêmes lieux et les mêmes heures est reprise telle quelle : aucun appel payant répété.
Sans clé : ne fait rien (code 0).
"""
import glob
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

KEY = os.environ.get("NEXTBILLION_API_KEY", "").strip()
URL = "https://api.nextbillion.io/distancematrix/json"
BLOCK = 50                         # limite par défaut de NextBillion : 50 origines × 50 destinations par appel
HOURS = ("08:00", "12:00", "16:00")  # heures du lundi type : pointe du matin, midi, fin d'après-midi
TZ = "Europe/Paris"


def next_monday(hhmm, now=None):
    """Prochain lundi à cette heure locale (au moins 2 jours devant : trafic prévu, pas « en direct »)."""
    tz = ZoneInfo(TZ) if ZoneInfo else None
    now = now or datetime.now(tz)
    d = (now + timedelta(days=2)).date()
    while d.weekday() != 0:
        d += timedelta(days=1)
    h, m = map(int, hhmm.split(":"))
    return int(datetime(d.year, d.month, d.day, h, m, tzinfo=tz).timestamp())


def fingerprint(coords):
    return hashlib.sha256(json.dumps([coords, HOURS]).encode()).hexdigest()[:16]


def call(origins, dests, departure, tries=4):
    q = {"option": "flexible", "mode": "car", "key": KEY, "departure_time": str(departure),
         "origins": "|".join(f"{a:.6f},{b:.6f}" for a, b in origins),
         "destinations": "|".join(f"{a:.6f},{b:.6f}" for a, b in dests)}
    body = urllib.parse.urlencode({k: v for k, v in q.items() if k not in ("key", "option")}).encode()
    url = f"{URL}?option=flexible&key={urllib.parse.quote(KEY)}"
    last = None
    for t in range(tries):
        try:
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/x-www-form-urlencoded",
                                                                  "User-Agent": "FSM-API-Copilote/matrices"})
            with urllib.request.urlopen(req, timeout=120) as r:
                data = json.loads(r.read())
            if str(data.get("status", "")).lower() == "ok":
                return data["rows"]
            last = f"{data.get('status')} {data.get('msg', '')}"
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}"          # jamais l'URL : elle contient la clé
            if e.code in (400, 401, 403, 422):
                break
        except Exception as e:  # noqa: BLE001
            last = type(e).__name__
        time.sleep(3 * (t + 1))
    raise RuntimeError(f"NextBillion : {last}")


def value(x):
    return int(round(x.get("value", 0) if isinstance(x, dict) else (x or 0)))


def matrix(coords, departure):
    n = len(coords)
    D = [[0] * n for _ in range(n)]
    M = [[0] * n for _ in range(n)]
    for a in range(0, n, BLOCK):
        for b in range(0, n, BLOCK):
            src, dst = list(range(a, min(n, a + BLOCK))), list(range(b, min(n, b + BLOCK)))
            rows = call([coords[i] for i in src], [coords[j] for j in dst], departure)
            for i, row in zip(src, rows):
                for j, el in zip(dst, row["elements"]):
                    D[i][j] = value(el.get("duration"))
                    M[i][j] = value(el.get("distance"))
            time.sleep(0.3)
    return D, M


def main(src, dst, live):
    if not KEY:
        print("NEXTBILLION_API_KEY absent : matrices avec trafic non calculées (rien à faire).")
        return 0
    os.makedirs(dst, exist_ok=True)
    for f in sorted(glob.glob(os.path.join(src, "*__base.json"))):
        name = os.path.basename(f).replace("__base.json", "")
        p = json.load(open(f, encoding="utf-8"))
        coords = [(l["latitude"], l["longitude"]) for l in p["locations"]]
        fp = fingerprint(coords)
        out = os.path.join(dst, f"{name}.nb-matrices.json")
        try:
            with urllib.request.urlopen(f"{live}{name}.nb-matrices.json", timeout=30) as r:
                old = json.loads(r.read())
            if old.get("fingerprint") == fp:
                json.dump(old, open(out, "w"), separators=(",", ":"))
                print(f"{name} : matrices avec trafic déjà publiées, reprises")
                continue
        except Exception:  # noqa: BLE001
            pass
        res = {"fingerprint": fp, "source": "NextBillion Distance Matrix flexible, voiture, trafic prévu",
               "weekday": "lundi", "tz": TZ, "hours": {}}
        for h in HOURS:
            dep = next_monday(h)
            D, M = matrix(coords, dep)
            res["hours"][h] = {"departure": dep, "durations": D, "distances": M}
            print(f"{name} : {h} ({len(coords)}×{len(coords)} = {len(coords) ** 2} éléments)")
        json.dump(res, open(out, "w"), separators=(",", ":"))
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
