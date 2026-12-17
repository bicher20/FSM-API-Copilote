#!/usr/bin/env python3
"""Tests de road_routes.py : découpage du tracé OSRM par trajet, repli en ligne droite, reprise des tracés existants."""
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import road_routes as rr  # noqa: E402
road_routes = rr

A, B, C = [43.70, 7.26], [43.66, 7.20], [43.58, 7.12]


def fake_osrm(points):
    """Réponse OSRM factice : une route qui passe par chaque point avec deux détours entre eux."""
    line = []
    for (a, b), (c, d) in zip(points, points[1:]):
        line += [[b, a], [b + 0.01, (a + c) / 2 + 0.02], [(b + d) / 2, c - 0.01]]
    line.append([points[-1][1], points[-1][0]])
    return {"code": "Ok", "routes": [{"geometry": {"coordinates": line}}],
            "waypoints": [{"location": [p[1], p[0]]} for p in points]}


def res(points, rid="R1"):
    steps = [["t", 0, 1, a, b] for a, b in zip(points, points[1:])]
    return {"id": rid, "steps": steps, "path": points}


class RoadRoutes(unittest.TestCase):
    def setUp(self):
        rr._STATE.update(fails=0, t0=None)

    def test_un_trace_par_trajet(self):
        vm = {"resources": [res([A, B, C])], "meta": {}}
        with mock.patch.object(rr, "_request", side_effect=fake_osrm), mock.patch.object(rr.time, "sleep"):
            ok, straight = rr.add_roads(vm, log=lambda *a: None)
        self.assertEqual((ok, straight), (2, 0))
        roads = vm["resources"][0]["roads"]
        self.assertEqual(set(roads), {rr.key(A, B), rr.key(B, C)})
        for (a, b) in ((A, B), (B, C)):
            g = roads[rr.key(a, b)]
            self.assertEqual(g[0], a)   # commence au vrai point
            self.assertEqual(g[-1], b)  # finit au vrai point
            self.assertGreater(len(g), 2)  # suit la route, pas une ligne droite
        self.assertEqual(vm["meta"]["roads"], "osrm")

    def test_echec_reste_en_ligne_droite(self):
        vm = {"resources": [res([A, B, C])]}
        with mock.patch.object(rr, "_request", side_effect=OSError("réseau")), mock.patch.object(rr.time, "sleep"):
            ok, straight = rr.add_roads(vm, log=lambda *a: None)
        self.assertEqual((ok, straight), (0, 2))
        lines = [seg for _r, seg in rr.drawn_lines(vm)]
        self.assertEqual(lines, [[A, B], [B, C]])

    def test_refus_trajet_par_trajet(self):
        def osrm(points):
            if len(points) > 2 or points == [B, C]:
                raise rr.RefusedError("HTTP 400 NoSegment")
            return fake_osrm(points)
        vm = {"resources": [res([A, B, C])]}
        with mock.patch.object(rr, "_request", side_effect=osrm), mock.patch.object(rr.time, "sleep"):
            ok, straight = rr.add_roads(vm, log=lambda *a: None)
        self.assertEqual((ok, straight), (1, 1))  # A→B par la route, B→C en ligne droite
        self.assertEqual(rr._STATE["fails"], 0)  # un refus n'est pas une panne

    def test_serveur_de_secours(self):
        calls = []
        def one(base, points, timeout):
            calls.append(base)
            if base == rr.SERVERS[0]:
                raise OSError("panne")
            return fake_osrm(points)
        with mock.patch.object(rr, "_request_one", side_effect=one):
            data = rr._request([A, B])
        self.assertEqual(data["code"], "Ok")
        self.assertEqual(calls, rr.SERVERS[:2])
        with mock.patch.object(rr, "_request_one", side_effect=rr.RefusedError("HTTP 400")) as m:
            with self.assertRaises(rr.RefusedError):
                rr._request([A, B])
            self.assertEqual(m.call_count, 1)  # un refus ne se retente pas ailleurs

    def test_traces_existants_gardes(self):
        r = res([A, B])
        r["roads"] = {rr.key(A, B): [A, [43.69, 7.25], B]}
        with mock.patch.object(rr, "_request", side_effect=AssertionError("pas d'appel")):
            self.assertEqual(rr.add_roads({"resources": [r]}, log=lambda *a: None), (0, 0))

    def test_longues_tournees_decoupees(self):
        pts = [[45 + i * 0.001, 5 + i * 0.001] for i in range(200)]
        calls = []
        with mock.patch.object(rr, "_request", side_effect=lambda p: calls.append(len(p)) or fake_osrm(p)), \
             mock.patch.object(rr.time, "sleep"):
            ok, _ = rr.add_roads({"resources": [res(pts)]}, log=lambda *a: None)
        self.assertEqual(ok, 199)
        self.assertTrue(all(n <= rr.MAX_WP for n in calls))

    def test_simplification(self):
        line = [[0, i * 0.001] for i in range(100)]
        self.assertEqual(rr._simplify(line), [line[0], line[-1]])



