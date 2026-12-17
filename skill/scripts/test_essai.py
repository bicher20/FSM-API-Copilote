"""
Tests du parcours « 15 minutes » : géocodage des adresses dans csv_to_payload.py et commande `nomadia essai`.
Aucun appel réseau réel : le géocodage et /v1/schedule sont simulés (fonctions _post remplacées).
Exécuter : python3 skill/scripts/test_essai.py
"""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import csv_to_payload as c2p  # noqa: E402
import essai  # noqa: E402
import sandbox_server  # noqa: E402
from validate_payload import validate  # noqa: E402

FAKE_KEY = "cle-de-test-NE-DOIT-JAMAIS-APPARAITRE"
NO_KEY_ENV = {k: v for k, v in os.environ.items() if not k.startswith("NOMADIA_")}
KEY_ENV = dict(NO_KEY_ENV, NOMADIA_TEST_API_KEY=FAKE_KEY)

JOBS = """id;adresse;duree_min;fenetre_debut;fenetre_fin
J1;26 avenue André Morizet, 92100 Boulogne-Billancourt;30;2026-12-08 08:00;2026-12-08 17:00
J2;31 rue Péclet, 75015 Paris;45;2026-12-08 08:00;2026-12-08 17:00
J3;31 rue Péclet, 75015 Paris;20;2026-12-08 08:00;2026-12-08 17:00
"""
RES = """id;depart_adresse;debut_shift;fin_shift
R1;Place de l'Hôtel de Ville, 75004 Paris;2026-12-08 08:00;2026-12-08 18:00
"""


