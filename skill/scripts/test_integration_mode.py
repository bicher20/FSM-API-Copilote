#!/usr/bin/env python3
"""Tests du mode intégration : scanner, générateur (refus d'écraser, mapping incomplet), adaptateurs générés
(Python ; Node si disponible) contre la sandbox locale, sandbox elle-même."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ["SANDBOX_QUIET"] = "1"
import sandbox_server  # noqa: E402
import scan_codebase  # noqa: E402

MODELS = '''from dataclasses import dataclass
from typing import List

@dataclass
class Intervention:
    id: int
    adresse_lat: float
    adresse_lng: float
    duree_minutes: int
    date_rdv_debut: str
    date_rdv_fin: str
    competences: List[str]
    urgence: int

@dataclass
class Technicien:
    id: int
    depot_lat: float
    depot_lng: float
    debut_service: str
    fin_service: str
    competences: List[str]
'''


def run(*args, cwd=None):
    return subprocess.run([sys.executable, "-I", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")


class ModeIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(cls.tmp, "app"))
        with open(os.path.join(cls.tmp, "app", "models.py"), "w", encoding="utf-8") as f:
            f.write(MODELS)
        with open(os.path.join(cls.tmp, "app", "planning.py"), "w", encoding="utf-8") as f:
            f.write("def planifier_tournee(interventions, techniciens):\n    return {}\n")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def completed_mapping(self):
        r = run(os.path.join(HERE, "scan_codebase.py"), self.tmp, "--mapping", os.path.join(self.tmp, "m.json"))
        self.assertEqual(r.returncode, 0, r.stderr)
        m = json.load(open(os.path.join(self.tmp, "m.json"), encoding="utf-8"))
        m["timezone_offset"], m["job"]["duration_unit"] = "+01:00", "minutes"
        m["job"]["priority"] = {"field": "urgence", "values": {"1": "low", "2": "normal", "3": "high"}}
        p = os.path.join(self.tmp, "m_ok.json")
        json.dump(m, open(p, "w", encoding="utf-8"))
        return m, p

    def test_scan_trouve_modeles_et_point_d_insertion(self):
        rep = scan_codebase.scan(self.tmp)
        names = {m["name"]: m["entity_guess"] for m in rep["models"]}
        self.assertEqual(names.get("Intervention"), "Job")
        self.assertEqual(names.get("Technicien"), "Resource")
        self.assertTrue(any("planning.py" in h["file"] for h in rep["scheduling_hotspots"]))

    def test_brouillon_mapping_complet_sur_cas_clair(self):
        rep = scan_codebase.scan(self.tmp)
        m, todo = scan_codebase.draft_mapping(rep)
        self.assertEqual(m["job"]["latitude"], "adresse_lat")
        self.assertEqual(m["job"]["longitude"], "adresse_lng")
        self.assertEqual(m["job"]["duration"], "duree_minutes")
        self.assertEqual(m["resource"]["shift_start"], "debut_service")
        self.assertTrue(any("duration_unit" in t for t in todo))  # l'unité n'est JAMAIS devinée

    def test_generateur_refuse_un_mapping_a_confirmer(self):
        run(os.path.join(HERE, "scan_codebase.py"), self.tmp, "--mapping", os.path.join(self.tmp, "m.json"))
        r = run(os.path.join(HERE, "generate_adapter.py"), "--mapping", os.path.join(self.tmp, "m.json"),
                "--out", os.path.join(self.tmp, "x_integration"))
        self.assertEqual(r.returncode, 1)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "x_integration")))

    def test_generateur_n_ecrase_rien_d_existant(self):
        _, p = self.completed_mapping()
        target = os.path.join(self.tmp, "existant")
        os.makedirs(target)
        open(os.path.join(target, "important.txt"), "w", encoding="utf-8").write("garder")
        r = run(os.path.join(HERE, "generate_adapter.py"), "--mapping", p, "--out", target, "--force")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(open(os.path.join(target, "important.txt"), encoding="utf-8").read(), "garder")

    def test_adaptateur_python_genere_passe_ses_tests(self):
        _, p = self.completed_mapping()
        out = os.path.join(self.tmp, "nomadia_integration")
        r = run(os.path.join(HERE, "generate_adapter.py"), "--mapping", p, "--out", out)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        t = subprocess.run([sys.executable, "-m", "unittest", "nomadia_integration.test_integration"],
                           cwd=self.tmp, capture_output=True, text=True, encoding="utf-8", errors="replace")  # sans -I : le paquet est dans cwd
        self.assertEqual(t.returncode, 0, t.stderr[-2000:])
        # régénération : adapters.py modifié à la main est préservé
        open(os.path.join(out, "adapters.py"), "a", encoding="utf-8").write("\n# ADAPTATION MANUELLE\n")
        run(os.path.join(HERE, "generate_adapter.py"), "--mapping", p, "--out", out, "--force")
        self.assertIn("ADAPTATION MANUELLE", open(os.path.join(out, "adapters.py"), encoding="utf-8").read())

    @unittest.skipUnless(shutil.which("node"), "node absent")
    def test_adaptateur_node_genere_passe_ses_tests(self):
        _, p = self.completed_mapping()
        d = os.path.join(self.tmp, "nodeout")
        os.makedirs(d)
        r = run(os.path.join(HERE, "generate_adapter.py"), "--mapping", p, "--out",
                os.path.join(d, "nomadia_integration.js"), "--lang", "node")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        t = subprocess.run(["node", "--test", "nomadia_integration.test.js"], cwd=d, capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(t.returncode, 0, t.stdout[-2000:] + t.stderr[-1000:])

    def test_pseudonymisation_des_ids_python_et_node(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "tpl_mapper", os.path.join(os.path.dirname(HERE), "templates", "integration-python", "mapper.py"))
        mp = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mp)
        m, p = self.completed_mapping()
        m["pseudonymize_ids"] = True
        jobs = [{"id": "CLIENT-DUPONT-42", "adresse_lat": 48.85, "adresse_lng": 2.35, "duree_minutes": 30,
                 "date_rdv_debut": "2026-12-07T08:00:00", "date_rdv_fin": "2026-12-07T12:00:00", "competences": [],
                 "urgence": 2}]
        res = [{"id": "TECH-MARTIN", "depot_lat": 48.8, "depot_lng": 2.3, "debut_service": "2026-12-07T08:00:00",
                "fin_service": "2026-12-07T17:00:00", "competences": []}]
        payload, skipped, rev = mp.build_payload(jobs, res, m)
        txt = json.dumps(payload)
        self.assertNotIn("DUPONT", txt)
        self.assertNotIn("MARTIN", txt)
        resp = {"routes": [{"resource_id": "R1", "steps": [{"type": "visit", "job_id": "J1", "start": "a", "end": "b"}]}],
                "unallocated_job_reasons": [], "summary": {}, "usage": {}}
        plan = mp.parse_plan(resp, rev)
        self.assertEqual(plan["assignments"][0], {"job_id": "CLIENT-DUPONT-42", "resource_id": "TECH-MARTIN",
                                                  "start": "a", "end": "b"})
        if shutil.which("node"):
            d = os.path.join(self.tmp, "pseudo_node")
            os.makedirs(d, exist_ok=True)
            run(os.path.join(HERE, "generate_adapter.py"), "--mapping", p, "--out", os.path.join(d, "ni.js"), "--lang", "node")
            js = ("const n=require('./ni.js');const m=Object.assign({},n.MAPPING,{pseudonymize_ids:true});"
                  f"const r=n.buildPayload({json.dumps(jobs)},{json.dumps(res)},m);"
                  "const p=n.parsePlan({routes:[{resource_id:'R1',steps:[{type:'visit',job_id:'J1',start:'a',end:'b'}]}]},r.reverse);"
                  "console.log(JSON.stringify({payload:r.payload,a:p.assignments[0]}));")
            out = subprocess.run(["node", "-e", js], cwd=d, capture_output=True, text=True, encoding="utf-8", errors="replace")
            self.assertEqual(out.returncode, 0, out.stderr)
            o = json.loads(out.stdout)
            self.assertNotIn("DUPONT", json.dumps(o["payload"]))
            self.assertEqual(o["a"]["job_id"], "CLIENT-DUPONT-42")
            self.assertEqual(o["a"]["resource_id"], "TECH-MARTIN")

    def test_sandbox_formes_de_reponse_et_erreurs(self):
        srv = sandbox_server.make_server(0, credits=100)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}/api"
        payload = json.load(open(os.path.join(os.path.dirname(HERE), "examples", "01_minimal.json"), encoding="utf-8"))

        def post(path, body, key="k", extra=None):
            req = urllib.request.Request(base + path, data=json.dumps(body).encode(), method="POST",
                                         headers={"x-api-key": key, **(extra or {})})
            try:
                with urllib.request.urlopen(req) as r:
                    return r.status, json.loads(r.read())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read())
        try:
            s, d = post("/v1/schedule", payload)
            self.assertEqual(s, 200)
            self.assertEqual(set(d), {"summary", "routes", "unallocated_job_reasons", "usage"})
            self.assertEqual(d["usage"]["credits_consumed"], 5 + 1 * d["summary"]["jobs_allocated"])
            self.assertEqual(post("/v1/schedule", payload, key="revoked")[1]["code"], "invalid_api_key")
            self.assertEqual(post("/v1/schedule", {**payload, "sla": 1})[1]["code"], "invalid_request")
            self.assertEqual(post("/v1/schedule", payload, extra={"x-sandbox-fail": "engine_timeout"})[0], 504)
            s, g = post("/v1/geocode", {"addresses": [{"city": "Paris"}] * 11})
            self.assertEqual((s, len(g["results"])), (200, 11))
            self.assertEqual(srv.state.calls[-1], ("geocode", 2))  # 1 crédit par lot de 10
        finally:
            srv.shutdown()


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    unittest.main(verbosity=1)
