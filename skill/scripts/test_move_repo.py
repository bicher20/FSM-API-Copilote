#!/usr/bin/env python3
"""Tests de move_repo.py : réécriture des adresses du dépôt et du site après un transfert."""
import io
import os
import sys
import tempfile
import unittest
import unittest.mock
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import move_repo  # noqa: E402


class MoveRepo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        with open(os.path.join(self.root, "README.md"), "w", encoding="utf-8") as f:
            f.write("Démo : https://bicher20.github.io/FSM-API-Copilote/ et https://bicher20.github.io/FSM-API-Copilote\n"
                    "pip install git+https://github.com/bicher20/FSM-API-Copilote\n"
                    "Badge : https://github.com/bicher20/fsm-api-copilote/actions\n")
        os.makedirs(os.path.join(self.root, ".git"))
        with open(os.path.join(self.root, ".git", "config"), "w", encoding="utf-8") as f:
            f.write("url = https://github.com/bicher20/FSM-API-Copilote\n")
        with open(os.path.join(self.root, "image.png"), "wb") as f:
            f.write(b"\x89PNG bicher20/FSM-API-Copilote")

    def tearDown(self):
        self.tmp.cleanup()

    def run_tool(self, *args):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = move_repo.main(["--root", self.root, *args])
        return rc, buf.getvalue()

    def test_apercu_sans_ecriture(self):
        rc, out = self.run_tool("--to", "nomadia/FSM-API-Copilote")
        self.assertEqual(rc, 0)
        self.assertIn("README.md", out)
        self.assertIn("bicher20", open(os.path.join(self.root, "README.md"), encoding="utf-8").read())

    def test_ecriture(self):
        self.run_tool("--to", "nomadia/FSM-API-Copilote", "--site", "https://demo-api.nomadia.com", "--apply")
        txt = open(os.path.join(self.root, "README.md"), encoding="utf-8").read()
        self.assertNotIn("bicher20", txt.lower())
        self.assertIn("https://demo-api.nomadia.com/ et https://demo-api.nomadia.com\n", txt)
        self.assertIn("git+https://github.com/nomadia/FSM-API-Copilote", txt)
        self.assertIn("github.com/nomadia/FSM-API-Copilote/actions", txt)  # casse différente aussi remplacée
        self.assertIn("bicher20", open(os.path.join(self.root, ".git", "config"), encoding="utf-8").read())  # .git intact

    def test_site_par_defaut(self):
        self.assertEqual(move_repo.default_site("Nomadia/FSM-API-Copilote"), "https://nomadia.github.io/FSM-API-Copilote/")

    def test_forme_invalide(self):
        with self.assertRaises(SystemExit), redirect_stdout(io.StringIO()), unittest.mock.patch("sys.stderr", io.StringIO()):
            move_repo.main(["--root", self.root, "--to", "pas-un-depot"])


if __name__ == "__main__":
    import unittest.mock  # noqa: F401
    unittest.main()