class FakeApi:
    """Remplace POST /v1/geocode et /v1/schedule. `bad` : adresses (sous-chaîne) introuvables ; `low` : score faible."""

    def __init__(self, bad=(), low=()):
        self.calls, self.bad, self.low = [], bad, low

    def __call__(self, base, path, key, body, timeout=60):
        assert key == FAKE_KEY and base.rstrip("/") == c2p.DEFAULT_URL  # toujours l'environnement de TEST
        self.calls.append((path, body))
        if path == "/v1/geocode":
            assert 1 <= len(body["addresses"]) <= 100
            out = []
            for a in body["addresses"]:
                txt = json.dumps(a, ensure_ascii=False)
                if any(b in txt for b in self.bad):
                    out.append({"id": a["id"], "found": False})
                    continue
                r = sandbox_server._fake_geocode({k: v for k, v in a.items() if k != "id"})
                r.update(id=a["id"], score=40.0 if any(s in txt for s in self.low) else 98.0, quality="ADDRESS_POINT")
                out.append(r)
            n = len(body["addresses"])
            return 200, {"results": out, "usage": {"credits_consumed": -(-n // 10), "plan": "trial"}}
        if path == "/v1/schedule":
            plan, alloc = sandbox_server.schedule(body)
            plan["usage"] = {"credits_consumed": 5 + len(body["resources"]) * alloc, "credit_balance": 900, "plan": "trial"}
            return 200, plan
        return 404, {"code": "invalid_request"}

    def n(self, path):
        return sum(1 for p, _ in self.calls if p == path)


def write(d, jobs=JOBS, res=RES):
    d = Path(d)
    d.mkdir(parents=True, exist_ok=True)
    (d / "jobs.csv").write_text(jobs, encoding="utf-8")
    (d / "resources.csv").write_text(res, encoding="utf-8")
    return d


def run_essai(args, env, api=None):
    out = io.StringIO()
    with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(c2p, "_post", api or FakeApi()), \
            mock.patch.object(essai, "_post", api or FakeApi()), mock.patch("sys.stderr", io.StringIO()):
        rc = essai.main(args, out=out)
    return rc, out.getvalue()


class Adresses(unittest.TestCase):
    def test_decoupage_adresse(self):
        self.assertEqual(c2p.split_address("26 avenue André Morizet, 92100 Boulogne-Billancourt"),
                         {"address_line": "26 avenue André Morizet", "post_code": "92100", "city": "Boulogne-Billancourt",
                          "country_code": "FR"})
        self.assertEqual(c2p.split_address("75004 Paris")["post_code"], "75004")
        self.assertEqual(c2p.split_address("1 rue Inconnue sans code"), {"address_line": "1 rue Inconnue sans code", "country_code": "FR"})

    def test_cout_par_lots(self):
        self.assertEqual([c2p.geocode_cost(n) for n in (0, 1, 10, 11, 100, 101, 150, 250)], [0, 1, 1, 2, 10, 11, 15, 25])

    def test_geocodage_mocke_et_cache(self):
        with tempfile.TemporaryDirectory() as t:
            d = write(t)
            api = FakeApi()
            with mock.patch.dict(os.environ, KEY_ENV, clear=True), mock.patch.object(c2p, "_post", api):
                p, rep = c2p.convert(d / "jobs.csv", d / "resources.csv", yes=True, log=lambda m: None)
                self.assertEqual(api.n("/v1/geocode"), 1)
                self.assertEqual(rep["addresses"], 3)  # J2 et J3 : même adresse, géocodée une fois
                self.assertEqual(rep["credits"], 1)
                self.assertFalse(validate(p)[0])
                self.assertTrue(all(loc["id"].startswith("LOC-") for loc in p["locations"]))
                cache = (d / ".geocache.json").read_text(encoding="utf-8")
                self.assertNotIn(FAKE_KEY, cache)
                # 2e passage : tout vient du cache, aucun appel, aucune confirmation demandée
                p2, rep2 = c2p.convert(d / "jobs.csv", d / "resources.csv",
                                       confirm=lambda n, c: self.fail("confirmation inutile"), log=lambda m: None)
                self.assertEqual(api.n("/v1/geocode"), 1)
                self.assertEqual(rep2["from_cache"], 3)
                self.assertEqual(p2, p)

    def test_lots_de_100(self):
        jobs = "id;adresse;duree_min;fenetre_debut;fenetre_fin\n" + "".join(
            f"J{i};{i} rue de la Paix, 75002 Paris;10;2026-12-08 08:00;2026-12-08 17:00\n" for i in range(1, 151))
        with tempfile.TemporaryDirectory() as t:
            d = write(t, jobs=jobs)
            api = FakeApi()
            seen = []
            with mock.patch.dict(os.environ, KEY_ENV, clear=True), mock.patch.object(c2p, "_post", api):
                _, rep = c2p.convert(d / "jobs.csv", d / "resources.csv", log=lambda m: None,
                                     confirm=lambda n, c: seen.append((n, c)) or True)
            self.assertEqual(seen, [(151, 16)])  # 100 -> 10 crédits, 51 -> 6 crédits
            self.assertEqual([len(b["addresses"]) for p, b in api.calls], [100, 51])

    def test_confirmation_refusee(self):
        with tempfile.TemporaryDirectory() as t:
            d = write(t)
            api = FakeApi()
            with mock.patch.dict(os.environ, KEY_ENV, clear=True), mock.patch.object(c2p, "_post", api):
                with self.assertRaises(c2p.GeocodeError) as cm:
                    c2p.convert(d / "jobs.csv", d / "resources.csv", confirm=lambda n, c: False, log=lambda m: None)
            self.assertIn("--yes", str(cm.exception))
            self.assertEqual(api.calls, [])

    def test_adresses_introuvables_ou_incertaines(self):
        with tempfile.TemporaryDirectory() as t:
            d = write(t)
            api = FakeApi(bad=("Morizet",), low=("Hôtel de Ville",))
            with mock.patch.dict(os.environ, KEY_ENV, clear=True), mock.patch.object(c2p, "_post", api):
                with self.assertRaises(c2p.GeocodeError) as cm:
                    c2p.convert(d / "jobs.csv", d / "resources.csv", yes=True, log=lambda m: None)
            msg = str(cm.exception)
            self.assertIn("jobs.csv ligne 2 (J1)", msg)
            self.assertIn("introuvable", msg)
            self.assertIn("resources.csv ligne 2 (R1)", msg)
            self.assertIn("score 40", msg)
            self.assertNotIn("J2", msg)
            # CLI : rien n'est écrit
            out = d / "payload.json"
            with mock.patch.dict(os.environ, KEY_ENV, clear=True), mock.patch.object(c2p, "_post", api), \
                    mock.patch("sys.stderr", io.StringIO()) as err:
                rc = c2p.main([str(d / "jobs.csv"), str(d / "resources.csv"), "-o", str(out), "--yes"])
            self.assertEqual(rc, 1)
            self.assertFalse(out.exists())
            self.assertIn("aucun payload écrit", err.getvalue())
            self.assertEqual(api.n("/v1/geocode"), 1)  # 2e passage : tout venait du cache

    def test_sans_cle(self):
        with tempfile.TemporaryDirectory() as t:
            d = write(t)
            api = FakeApi()
            with mock.patch.dict(os.environ, NO_KEY_ENV, clear=True), mock.patch.object(c2p, "_post", api):
                with self.assertRaises(c2p.GeocodeError) as cm:
                    c2p.convert(d / "jobs.csv", d / "resources.csv", yes=True, log=lambda m: None)
            msg = str(cm.exception)
            for s in ("NOMADIA_TEST_API_KEY", "dashboard/cles-api", "latitude", "--demo"):
                self.assertIn(s, msg)
            self.assertEqual(api.calls, [])

    def test_demo_positions_fictives(self):
        with tempfile.TemporaryDirectory() as t:
            d = write(t)
            api = FakeApi()
            with mock.patch.dict(os.environ, NO_KEY_ENV, clear=True), mock.patch.object(c2p, "_post", api):
                p, rep = c2p.convert(d / "jobs.csv", d / "resources.csv", demo=True, log=lambda m: None)
            self.assertTrue(rep["fictive"])
            self.assertEqual(api.calls, [])
            self.assertFalse((d / ".geocache.json").exists())  # jamais de position fictive dans le cache
            self.assertTrue(all(loc["id"].startswith("FICTIF-") for loc in p["locations"]))
            self.assertFalse(validate(p)[0])
            for loc in p["locations"]:  # près de Paris (codes postaux 75/92)
                self.assertTrue(48.7 < loc["latitude"] < 49.0 and 2.0 < loc["longitude"] < 2.6, loc)

    def test_coordonnees_prioritaires_et_csv_gps_inchange(self):
        with tempfile.TemporaryDirectory() as t:
            d = write(t, jobs=c2p.TEMPLATE_JOBS_GPS, res=c2p.TEMPLATE_RESOURCES_GPS)
            api = FakeApi()
            with mock.patch.dict(os.environ, NO_KEY_ENV, clear=True), mock.patch.object(c2p, "_post", api):
                p, rep = c2p.convert(d / "jobs.csv", d / "resources.csv", log=lambda m: None)
            self.assertEqual(api.calls, [])
            self.assertEqual(rep["addresses"], 0)
            self.assertEqual(p, c2p.build(c2p.read_rows(d / "jobs.csv"), c2p.read_rows(d / "resources.csv")))
            self.assertEqual(p["locations"][0], {"id": "LOC-1", "latitude": 48.8566, "longitude": 2.3522})
            # adresse ET coordonnées : les coordonnées gagnent, aucun géocodage
            jobs = "id;adresse;latitude;longitude;duree_min;fenetre_debut;fenetre_fin\nJ1;1 rue X, 75001 Paris;48.86;2.34;30;2026-12-08 08:00;2026-12-08 12:00\n"
            write(d, jobs=jobs, res=c2p.TEMPLATE_RESOURCES_GPS)
            with mock.patch.dict(os.environ, NO_KEY_ENV, clear=True), mock.patch.object(c2p, "_post", api):
                p, rep = c2p.convert(d / "jobs.csv", d / "resources.csv", log=lambda m: None)
            self.assertEqual(api.calls, [])
            self.assertIn({"id": "LOC-2", "latitude": 48.86, "longitude": 2.34}, p["locations"])

    def test_build_refuse_adresse_non_geocodee(self):
        with self.assertRaises(c2p.CsvError) as cm:
            c2p.build([{"id": "J1", "adresse": "1 rue X, 75001 Paris", "duree_min": "30",
                        "fenetre_debut": "2026-12-08 08:00", "fenetre_fin": "2026-12-08 12:00"}], [])
        self.assertIn("géocodée", str(cm.exception))

    def test_template_adresses(self):
        with tempfile.TemporaryDirectory() as t:
            with mock.patch("sys.stdout", io.StringIO()):
                self.assertEqual(c2p.main(["--template", t]), 0)
            rows = c2p.read_rows(Path(t) / "jobs.csv")
            self.assertTrue(rows and all(r["adresse"] and not r.get("latitude") for r in rows))
            self.assertNotIn(c2p.TEMPLATE_DAY, (Path(t) / "jobs.csv").read_text(encoding="utf-8"))  # date à venir


class Essai(unittest.TestCase):
    def test_dossier_vide_cree_les_modeles(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t) / "mon-essai"
            rc, out = run_essai([str(d)], NO_KEY_ENV)
            self.assertEqual(rc, 0)
            self.assertTrue((d / "jobs.csv").exists() and (d / "resources.csv").exists())
            self.assertFalse((d / "payload.json").exists())
            self.assertIn("adresse", out)
            self.assertIn("--demo", out)

    def test_parcours_complet_demo(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t) / "mon-essai"
            run_essai([str(d)], NO_KEY_ENV)
            api = FakeApi()
            rc, out = run_essai([str(d), "--demo"], KEY_ENV, api)  # même avec une clé, --demo n'envoie rien
            self.assertEqual(rc, 0, out)
            self.assertEqual(api.calls, [])
            for n in range(1, 7):
                self.assertIn(f"Étape {n}/6", out)
            for f in ("payload.json", "payload.response.json", "plan.html"):
                self.assertTrue((d / f).exists(), f)
            payload = json.loads((d / "payload.json").read_text(encoding="utf-8"))
            self.assertFalse(validate(payload)[0])
            self.assertIn("FICTIVES", out)
            self.assertIn("SIMULATEUR", out)
            self.assertIn("Planifiés :", out)
            html = (d / "plan.html").read_text(encoding="utf-8")
            self.assertIn("POSITIONS FICTIVES", html)
            self.assertNotIn(FAKE_KEY, out + html)

    def test_sans_cle_ni_demo(self):
        with tempfile.TemporaryDirectory() as t:
            d = write(Path(t) / "e")
            rc, out = run_essai([str(d)], NO_KEY_ENV)
            self.assertEqual(rc, 1)
            self.assertIn("--demo", out)
            self.assertFalse((d / "payload.json").exists())
            # coordonnées déjà là, pas de clé : étapes gratuites faites, rien envoyé
            write(d, jobs=c2p.TEMPLATE_JOBS_GPS, res=c2p.TEMPLATE_RESOURCES_GPS)
            rc, out = run_essai([str(d)], NO_KEY_ENV)
            self.assertEqual(rc, 1)
            self.assertIn("Étape 5/6", out)
            self.assertIn("Pas de clé", out)
            self.assertTrue((d / "payload.json").exists())
            self.assertFalse((d / "payload.response.json").exists())

    def test_cle_sans_confirmation_rien_n_est_envoye(self):
        with tempfile.TemporaryDirectory() as t:
            d = write(Path(t) / "e", jobs=c2p.TEMPLATE_JOBS_GPS, res=c2p.TEMPLATE_RESOURCES_GPS)
            api = FakeApi()
            with mock.patch("sys.stdin", io.StringIO("")):
                rc, out = run_essai([str(d)], KEY_ENV, api)
            self.assertEqual(rc, 0)
            self.assertEqual(api.calls, [])
            self.assertIn("--yes", out)

    def test_parcours_reel_mocke(self):
        with tempfile.TemporaryDirectory() as t:
            d = write(Path(t) / "e")
            api = FakeApi()
            rc, out = run_essai([str(d), "--yes"], KEY_ENV, api)
            self.assertEqual(rc, 0, out)
            self.assertEqual((api.n("/v1/geocode"), api.n("/v1/schedule")), (1, 1))
            self.assertIn("API Nomadia (environnement de test)", out)
            self.assertNotIn("FICTIVES", out)
            resp = json.loads((d / "payload.response.json").read_text(encoding="utf-8"))
            self.assertIn("summary", resp)
            for f in (d / "payload.json", d / "payload.response.json", d / "plan.html", d / ".geocache.json"):
                self.assertNotIn(FAKE_KEY, f.read_text(encoding="utf-8"))
            self.assertNotIn(FAKE_KEY, out)
            # relance : géocodage depuis le cache
            rc, out = run_essai([str(d), "--yes"], KEY_ENV, api)
            self.assertEqual(api.n("/v1/geocode"), 1)

    def test_adresse_introuvable_arrete_le_parcours(self):
        with tempfile.TemporaryDirectory() as t:
            d = write(Path(t) / "e")
            rc, out = run_essai([str(d), "--yes"], KEY_ENV, FakeApi(bad=("Péclet",)))
            self.assertEqual(rc, 1)
            self.assertIn("jobs.csv ligne 3 (J2)", out)
            self.assertIn("jobs.csv ligne 4 (J3)", out)
            self.assertFalse((d / "payload.json").exists())

    def test_commande_enregistree_et_cli(self):
        import nomadia
        self.assertEqual(nomadia.COMMANDS["essai"][0], "essai.py")
        with tempfile.TemporaryDirectory() as t:
            env = dict(NO_KEY_ENV, PYTHONIOENCODING="utf-8")
            cmd = [sys.executable, "-I", str(HERE / "nomadia.py"), "essai", str(Path(t) / "x")]
            subprocess.run(cmd, capture_output=True, env=env)
            p = subprocess.run(cmd + ["--demo"], capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertTrue((Path(t) / "x" / "plan.html").exists())


class HeureEte(unittest.TestCase):
    """Les heures du CSV sont locales : décalage d'hiver ou d'été selon la date (défaut Europe/Paris)."""

    def test_hiver_ete_et_bascules(self):
        self.assertEqual(c2p.offset_for("2026-12-14T08:00", "Europe/Paris"), "+01:00")
        self.assertEqual(c2p.offset_for("2027-06-15T08:00", "Europe/Paris"), "+02:00")
        self.assertEqual(c2p.offset_for("2027-03-28T01:30", "Europe/Paris"), "+01:00")
        self.assertEqual(c2p.offset_for("2027-03-28T03:30", "Europe/Paris"), "+02:00")
        self.assertEqual(c2p.offset_for("2027-10-31T04:00", "Europe/Paris"), "+01:00")

    def test_decalage_fixe_garde(self):
        self.assertEqual(c2p.offset_for("2027-06-15T08:00", "+01:00"), "+01:00")

    def test_sans_zoneinfo_regle_europeenne(self):
        with mock.patch.dict(sys.modules, {"zoneinfo": None}):  # import zoneinfo → ImportError
            self.assertEqual(c2p.offset_for("2027-06-15T08:00", "Europe/Paris"), "+02:00")
            self.assertEqual(c2p.offset_for("2026-12-14T08:00", "Europe/Paris"), "+01:00")

    def test_essai_utilise_europe_paris_par_defaut(self):
        self.assertEqual(c2p.DEFAULT_TZ, "Europe/Paris")


class GrosVolumes(unittest.TestCase):
    def _payload(self, n_res, n_jobs):
        locs = [{"id": f"L{i}", "latitude": 45 + (i % 7) * 0.3, "longitude": 2 + (i % 11) * 0.3} for i in range(n_res + n_jobs)]
        res = [{"id": f"T{i}", "start_location_id": f"L{i}", "end_location_id": f"L{i}",
                "shifts": [{"start": "2027-06-15T08:00:00+02:00", "end": "2027-06-15T17:00:00+02:00"}]} for i in range(n_res)]
        jobs = [{"id": f"J{i}", "location_id": f"L{n_res + i}", "duration": "PT30M",
                 "time_window": {"earliest_start": "2027-06-15T08:00:00+02:00", "latest_start": "2027-06-15T17:00:00+02:00"}} for i in range(n_jobs)]
        return {"locations": locs, "resources": res, "jobs": jobs}

    def test_petit_volume_un_seul_lot(self):
        self.assertEqual(len(essai.plan_batches(self._payload(10, 100))[0]), 1)

    def test_au_dela_des_limites_decoupe_sans_perte(self):
        p = self._payload(60, 900)
        batches, _ = essai.plan_batches(p)
        self.assertGreater(len(batches), 1)
        for b in batches:
            self.assertLessEqual(len(b["resources"]), 50)
            self.assertLessEqual(len(b["resources"]) * len(b["jobs"]), essai.CALC_BUDGET * 1.5)
        self.assertEqual(sorted(j["id"] for b in batches for j in b["jobs"]), sorted(j["id"] for j in p["jobs"]))

    def test_fusion_des_reponses(self):
        r1 = {"summary": {"jobs_submitted": 3, "jobs_allocated": 2, "resources_used": 1, "work_time": "PT1H",
                          "travel_time": "PT30M", "distance_in_metres": 1000.0},
              "routes": [{"resource_id": "A"}], "unallocated_job_reasons": [{"job_id": "x"}],
              "usage": {"plan": "test", "credits_consumed": 8, "credit_balance": 100}}
        r2 = {"summary": {"jobs_submitted": 2, "jobs_allocated": 2, "resources_used": 1, "work_time": "PT45M",
                          "travel_time": "PT45M", "distance_in_metres": 500.0},
              "routes": [{"resource_id": "B"}], "usage": {"credits_consumed": 7, "credit_balance": 92}}
        m = essai.merge_responses([r1, r2])
        self.assertEqual(m["summary"]["jobs_allocated"], 4)
        self.assertEqual(m["summary"]["work_time"], "PT1H45M0S")
        self.assertEqual(m["summary"]["travel_time"], "PT1H15M0S")
        self.assertEqual(m["usage"]["credits_consumed"], 15)
        self.assertEqual(m["usage"]["credit_balance"], 92)
        self.assertEqual([r["resource_id"] for r in m["routes"]], ["A", "B"])


class Resume(unittest.TestCase):
    def test_non_planifies_regroupes_par_raison_avec_correction(self):
        payload = {"jobs": [{"id": f"J{i}"} for i in range(7)], "resources": []}
        resp = {"summary": {"jobs_submitted": 7, "jobs_allocated": 0}, "routes": [],
                "unallocated_job_reasons": [{"job_id": f"J{i}", "unallocated_reason": "NoPossibleResources"} for i in range(6)]
                + [{"job_id": "J6", "unallocated_reason": "AllPossibleResourcesFull"}]}
        txt = "\n".join(essai.summary_lines(payload, resp))
        self.assertIn("6 ×", txt)
        self.assertIn("et 2 autre(s)", txt)
        self.assertIn("que faire", txt)
        self.assertEqual(txt.count("J5"), 0)  # pas de liste à rallonge

    def test_tournees_limitees(self):
        resp = {"summary": {}, "routes": [{"resource_id": f"T{i}", "steps": [{"type": "visit", "job_id": f"J{i}",
                "start": "2027-06-15T08:00:00+02:00", "end": "2027-06-15T09:00:00+02:00"}]} for i in range(20)]}
        txt = "\n".join(essai.summary_lines({"jobs": [], "resources": []}, resp))
        self.assertIn("12 autres tournées", txt)


class Kpi(unittest.TestCase):
    def test_indicateurs_et_csv_autre_moteur(self):
        import kpi
        payload = {"jobs": [{"id": "A"}, {"id": "B"}, {"id": "C"}],
                   "resources": [{"id": "T1", "shifts": [{"start": "2027-06-15T08:00:00+02:00", "end": "2027-06-15T12:00:00+02:00"}]}]}
        resp = {"routes": [{"resource_id": "T1", "steps": [
            {"type": "travel", "start": "2027-06-15T08:00:00+02:00", "end": "2027-06-15T08:30:00+02:00", "distance_in_metres": 20000},
            {"type": "visit", "job_id": "A", "start": "2027-06-15T08:30:00+02:00", "end": "2027-06-15T09:30:00+02:00"},
            {"type": "travel", "start": "2027-06-15T09:30:00+02:00", "end": "2027-06-15T10:00:00+02:00", "distance_in_metres": 10000},
            {"type": "visit", "job_id": "B", "start": "2027-06-15T10:00:00+02:00", "end": "2027-06-15T11:00:00+02:00"}]}]}
        k = kpi.compute(payload, kpi.visits_from_response(resp))
        self.assertEqual((k["activites_planifiees"], k["activites_demandees"], k["shifts_utilises"]), (2, 3, 1))
        self.assertAlmostEqual(k["duree_planifiee_h"], 2.0)
        self.assertAlmostEqual(k["trajet_h"], 1.0)
        self.assertAlmostEqual(k["distance_km"], 30.0)
        self.assertAlmostEqual(k["remplissage_shifts"], 0.75)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "autre.csv")
            with open(p, "w", encoding="utf-8") as f:
                f.write("ressource;intervention;debut;fin;trajet_s;distance_m\n"
                        "T1;A;2027-06-15T08:30:00+02:00;2027-06-15T09:30:00+02:00;1800;20000\n"
                        "T1;B;2027-06-15T10:00:00+02:00;2027-06-15T11:00:00+02:00;1800;10000\n")
            self.assertEqual(kpi.compute(payload, kpi.visits_from_csv(p)), k)


class Complements(unittest.TestCase):
    """Les compléments d'adresse sont retirés avant le géocodage, sans abîmer les noms de rue."""

    def test_retires(self):
        cas = {"Bât. B, Appt 12, 14 rue de la Paix, 75002 Paris": "14 rue de la Paix",
               "14 rue de la Paix Bâtiment C 3e étage, 75002 Paris": "14 rue de la Paix",
               "Résidence Les Lilas, 3 allée des Pins, 33000 Bordeaux": "3 allée des Pins",
               "BP 123, 5 boulevard Haussmann, 75009 Paris Cedex 09": "5 boulevard Haussmann",
               "Lieu-dit La Ferme Neuve, 24200 Sarlat-la-Canéda": "La Ferme Neuve"}
        for txt, line in cas.items():
            self.assertEqual(c2p.split_address(txt)["address_line"], line, txt)
        self.assertEqual(c2p.split_address("BP 123, 5 boulevard Haussmann, 75009 Paris Cedex 09")["city"], "Paris")

    def test_noms_de_rue_intacts(self):
        for txt in ["12 rue de la Tour, 75016 Paris", "8 place de la Porte Maillot, 75017 Paris", "3 rue du Lot, 46000 Cahors",
                    "2 rue Appert, 44000 Nantes", "10 rue Bateau, 59000 Lille", "5 rue de l'Escalier, 13001 Marseille",
                    "Résidence du Parc, 69003 Lyon"]:
            self.assertEqual(c2p.split_address(txt)["address_line"], txt.split(", ")[0] if txt.count(",") == 1 else txt, txt)


class RetardAutorise(unittest.TestCase):
    """late_start: allowed n'a pas de plafond : doctor prévient, kpi et essai montrent les retards."""

    payload = {"jobs": [{"id": "A", "time_window": {"earliest_start": "2027-06-15T08:00:00+02:00",
                                                    "latest_start": "2027-06-15T10:00:00+02:00", "late_start": "allowed"}},
                        {"id": "B", "time_window": {"earliest_start": "2027-06-15T08:00:00+02:00",
                                                    "latest_start": "2027-06-15T10:00:00+02:00"}}],
               "resources": [{"id": "T1", "shifts": [{"start": "2027-06-15T08:00:00+02:00", "end": "2027-06-15T18:00:00+02:00"},
                                                     {"start": "2027-06-17T08:00:00+02:00", "end": "2027-06-17T18:00:00+02:00"}]}]}
    resp = {"summary": {"jobs_submitted": 2, "jobs_allocated": 2}, "routes": [{"resource_id": "T1", "steps": [
        {"type": "visit", "job_id": "B", "start": "2027-06-15T09:00:00+02:00", "end": "2027-06-15T10:00:00+02:00"},
        {"type": "visit", "job_id": "A", "start": "2027-06-17T09:00:00+02:00", "end": "2027-06-17T10:00:00+02:00"}]}]}

    def test_doctor_previent(self):
        _e, w = validate(dict(self.payload, locations=[]))
        self.assertTrue(any("late_start: allowed" in x and "plafond" in x for x in w), w)

    def test_kpi_et_resume(self):
        import kpi
        k = kpi.compute(self.payload, kpi.visits_from_response(self.resp))
        self.assertEqual((k["demarrages_apres_creneau"], k["retards_plus_24h"]), (1, 1))
        self.assertAlmostEqual(k["retard_max_h"], 47.0)
        txt = "\n".join(essai.summary_lines(self.payload, self.resp))
        self.assertIn("après la fin de leur créneau", txt)
        self.assertIn("à un autre jour", txt)


class MessagesAccueil(unittest.TestCase):
    def test_aucune_accolade_non_remplacee(self):
        """Le premier passage explique quoi remplir : aucun « {variable} » laissé tel quel, une vraie date."""
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run([sys.executable, os.path.join(HERE, "nomadia.py"), "essai", os.path.join(d, "x")],
                               capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotRegex(r.stdout, r"\{[a-z_.()]+\}")
        self.assertIn(c2p.next_workday(), r.stdout)



class CodesDeLaDoc(unittest.TestCase):
    """Les 17 raisons de non-planification de la doc publique (quick start) ont un libellé FR et EN et, sauf
    Unknown, une correction concrète dans le résumé d'essai."""
    CODES = ["NotCalculated", "Unknown", "ZeroValue", "NoValidTimeWithinSchedulingWindow", "NoPossibleResources",
             "AllPossibleResourcesFull", "NoAvailableResourcesMaxTravel", "NoAvailableResourcesMaxTravelInShift",
             "AvailableResourcesLittleTime", "PossibleResourcesDistant", "PossibleResourcesHaveMaxJobs",
             "PossibleResourcesNoShiftAtTime", "LowValue", "CostsOutweighJobValue", "JobInvalid",
             "InvalidFixedJobsInPossibleRoute", "ResourceNotPermitted"]

    def test_libelles_et_corrections(self):
        import plan_map
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "viewer", "viewer.js"),
                  encoding="utf-8") as f:
            js = f.read()
        for c in self.CODES:
            with self.subTest(code=c):
                self.assertIn(c, plan_map.REASONS)
                self.assertIn(c + ":", js)
                if c != "Unknown":
                    self.assertIn(c, essai.REMEDIES)

if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    unittest.main()
