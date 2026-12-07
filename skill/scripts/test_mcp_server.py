#!/usr/bin/env python3
"""Tests du serveur MCP : protocole stdio complet (sous-processus) et outils contre la sandbox locale."""
import json
import os
import subprocess
import sys
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ["SANDBOX_QUIET"] = "1"
import mcp_server  # noqa: E402
import sandbox_server  # noqa: E402

EX = json.load(open(os.path.join(os.path.dirname(HERE), "examples", "01_minimal.json"), encoding="utf-8"))


def call(name, args):
    r = mcp_server.handle({"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": name, "arguments": args}})
    return r["result"]["structuredContent"] if "structuredContent" in r["result"] else r["result"]


class Protocol(unittest.TestCase):
    def test_stdio_initialize_list_call(self):
        msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18",
                 "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "nomadia_validate",
                                                                               "arguments": {"payload": EX}}},
                {"jsonrpc": "2.0", "id": 4, "method": "nope"}]
        env = {k: v for k, v in os.environ.items() if not k.startswith("NOMADIA_")}
        p = subprocess.run([sys.executable, os.path.join(HERE, "mcp_server.py")], input="\n".join(json.dumps(m) for m in msgs) + "\n",
                           capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=30)
        out = [json.loads(x) for x in p.stdout.splitlines()]
        self.assertEqual([o["id"] for o in out], [1, 2, 3, 4])  # la notification n'a pas de réponse
        self.assertEqual(out[0]["result"]["serverInfo"]["name"], "nomadia-scheduler")
        names = {t["name"] for t in out[1]["result"]["tools"]}
        self.assertIn("nomadia_schedule", names)
        self.assertTrue(out[2]["result"]["structuredContent"]["valid"])
        self.assertEqual(out[3]["error"]["code"], -32601)


class Version(unittest.TestCase):
    def test_versions_alignees(self):
        import re
        root = os.path.dirname(os.path.dirname(HERE))
        py = re.search(r'^version = "([^"]+)"', open(os.path.join(root, "pyproject.toml"), encoding="utf-8").read(), re.M).group(1)
        skill = re.search(r"^version: (\S+)", open(os.path.join(os.path.dirname(HERE), "SKILL.md"), encoding="utf-8").read(), re.M).group(1)
        self.assertEqual(mcp_server.SERVER["version"], py)
        self.assertTrue(py.startswith(skill), (py, skill))


class Tools(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = sandbox_server.make_server(0, credits=1000)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        os.environ["NOMADIA_BASE_URL"] = f"http://127.0.0.1:{cls.srv.server_address[1]}/api"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        for k in ("NOMADIA_BASE_URL", "NOMADIA_TEST_API_KEY"):
            os.environ.pop(k, None)

    def setUp(self):
        os.environ["NOMADIA_TEST_API_KEY"] = "sandbox"

    def test_schedule_essai_a_blanc_par_defaut(self):
        before = len(self.srv.state.calls)
        out = call("nomadia_schedule", {"payload": EX})
        self.assertFalse(out["called"])
        self.assertEqual(out["max_cost_credits"], 5 + 1 * 2)
        self.assertEqual(len(self.srv.state.calls), before)

    def test_schedule_confirme(self):
        out = call("nomadia_schedule", {"payload": EX, "confirm": True})
        self.assertTrue(out["ok"])
        self.assertEqual(out["summary"]["jobs_allocated"], 2)

    def test_schedule_payload_invalide_jamais_envoye(self):
        before = len(self.srv.state.calls)
        out = call("nomadia_schedule", {"payload": {**EX, "sla": 1}, "confirm": True})
        self.assertFalse(out["called"])
        self.assertEqual(len(self.srv.state.calls), before)

    def test_sans_cle(self):
        del os.environ["NOMADIA_TEST_API_KEY"]
        out = call("nomadia_schedule", {"payload": EX, "confirm": True})
        self.assertEqual(out["code"], "no_key")

    def test_geocode_et_autres_outils(self):
        self.assertTrue(call("nomadia_geocode", {"addresses": [{"city": "Paris"}]})["dry_run"])
        g = call("nomadia_geocode", {"addresses": [{"city": "Paris"}], "confirm": True})
        self.assertTrue(g["ok"])
        self.assertIn("usage", g)
        self.assertEqual(call("nomadia_fit_check", {"answers": {"stock": True}})["level"], "full_offer")
        self.assertIn("Job", call("nomadia_schema", {})["entities"])
        self.assertIn("time_window", call("nomadia_schema", {"entity": "job"})["schema"]["properties"])
        jobs = "id;latitude;longitude;duree_min;fenetre_debut;fenetre_fin\nJ1;48.87;2.29;30;2026-12-07 08:00;2026-12-07 16:00\n"
        res = "id;depart_latitude;depart_longitude;debut_shift;fin_shift\nR1;48.85;2.35;2026-12-07 08:00;2026-12-07 18:00\n"
        c = call("nomadia_csv_to_payload", {"jobs_csv": jobs, "resources_csv": res})
        self.assertTrue(c["ok"], c)
        self.assertEqual(c["payload"]["jobs"][0]["duration"], "PT30M")
        bad = call("nomadia_csv_to_payload", {"jobs_csv": "id\nJ1\n", "resources_csv": res})
        self.assertFalse(bad["ok"])


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    unittest.main()
