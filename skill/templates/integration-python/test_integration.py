"""Tests de l'intégration contre la SANDBOX LOCALE (aucune clé, aucun crédit, aucun réseau externe).
Lancer :  python -m unittest nomadia_integration.test_integration -v   (depuis le dossier parent)
Si sample_data.json existe (données réelles du client, format client), il est utilisé ; sinon des données
synthétiques sont fabriquées à partir des noms de champs de mapping.json."""
import json
import os
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "sandbox"))
os.environ["SANDBOX_QUIET"] = "1"
import sandbox_server  # noqa: E402

from . import integration  # noqa: E402


def _set(d, path, val):
    cur = d
    parts = path.split(".")
    for p in parts[:-1]:
        cur = cur.setdefault(p, {})
    cur[parts[-1]] = val


def _sample():
    p = os.path.join(HERE, "sample_data.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        return d["jobs"], d["resources"]
    with open(os.path.join(HERE, "mapping.json"), encoding="utf-8") as f:
        m = json.load(f)
    jm, rm = m["job"], m["resource"]
    off = m.get("timezone_offset") or "+00:00"
    day = datetime(2026, 12, 7, 8, 0)
    iso = lambda dt: dt.strftime("%Y-%m-%dT%H:%M:%S") + (off if "CONFIRMER" not in off else "+00:00")  # noqa: E731
    unit = {"minutes": 45, "hours": 1, "seconds": 2700}.get(jm.get("duration_unit"), "PT45M")
    jobs, res = [], []
    for i in range(6):
        j = {}
        _set(j, jm["id"], f"J{i}")
        _set(j, jm["duration"], unit)
        _set(j, jm["earliest_start"], iso(day))
        _set(j, jm["latest_start"], iso(day + timedelta(hours=8)))
        _set(j, jm["latitude"], 48.85 + i * 0.01)
        _set(j, jm["longitude"], 2.35 + i * 0.01)
        jobs.append(j)
    for i in range(2):
        r = {}
        _set(r, rm["id"], f"R{i}")
        _set(r, rm["shift_start"], iso(day))
        _set(r, rm["shift_end"], iso(day + timedelta(hours=10)))
        if rm.get("latitude"):
            _set(r, rm["latitude"], 48.85)
            _set(r, rm["longitude"], 2.35)
        res.append(r)
    return jobs, res


class IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = sandbox_server.make_server(0, credits=10_000)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_address[1]}/api"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        self.log = tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False).name
        os.unlink(self.log)
        for k in [k for k in os.environ if k.startswith("NOMADIA_")]:
            del os.environ[k]
        os.environ.update({"NOMADIA_BASE_URL": self.url, "NOMADIA_TEST_API_KEY": "sandbox",
                           "NOMADIA_LOG": self.log, "NOMADIA_TIMEOUT": "5"})
        self.jobs, self.res = _sample()
        self.legacy_calls = 0

    def legacy(self):
        self.legacy_calls += 1
        return "RESULTAT_ANCIEN"

    def records(self):
        integration.shadow_join()
        if not os.path.exists(self.log):
            return []
        with open(self.log, encoding="utf-8") as f:
            return [json.loads(x) for x in f]

    def test_off_ne_fait_rien_de_nouveau(self):
        os.environ["NOMADIA_MODE"] = "off"
        self.assertEqual(integration.schedule(self.jobs, self.res, legacy=self.legacy), "RESULTAT_ANCIEN")
        self.assertEqual(self.records(), [])

    def test_shadow_renvoie_l_ancien_resultat_et_journalise(self):
        os.environ["NOMADIA_MODE"] = "shadow"
        self.assertEqual(integration.schedule(self.jobs, self.res, legacy=self.legacy), "RESULTAT_ANCIEN")
        rec = self.records()
        self.assertEqual(len(rec), 1)
        self.assertTrue(rec[0]["ok"], rec)
        self.assertEqual(rec[0]["kpis"]["jobs_submitted"], len(self.jobs))

    def test_shadow_panne_api_n_affecte_pas_l_appli(self):
        os.environ.update({"NOMADIA_MODE": "shadow", "NOMADIA_SANDBOX_FAIL": "engine_timeout"})
        self.assertEqual(integration.schedule(self.jobs, self.res, legacy=self.legacy), "RESULTAT_ANCIEN")
        rec = self.records()
        self.assertFalse(rec[0]["ok"])

    def test_on_renvoie_le_plan_nomadia(self):
        os.environ["NOMADIA_MODE"] = "on"
        out = integration.schedule(self.jobs, self.res, legacy=self.legacy)
        self.assertNotEqual(out, "RESULTAT_ANCIEN")
        self.assertEqual(self.legacy_calls, 0)

    def test_on_repli_sur_l_ancienne_logique_en_cas_de_panne(self):
        os.environ.update({"NOMADIA_MODE": "on", "NOMADIA_SANDBOX_FAIL": "engine_error"})
        self.assertEqual(integration.schedule(self.jobs, self.res, legacy=self.legacy), "RESULTAT_ANCIEN")
        self.assertTrue(any(r.get("fallback") for r in self.records()))

    def test_prod_refusee_sans_confirmation(self):
        os.environ.update({"NOMADIA_MODE": "on", "NOMADIA_ENV": "prod", "NOMADIA_PROD_API_KEY": "cle-prod"})
        before = len(self.srv.state.calls)
        self.assertEqual(integration.schedule(self.jobs, self.res, legacy=self.legacy), "RESULTAT_ANCIEN")
        self.assertEqual(len(self.srv.state.calls), before)

    def test_env_test_ne_lit_jamais_la_cle_de_prod(self):
        del os.environ["NOMADIA_TEST_API_KEY"]
        os.environ.update({"NOMADIA_MODE": "on", "NOMADIA_PROD_API_KEY": "cle-prod", "NOMADIA_CONFIRM_PROD": "yes"})
        before = len(self.srv.state.calls)
        self.assertEqual(integration.schedule(self.jobs, self.res, legacy=self.legacy), "RESULTAT_ANCIEN")
        self.assertEqual(len(self.srv.state.calls), before)

    def test_donnees_inexploitables_sont_ecartees_pas_devinees(self):
        os.environ["NOMADIA_MODE"] = "shadow"
        with open(os.path.join(HERE, "mapping.json"), encoding="utf-8") as f:
            jm = json.load(f)["job"]
        bad = json.loads(json.dumps(self.jobs[0]))
        _set(bad, jm["id"], "SANS_GPS")
        _set(bad, jm["latitude"], None)
        integration.schedule(self.jobs + [bad], self.res, legacy=self.legacy)
        rec = self.records()
        self.assertTrue(rec[0]["ok"], rec)
        self.assertEqual([x["id"] for x in rec[0]["skipped_inputs"]], ["SANS_GPS"])


if __name__ == "__main__":
    unittest.main()
