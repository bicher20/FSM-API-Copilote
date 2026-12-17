#!/usr/bin/env python3
"""
Tracés routiers des tournées, pour que la carte suive les routes au lieu de relier les arrêts en ligne droite
(une ligne droite entre Nice et Antibes passe au-dessus de la mer).

- `add_roads(vm)` complète le modèle du visualiseur (plan_map.viewmodel) : pour chaque ressource,
  `roads = {"lat,lon>lat,lon": [[lat, lon], …]}`, un tracé par trajet. Les trajets déjà tracés sont gardés.
  Source : OSRM (routage libre sur OpenStreetMap, profil voiture ; un passage en ferry serait signalé par sea_audit), un appel par tournée,
  une seconde d'écart entre deux appels. En cas d'échec, le trajet reste en ligne droite.
- `sea_audit(vm)` compte les morceaux de tracé franchement en mer (à plus d'environ 1 km de toute terre), avec le
  masque terre/mer `global-land-mask` s'il est installé. Utilisé par build_demo_site.py à chaque construction.

Fournisseur du tracé :
- **NextBillion** (si NEXTBILLION_API_KEY est défini) : API Directions « flexible », un appel par tournée et par jour,
  à l'heure de départ réelle de la tournée → itinéraire choisi avec le trafic habituel de ce jour et cette heure.
  Une date passée est reportée au même jour de semaine et à la même heure dans le futur (trafic typique).
- **OSRM** (sinon, et en secours) : routage libre sur OpenStreetMap, sans trafic.

Les temps et distances affichés restent ceux de l'API Nomadia (ses temps de trajet dépendent de l'heure) : le tracé
ne sert qu'au dessin.
"""
import json
import math
import os
import time
import urllib.error
import urllib.request

# Serveurs OSRM gratuits, essayés dans l'ordre : si le premier est en panne, le suivant prend le relais.
# OSRM_URL (facultatif) passe en tête, par exemple un serveur hébergé par Nomadia.
SERVERS = [u for u in (os.environ.get("OSRM_URL"), "https://router.project-osrm.org",
                       "https://routing.openstreetmap.de/routed-car") if u]
OSRM = SERVERS[0]
UA = "FSM-API-Copilote/demo (+https://github.com/bicher20/FSM-API-Copilote)"
MAX_WP = 90  # points de passage par appel
BUDGET_S = float(os.environ.get("ROADS_BUDGET_S", "1500"))  # temps total accordé au tracé des routes par construction
_STATE = {"fails": 0, "t0": None}  # coupe-circuit partagé : service muet = on n'insiste pas
NB_KEY = os.environ.get("NEXTBILLION_API_KEY", "").strip()
NB_URL = "https://api.nextbillion.io/directions/json"
NB_MAX_WP = 48   # GET : 50 points de passage au plus par appel (doc NextBillion), origine et destination en plus
NB_TZ = os.environ.get("ROADS_TZ", "Europe/Paris")  # fuseau des exemples de démo (heures locales du plan)
_NB = {"fails": 0, "calls": 0}


def decode_polyline(s, prec=6):
    """Polyline encodée (polyline6 par défaut chez NextBillion) → [[lat, lon], …]."""
    idx = lat = lng = 0
    out, f = [], 10 ** prec
    while idx < len(s):
        for which in (0, 1):
            res = shift = 0
            while True:
                b = ord(s[idx]) - 63
                idx += 1
                res |= (b & 0x1f) << shift
                shift += 5
                if b < 0x20:
                    break
            d = ~(res >> 1) if res & 1 else res >> 1
            if which == 0:
                lat += d
            else:
                lng += d
        out.append([lat / f, lng / f])
    return out


def future_departure(epoch, now=None, weeks=7 * 86400):
    """Une date passée n'a pas de trafic à prévoir : même jour de semaine, même heure, dans le futur."""
    now = now or time.time()
    while epoch < now + 3600:
        epoch += weeks
    return int(epoch)


