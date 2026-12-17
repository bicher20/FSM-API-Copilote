#!/usr/bin/env python3
"""Expérience développeur de la ligne de commande : chaque `nomadia <commande> --help` répond (code 0, sans
attendre l'entrée standard) et une erreur d'utilisation (fichier absent, JSON cassé, dossier au lieu d'un
fichier…) donne un message clair d'une ligne, jamais une trace Python."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _cli  # noqa: E402
import nomadia  # noqa: E402

ENV = {**os.environ, "PYTHONIOENCODING": "utf-8", "NOMADIA_TEST_API_KEY": ""}


def cli(*args, timeout=60):
    return subprocess.run([sys.executable, os.path.join(HERE, "nomadia.py"), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=timeout, env=ENV)


class Aide(unittest.TestCase):
    def test_toutes_les_commandes_ont_une_aide(self):
        for cmd in [*nomadia.COMMANDS, "demo", "init", "snippet"]:
            with self.subTest(cmd=cmd):
                r = cli(cmd, "--help", timeout=30)
                self.assertEqual(r.returncode, 0, f"{cmd} --help : {(r.stdout + r.stderr)[-300:]}")
                self.assertTrue((r.stdout + r.stderr).strip(), f"{cmd} --help n'affiche rien")
                self.assertNotIn("Traceback", r.stdout + r.stderr)


class ErreursClaires(unittest.TestCase):
    def test_messages(self):
        self.assertIn("introuvable", _cli.friendly(FileNotFoundError(2, "x", "a.json")))
        try:
            json.loads('{"jobs":')
        except json.JSONDecodeError as e:
            self.assertIn("JSON invalide", _cli.friendly(e))
        self.assertIsNone(_cli.friendly(ZeroDivisionError()))  # un vrai bug garde sa trace

    def test_pas_de_trace_sur_mauvaise_entree(self):
        with tempfile.TemporaryDirectory() as d:
            broken = os.path.join(d, "casse.json")
            with open(broken, "w") as f:
                f.write('{"jobs":')
            for cmd in ("validate", "doctor", "recommend", "migrate", "map", "kpi", "split"):
                for arg in (os.path.join(d, "absent.json"), broken, d):
                    with self.subTest(cmd=cmd, arg=os.path.basename(arg)):
                        r = cli(cmd, arg)
                        self.assertNotIn("Traceback", r.stdout + r.stderr, f"{cmd} {arg}")
                        self.assertNotEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
