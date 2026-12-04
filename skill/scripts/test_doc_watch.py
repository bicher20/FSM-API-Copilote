#!/usr/bin/env python3
"""Tests de doc_watch.py sur des pages HTML factices (aucun réseau)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import doc_watch  # noqa: E402


def page(fields):
    body = ",".join(f'\\"{f}\\":{{\\"type\\":\\"string\\"}}' for f in fields)
    return f'<html><script id="__NEXT_DATA__">{{"props":{{{body}}}}}</script></html>'


class DocWatch(unittest.TestCase):
    def test_doc_identique_aucun_ecart(self):
        r = doc_watch.compare([page(sorted(doc_watch.known_fields()))])
        self.assertEqual(r, {"missing": [], "new": []})

    def test_champ_renomme_detecte(self):
        f = sorted(doc_watch.known_fields() - {"time_window"}) + ["service_window"]
        r = doc_watch.compare([page(f)])
        self.assertEqual(r["missing"], ["time_window"])
        self.assertEqual(r["new"], ["service_window"])

    def test_ignore_et_rendu(self):
        f = sorted(doc_watch.known_fields()) + ["readme_noise"]
        self.assertEqual(doc_watch.compare([page(f)], {"readme_noise"})["new"], [])
        txt = doc_watch.render({"missing": ["sla"], "new": []}, [("u", "HTTPError")], md=True)
        self.assertIn("inaccessibles", txt)
        self.assertIn("`sla`", txt)


if __name__ == "__main__":
    unittest.main()
