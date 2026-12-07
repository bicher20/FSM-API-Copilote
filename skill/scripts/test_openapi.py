#!/usr/bin/env python3
"""Cohérence OpenAPI/Postman <-> validateur, et fumée de la commande unique nomadia.py."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REF = os.path.join(os.path.dirname(HERE), "reference")
sys.path.insert(0, HERE)
import build_openapi  # noqa: E402
import validate_payload as vp  # noqa: E402

MAP = {"Job": "job", "TimeWindow": "time_window", "JobType": "job_type", "Resource": "resource",
       "ResourceType": "resource_type", "Location": "location", "Shift": "shift", "Break": "break",
       "ResourceUnavailability": "unavailability"}


class OpenApi(unittest.TestCase):
    def test_champs_et_requis_identiques_au_validateur(self):
        spec = build_openapi.openapi()["components"]["schemas"]
        for name, key in MAP.items():
            allowed, required = vp.SCHEMA[key]
            self.assertEqual(set(spec[name]["properties"]), set(allowed), name)
            self.assertEqual(set(spec[name].get("required", [])), set(required), name)
        root = spec["InputDataset"]
        self.assertEqual(set(root["properties"]), vp.ROOT_KEYS)
        self.assertEqual(set(root["required"]), set(vp.ROOT_REQUIRED))

    def test_refs_resolues_et_fichiers_a_jour(self):
        spec = build_openapi.openapi()
        txt = json.dumps(spec)
        import re
        for r in set(re.findall(r'#/components/schemas/(\w+)', txt)):
            self.assertIn(r, spec["components"]["schemas"], r)
        for fn, data in (("openapi-v1.json", spec), ("nomadia.postman_collection.json", build_openapi.postman())):
            with open(os.path.join(REF, fn), encoding="utf-8") as f:
                self.assertEqual(json.load(f), data, f"{fn} périmé : python scripts/build_openapi.py")

    def test_postman_sans_cle_en_clair(self):
        pm = build_openapi.postman()
        self.assertEqual([v["value"] for v in pm["variable"] if v["key"] == "api_key"], [""])

    def test_cli_demo_et_init(self):
        r = subprocess.run([sys.executable, os.path.join(HERE, "nomadia.py"), "demo"], capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("SIMULATEUR", r.stdout)
        with tempfile.TemporaryDirectory() as d:
            t = os.path.join(d, "p")
            r = subprocess.run([sys.executable, os.path.join(HERE, "nomadia.py"), "init", t], capture_output=True, text=True, encoding="utf-8", errors="replace")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(all(os.path.exists(os.path.join(t, f)) for f in ("jobs.csv", "resources.csv", ".env.example")))
            c = subprocess.run([sys.executable, os.path.join(HERE, "nomadia.py"), "convert", os.path.join(t, "jobs.csv"),
                                os.path.join(t, "resources.csv"), "-o", os.path.join(t, "payload.json"), "--demo"], capture_output=True, text=True, encoding="utf-8", errors="replace")
            self.assertEqual(c.returncode, 0, c.stdout + c.stderr)  # modèle = adresses : --demo, jamais d'appel réseau
            self.assertIn("FICTIVES", c.stderr)
            doc = subprocess.run([sys.executable, os.path.join(HERE, "nomadia.py"), "doctor", os.path.join(t, "payload.json")],
                                 capture_output=True, text=True, encoding="utf-8", errors="replace")
            self.assertEqual(doc.returncode, 0, doc.stdout[-800:])
        bad = subprocess.run([sys.executable, os.path.join(HERE, "nomadia.py"), "nope"], capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(bad.returncode, 2)


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    unittest.main()