class NextBillion(unittest.TestCase):
    """Tracé avec trafic par NextBillion (si clé), OSRM en secours."""

    VM = {"days": [{"date": "2026-12-14"}], "meta": {"roads": "osrm"},
          "resources": [{"id": "T1", "roads": {"x": [[0, 0], [1, 1]]}, "steps": [
              ["t", 480, 500, [43.70, 7.26], [43.58, 7.12]], ["v", 500, 560, [43.58, 7.12], "J1"],
              ["t", 560, 590, [43.58, 7.12], [43.70, 7.26]],
              ["t", 1440 + 480, 1440 + 500, [43.70, 7.26], [43.66, 7.21]]]}]}

    def test_polyline(self):
        pts = road_routes.decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@", prec=5)
        self.assertEqual([[round(a, 3), round(b, 3)] for a, b in pts], [[38.5, -120.2], [40.7, -120.95], [43.252, -126.453]])

    def test_date_passee_reportee_meme_jour_et_heure(self):
        now = 2_000_000_000
        t = road_routes.future_departure(now - 3 * 86400, now=now)
        self.assertGreater(t, now)
        self.assertEqual((t - (now - 3 * 86400)) % (7 * 86400), 0)

    def test_une_tournee_par_jour_avec_son_heure_de_depart(self):
        tours = road_routes.day_tours(self.VM, self.VM["resources"][0])
        self.assertEqual(len(tours), 2)
        self.assertEqual(len(tours[0][1]), 3)
        self.assertEqual(tours[1][0] - tours[0][0], 86400)  # même heure, le lendemain

    def test_trace_nextbillion_remplace_osrm_et_secours(self):
        import copy
        vm = copy.deepcopy(self.VM)
        calls = []

        def fake_nb(points, dep):
            calls.append(dep)
            if len(calls) == 2:
                raise road_routes.RefusedError("NextBillion 422")
            return {"routes": [{"geometry": {"coordinates": [[p[1], p[0]] for p in points]}}],
                    "waypoints": [{"location": [p[1], p[0]]} for p in points]}

        def fake_osrm(points, timeout=20):
            return {"routes": [{"geometry": {"coordinates": [[p[1], p[0]] for p in points]}}],
                    "waypoints": [{"location": [p[1], p[0]]} for p in points]}
        with mock.patch.object(road_routes, "NB_KEY", "k"), mock.patch.object(road_routes, "_nb_request", fake_nb), \
                mock.patch.object(road_routes, "_request", fake_osrm), mock.patch.object(road_routes.time, "sleep"):
            road_routes._NB["fails"] = 0
            done, straight = road_routes.add_roads(vm, log=lambda *a, **k: None)
        r = vm["resources"][0]
        self.assertNotIn("x", r["roads"])            # anciens tracés sans trafic refaits
        self.assertEqual(len(calls), 2)               # un appel par jour
        self.assertEqual(len(r["roads"]), 3)          # jour 2 refusé par NextBillion : OSRM a pris le relais
        self.assertEqual(vm["meta"]["roads"], "osrm") # moins de 90 % des trajets avec trafic : on ne le prétend pas

if __name__ == "__main__":
    unittest.main()
