#!/usr/bin/env python3
"""Tests de `nomadia update` : version, nouveautés, doc changée, hors ligne, cache. Sans réseau (fetch simulé)."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_updates as cu  # noqa: E402
import doc_watch  # noqa: E402

CHANGELOG = """# Changelog du skill

## 9.1 — 2099-01-02 — Encore mieux
- x

## 9.0 — 2099-01-01 — Nouveau moteur
- y

## 1.0 — 2026-01-01 — Ancien
"""


def fake_web(pages):
    def fetch(url):
        if url not in pages:
            raise OSError("404")
        return pages[url]
    return fetch


class Update(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"XDG_CACHE_HOME": self.tmp.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_nouveautes_depuis_ma_version(self):
        self.assertEqual(cu.news_since(CHANGELOG, "2.11"), ["9.1 — 2099-01-02 — Encore mieux",
                                                            "9.0 — 2099-01-01 — Nouveau moteur"])
        self.assertTrue(cu.vtuple("2.10") > cu.vtuple("2.9"))  # 2.10 est plus récent que 2.9

    def test_mise_a_jour_disponible(self):
        web = fake_web({cu.RAW + "SKILL.md": "---\nname: nomadia\nversion: 9.1\n---\n", cu.RAW + "CHANGELOG.md": CHANGELOG})
        r = cu.check(force=True, fetch=web)
        self.assertEqual(r["latest"], "9.1")
        self.assertEqual(len(r["news"]), 2)
        txt = "\n".join(cu.lines(r))
        self.assertIn("Mise à jour du skill disponible", txt)
        self.assertIn("pip install -U", txt)

    def test_a_jour_et_quiet_muet(self):
        mine = cu.local_version()
        web = fake_web({cu.RAW + "SKILL.md": f"version: {mine}\n"})
        with mock.patch.object(cu, "doc_changes", return_value=[]):
            r = cu.check(force=True, fetch=web)
        self.assertEqual(cu.lines(r, quiet=True), [])
        self.assertIn("à jour", cu.lines(r)[0])

    def test_hors_ligne_sans_erreur(self):
        r = cu.check(force=True, fetch=fake_web({}))
        self.assertFalse(r["online"])
        self.assertEqual(cu.lines(r, quiet=True), [])
        self.assertIn("hors ligne", cu.lines(r)[0])

    def test_cache_24h(self):
        mine = cu.local_version()
        calls = []

        def web(url):
            calls.append(url)
            return f"version: {mine}\n"
        with mock.patch.object(cu, "doc_changes", return_value=[]):
            cu.check(force=True, fetch=web, now=1000)
            n = len(calls)
            r = cu.check(fetch=web, now=1000 + 3600)
        self.assertTrue(r.get("cached"))
        self.assertEqual(len(calls), n)  # pas de nouvel appel réseau dans les 24 h

    def test_doc_changee_depuis_la_version(self):
        base = "https://scheduler-json-api.readme.io/reference/"
        snap = {"pages": {base + "a.md": doc_watch.digest(doc_watch.normalize("ancien texte"))}}
        d = os.path.join(self.tmp.name, "skill")
        os.makedirs(os.path.join(d, "reference"))
        with open(os.path.join(d, "reference", "doc-snapshot.json"), "w") as f:
            json.dump(snap, f)
        web = fake_web({base + "a.md": "nouveau texte", doc_watch.LLMS_TXT: f"- [A]({base}a.md)\n- [B]({base}b.md)",
                        base + "b.md": "page ajoutée"})
        with mock.patch.object(cu, "SKILL_DIR", d):
            changed = cu.doc_changes(web)
        self.assertEqual(changed, [base + "a.md", base + "b.md (nouvelle page)"])



class Evals(unittest.TestCase):
    """Les évaluations du skill (skill/evals/evals.json) restent bien formées : au moins 3 scénarios."""

    def test_format(self):
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "evals", "evals.json")
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        self.assertEqual(d["skill_name"], "nomadia")
        self.assertGreaterEqual(len(d["evals"]), 3)
        ids = [e["id"] for e in d["evals"]]
        self.assertEqual(len(ids), len(set(ids)))
        for e in d["evals"]:
            self.assertTrue(e["prompt"].strip() and e["expected_output"].strip())
            self.assertGreaterEqual(len(e["expectations"]), 3, e["name"])
        t = d["trigger_evals"]
        self.assertTrue(t["should_trigger"] and t["should_not_trigger"])

if __name__ == "__main__":
    unittest.main()
