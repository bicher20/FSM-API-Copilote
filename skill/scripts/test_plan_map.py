#!/usr/bin/env python3
"""Tests de plan_map.py : données de la carte, retards, non planifiés, mention simulateur, échappement HTML."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan_map  # noqa: E402

EX = json.load(open(os.path.join(os.path.dirname(HERE), "examples", "01_minimal.json"), encoding="utf-8"))


class PlanMap(unittest.TestCase):
    def test_demo_complete(self):
        resp = plan_map.demo_response(EX)
        d = plan_map.build_data(EX, resp)
        self.assertEqual(sum(len(r["stops"]) for r in d["routes"]), resp["summary"]["jobs_allocated"])
        self.assertIsNotNone(d["routes"][0]["depot"])  # dépôt hérité du resource type
        html = plan_map.render(EX, resp)
        self.assertIn("SIMULATEUR", html)
        self.assertIn("leaflet", html)

    def test_retard_non_planifie_et_echappement(self):
        p = json.loads(json.dumps(EX))
        p["jobs"][0]["id"] = "</script><b>x"
        resp = {"summary": {"jobs_allocated": 1, "jobs_submitted": 2}, "usage": {"plan": "partner", "credits_consumed": 6},
                "routes": [{"resource_id": "RES-1", "summary": {"jobs": 1}, "steps": [
                    {"type": "visit", "job_id": p["jobs"][1]["id"], "location_id": p["jobs"][1]["location_id"],
                     "start": "2026-12-31T23:00:00+01:00", "end": "2026-12-31T23:30:00+01:00"}]}],
                "unallocated_job_reasons": [{"job_id": "</script><b>x", "unallocated_reason": "NoPossibleResources"}]}
        d = plan_map.build_data(p, resp)
        self.assertTrue(d["routes"][0]["stops"][0]["late"])
        self.assertIn("compétences", d["unalloc"][0]["why"])
        html = plan_map.render(p, resp)
        self.assertNotIn("</script><b>", html)
        self.assertIn("6 crédits", html)


class DemoSite(unittest.TestCase):
    def test_site_sandbox(self):
        import tempfile
        import build_demo_site
        with tempfile.TemporaryDirectory() as d:
            build_demo_site.build(d, sandbox=True)
            idx = open(os.path.join(d, "index.html"), encoding="utf-8").read()
            self.assertIn("SIMULATEUR", idx)  # jamais présenté comme un plan réel
            for name, _t, _s in build_demo_site.SECTORS:
                self.assertIn(f'href="{name}.html"', idx)
                self.assertTrue(os.path.getsize(os.path.join(d, name + ".html")) > 1000)


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    unittest.main()
