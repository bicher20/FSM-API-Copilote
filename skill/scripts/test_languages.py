#!/usr/bin/env python3
"""Tests du registre des langages : fichiers présents, alias, snippet CLI, estimation, outil MCP."""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import estimate_integration as est  # noqa: E402
import languages as L  # noqa: E402
import mcp_server  # noqa: E402
import scan_codebase  # noqa: E402


class Languages(unittest.TestCase):
    def test_fichiers_et_contrat(self):
        for k in L.LANGS:
            for p in L.snippet_paths(k):
                self.assertTrue(os.path.exists(p), p)
            src = open(L.snippet_paths(k)[0], encoding="utf-8").read()
            self.assertIn("scheduler-api-test.nomadia-app.com", src, k)   # environnement de test par défaut
            self.assertIn("NOMADIA_TEST_API_KEY", src, k)
            self.assertNotIn("scheduler-api.nomadia-app.com", src, k)    # jamais l'adresse de production

    def test_alias(self):
        self.assertEqual(L.normalize("Kotlin"), "java")
        self.assertEqual(L.normalize("C#"), "csharp")
        self.assertEqual(L.normalize("ts"), "typescript")
        self.assertIsNone(L.normalize("cobol"))

    def test_detection_et_estimation_java(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "Planning.java"), "w", encoding="utf-8") as f:
                f.write("public class Intervention { private String id; }\nclass P { void dispatch() {} }\n")
            rep = scan_codebase.scan(d)
            self.assertEqual(L.recommend_for_report(rep), "java")
            rep["mapping_draft"], rep["to_confirm"] = scan_codebase.draft_mapping(rep)
            e = est.estimate(rep, {})
        self.assertTrue(any("client Java vérifié" in l for l, _, _ in e["lines"]))

    def test_cli_snippet_copie(self):
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run([sys.executable, os.path.join(HERE, "nomadia.py"), "snippet", "--lang", "php", "--out", d],
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(os.path.exists(os.path.join(d, "nomadia.php")))
            self.assertIn("Laravel", r.stdout)

    def test_outil_mcp(self):
        out = mcp_server.t_snippet({"language": "C#"})
        self.assertEqual(out["language"], "csharp")
        self.assertIn("csharp/NomadiaClient.cs", out["files"])
        self.assertIn("error", mcp_server.t_snippet({"language": "cobol"}))


if __name__ == "__main__":
    unittest.main()