def day_tours(vm, r):
    """Par jour : (heure de départ en secondes epoch, positions parcourues), d'après les trajets de la ressource."""
    from datetime import datetime
    try:
        from zoneinfo import ZoneInfo
        tz = ZoneInfo(NB_TZ)
    except Exception:  # noqa: BLE001
        tz = None
    d0 = (vm.get("days") or [{}])[0].get("date")
    if not d0:
        return []
    base = datetime.fromisoformat(d0 + "T00:00:00").replace(tzinfo=tz).timestamp() if tz else \
        datetime.fromisoformat(d0 + "T00:00:00+01:00").timestamp()
    days = {}
    for s in r.get("steps", []):
        if s[0] == "t" and s[3] and s[4] and s[3] != s[4]:
            d = days.setdefault(int(s[1] // 1440), {"dep": s[1], "seq": []})
            seq = d["seq"]
            if not seq or seq[-1] != s[3]:
                seq.append(s[3])
            seq.append(s[4])
    return [(base + d["dep"] * 60, d["seq"]) for _k, d in sorted(days.items()) if len(d["seq"]) >= 2]


def _nb_request(points, departure, timeout=30):
    """Itinéraire NextBillion (flexible, voiture, trafic à l'heure de départ) au format attendu par _split."""
    import urllib.parse
    q = {"option": "flexible", "mode": "car", "geometry": "polyline6", "key": NB_KEY,
         "origin": f"{points[0][0]:.6f},{points[0][1]:.6f}", "destination": f"{points[-1][0]:.6f},{points[-1][1]:.6f}",
         "departure_time": str(future_departure(departure))}
    if len(points) > 2:
        q["waypoints"] = "|".join(f"{a:.6f},{b:.6f}" for a, b in points[1:-1])
    req = urllib.request.Request(NB_URL + "?" + urllib.parse.urlencode(q), headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RefusedError(f"NextBillion HTTP {e.code}") if 400 <= e.code < 500 and e.code != 429 else RuntimeError(f"NextBillion HTTP {e.code}")
    if str(data.get("status", "")).lower() != "ok" or not data.get("routes"):
        raise RefusedError(f"NextBillion {data.get('status')} {data.get('msg', '')}".strip())
    line = decode_polyline(data["routes"][0]["geometry"])
    return {"routes": [{"geometry": {"coordinates": [[x, y] for y, x in line]}}],
            "waypoints": [{"location": [p[1], p[0]]} for p in points]}


def add_roads_nextbillion(vm, pause=0.15, log=print):
    """Tracés NextBillion avec trafic ; renvoie (trajets tracés, trajets laissés à OSRM)."""
    done = left = 0
    for r in vm.get("resources", []):
        roads = r.setdefault("roads", {})
        for dep, seq in day_tours(vm, r):
            for i in range(0, len(seq) - 1, NB_MAX_WP + 1):
                chunk = seq[i:i + NB_MAX_WP + 2]
                if _NB["fails"] >= 5:
                    left += len(chunk) - 1
                    continue
                try:
                    legs = _split(chunk, _nb_request(chunk, dep))
                    _NB["fails"] = 0
                except Exception as e:  # noqa: BLE001 — OSRM prendra le relais pour ces trajets
                    _NB["fails"] += 0 if isinstance(e, RefusedError) else 1
                    log(f"  {r['id']} : NextBillion indisponible ({e}) : tracé OSRM en secours")
                    left += len(chunk) - 1
                    continue
                finally:
                    _NB["calls"] += 1
                    time.sleep(pause)
                for a, b, g in zip(chunk, chunk[1:], legs):
                    roads[key(a, b)] = g
                    done += 1
    return done, left


def key(a, b):
    return f"{a[0]},{a[1]}>{b[0]},{b[1]}"


def _simplify(pts, tol=0.00012):
    """Douglas-Peucker (degrés), garde les extrémités."""
    if len(pts) < 3:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        (y1, x1), (y2, x2) = pts[i], pts[j]
        dx, dy = x2 - x1, y2 - y1
        n = math.hypot(dx, dy) or 1e-12
        best, idx = 0.0, None
        for k in range(i + 1, j):
            y, x = pts[k]
            d = abs(dy * (x - x1) - dx * (y - y1)) / n
            if d > best:
                best, idx = d, k
        if idx is not None and best > tol:
            keep[idx] = True
            stack += [(i, idx), (idx, j)]
    return [p for p, k in zip(pts, keep) if k]


def _request(points, timeout=20):
    """Premier serveur qui répond ; un refus (4xx) est définitif, une panne fait passer au serveur suivant."""
    last = None
    for base in SERVERS:
        try:
            return _request_one(base, points, timeout)
        except RefusedError:
            raise
        except Exception as e:
            last = e
    raise RuntimeError(f"aucun serveur de routage disponible ({last})")


def _request_one(base, points, timeout):
    coords = ";".join(f"{lon:.5f},{lat:.5f}" for lat, lon in points)
    url = f"{base}/route/v1/driving/{coords}?overview=full&geometries=geojson&steps=false"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read())
    except urllib.error.HTTPError as e:  # 400 = demande refusée (point hors route…) : pas une panne du service
        try:
            body = json.loads(e.read())
        except Exception:
            body = {}
        err = RefusedError(f"HTTP {e.code} {body.get('code', '')} {body.get('message', '')}".strip())
        if 400 <= e.code < 500 and e.code != 429:
            raise err
        raise RuntimeError(str(err))
    if data.get("code") != "Ok":
        raise RefusedError(data.get("code"))
    return data


class RefusedError(Exception):
    """Le service répond mais refuse cette demande précise : on réessaie trajet par trajet."""


def _split(points, data):
    """Découpe le tracé complet en un tracé par trajet, aux points de passage recalés sur la route."""
    line = [[c[1], c[0]] for c in data["routes"][0]["geometry"]["coordinates"]]
    snapped = [[w["location"][1], w["location"][0]] for w in data["waypoints"]]
    cuts, start = [0], 0
    for w in snapped[1:-1]:
        best, bi = float("inf"), start
        for i in range(start, len(line)):
            d = (line[i][0] - w[0]) ** 2 + (line[i][1] - w[1]) ** 2
            if d < best:
                best, bi = d, i
            if d == 0:
                break
        cuts.append(bi)
        start = bi
    cuts.append(len(line) - 1)
    legs = []
    for n in range(len(points) - 1):
        seg = line[cuts[n]:cuts[n + 1] + 1] or [points[n], points[n + 1]]
        seg = [list(points[n])] + seg + [list(points[n + 1])]  # du vrai point au vrai point
        legs.append([[round(a, 5), round(b, 5)] for a, b in _simplify(seg)])
    return legs


def tour_points(r):
    """Suite des positions parcourues par la ressource, d'après ses trajets (jour après jour)."""
    seq = []
    for s in r.get("steps", []):
        if s[0] == "t" and s[3] and s[4] and s[3] != s[4]:
            if not seq or seq[-1] != s[3]:
                seq.append(s[3])
            seq.append(s[4])
    return seq


def add_roads(vm, pause=1.1, log=print):
    """Ajoute les tracés manquants ; renvoie (trajets tracés, trajets restés en ligne droite).
    Avec une clé NextBillion, les tracés sont refaits avec le trafic (une seule fois : ils sont gardés ensuite)."""
    done = straight = 0
    t_plan = time.monotonic()
    meta = vm.setdefault("meta", {})
    nb_done = 0
    if NB_KEY and meta.get("roads") != "nextbillion":
        for r in vm.get("resources", []):
            r["roads"] = {}  # anciens tracés OSRM sans trafic : refaits
        nb_done, _left = add_roads_nextbillion(vm, log=log)
        done += nb_done
    for r in vm.get("resources", []):
        seq = tour_points(r)
        if len(seq) < 2:
            continue
        roads = r.setdefault("roads", {})
        if all(key(a, b) in roads for a, b in zip(seq, seq[1:])):
            continue
        for i in range(0, len(seq) - 1, MAX_WP - 1):
            chunk = seq[i:i + MAX_WP]
            legs = None
            _STATE["t0"] = _STATE["t0"] or time.monotonic()
            if _STATE["fails"] >= 5 or time.monotonic() - _STATE["t0"] > BUDGET_S:
                straight += len(chunk) - 1
                continue
            err = None
            for attempt in range(2):
                try:
                    legs = _split(chunk, _request(chunk))
                    _STATE["fails"] = 0
                    break
                except RefusedError as e:
                    err = e
                    break
                except Exception as e:  # réseau, quota, panne : on réessaie une fois
                    err = e
                    time.sleep(pause * 2)
            time.sleep(pause)
            if legs is None and isinstance(err, RefusedError) and len(chunk) > 2:
                legs = []  # refus d'ensemble : trajet par trajet, seuls les trajets refusés restent droits
                for a, b in zip(chunk, chunk[1:]):
                    try:
                        legs.append(_split([a, b], _request([a, b]))[0])
                    except Exception:
                        legs.append(None)
                    time.sleep(pause)
                bad = sum(g is None for g in legs)
                if bad:
                    log(f"  {r['id']} : {bad} trajet(s) refusé(s) par le routage ({err}) : en ligne droite")
                    straight += bad
            elif legs is None:
                if not isinstance(err, RefusedError):
                    _STATE["fails"] += 1
                log(f"  tracé routier indisponible pour {r['id']} ({err}) : lignes droites")
                straight += len(chunk) - 1
                continue
            for a, b, g in zip(chunk, chunk[1:], legs):
                if g and key(a, b) not in roads:  # un tracé NextBillion n'est jamais remplacé
                    roads[key(a, b)] = g
                    done += 1
    if nb_done and nb_done >= 0.9 * done:
        meta["roads"] = "nextbillion"   # tracé avec trafic (au moins 90 % des trajets)
    elif done:
        meta["roads"] = meta.get("roads") if meta.get("roads") == "nextbillion" and not NB_KEY else "osrm"
    if done or straight:
        log(f"    ({time.monotonic() - t_plan:.0f} s)", flush=True) if log is print else None
    return done, straight


def drawn_lines(vm, with_kind=False):
    """Ce que la carte dessine, tournée par tournée : tracés routiers s'ils existent, sinon lignes droites."""
    for r in vm.get("resources", []):
        roads = r.get("roads", {})
        seq = tour_points(r)
        for a, b in zip(seq, seq[1:]):
            g = roads.get(key(a, b))
            yield (r["id"], g or [a, b], bool(g)) if with_kind else (r["id"], g or [a, b])


def sea_audit(vm, step=0.003, margin=0.009, roads_too=False):
    """Points de LIGNE DROITE en pleine mer (point et ses 4 voisins à ~1 km en mer), par tournée. None sans masque.
    Un tracé routier au-dessus de l'eau est un pont ou une route du bord de mer : compté seulement si roads_too."""
    try:
        from global_land_mask import globe
    except ImportError:
        return None
    land = globe.is_land
    bad = {}
    for rid, line, is_road in drawn_lines(vm, with_kind=True):
        if is_road and not roads_too:
            continue
        for (a, b), (c, d) in zip(line, line[1:]):
            n = max(1, int(math.hypot(c - a, d - b) / step))
            for k in range(n + 1):
                la, lo = a + (c - a) * k / n, b + (d - b) * k / n
                if not land(la, lo) and not any(land(la + dy, lo + dx) for dy, dx in
                                                ((margin, 0), (-margin, 0), (0, margin * 1.4), (0, -margin * 1.4))):
                    bad[rid] = bad.get(rid, 0) + 1
    return bad
