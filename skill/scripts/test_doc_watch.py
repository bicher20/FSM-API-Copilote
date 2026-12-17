#!/usr/bin/env python3
"""Tests de doc_watch.py sur des pages readme.io factices (aucun réseau)."""
import copy
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_openapi  # noqa: E402
import doc_watch  # noqa: E402


def official_like():
    """Notre spec, renommée comme l'officielle (préfixe JSON sur les entités)."""
    spec = copy.deepcopy(build_openapi.openapi())
    sch = spec["components"]["schemas"]
    for n in ("Job", "TimeWindow", "JobType", "Resource", "ResourceType", "Location", "Shift", "Break",
              "ResourceUnavailability", "Route", "RouteStep", "RouteSummary", "ScheduleSummary",
              "UnallocatedJobReason", "GeocodeAddress", "GeocodeResult"):
        sch["JSON" + n] = sch.pop(n)
    return spec


def page(spec):
    return "# Schedule\n\nTexte.\n\n```json\n" + json.dumps(spec) + "\n```\n"


class DocWatch(unittest.TestCase):
    def test_extraction_et_aucun_ecart(self):
        spec = doc_watch.extract_openapi(page(official_like()))
        self.assertEqual(doc_watch.compare([spec]), [])

    def test_champ_ajoute_supprime_obligatoire_enum_chemin(self):
        spec = official_like()
        job = spec["components"]["schemas"]["JSONJob"]
        job["properties"]["service_window"] = {"type": "object"}
        del job["properties"]["split_allowed"]
        job["required"].append("priority")
        spec["components"]["schemas"]["OptimizationGoal"]["enum"].append("minimize_cost")
        spec["paths"]["/v2/schedule"] = spec["paths"].pop("/v1/schedule")
        d = " | ".join(doc_watch.compare([spec]))
        for needle in ("NOUVEAUX champs dans la doc : service_window", "ABSENTS de la doc : split_allowed",
                       "obligatoires", "minimize_cost", "/v2/schedule"):
            self.assertIn(needle, d)

    def test_type_change_detecte(self):
        spec = official_like()
        spec["components"]["schemas"]["JSONScheduleSummary"]["properties"]["travel_time"] = {"type": "integer"}
        d = " | ".join(doc_watch.compare([spec]))
        self.assertIn("JSONScheduleSummary.travel_time", d)

    def test_rendu(self):
        self.assertIn("Aucun écart", doc_watch.render([], []))
        txt = doc_watch.render(["x"], [("u", "HTTPError")], md=True)
        self.assertIn("inaccessibles", txt)



class ToutesLesPages(unittest.TestCase):
    """Pages de la doc : découverte via llms.txt, page nouvelle / modifiée / supprimée, check-list."""

    def test_decouverte_llms(self):
        txt = ("- [Quick start](https://scheduler-json-api.readme.io/reference/quick-start.md): début\n"
               "- [Schedule](https://scheduler-json-api.readme.io/reference/post_schedule.md)\n")
        self.assertEqual(doc_watch.discover_pages(txt), [
            "https://scheduler-json-api.readme.io/reference/quick-start.md",
            "https://scheduler-json-api.readme.io/reference/post_schedule.md"])

    def test_normalisation_ignore_horodatage(self):
        a = doc_watch.normalize("Titre  \r\nupdatedAt: 2026-12-03\ntexte\n")
        b = doc_watch.normalize("Titre\nupdatedAt: 2026-12-17\ntexte")
        self.assertEqual(a, b)

    def test_nouvelle_modifiee_supprimee_et_checklist(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            snap, hashes = os.path.join(d, "current"), os.path.join(d, "h.json")
            base = "https://scheduler-json-api.readme.io/reference/"
            doc_watch.write_snapshot({base + "a.md": "La limite est de 50 ressources.\n",
                                      base + "old.md": "x\n"}, snap, hashes)
            pages = {base + "a.md": "La limite est de 100 ressources. Nouveau champ max_travel_time, code 429.\n",
                     base + "b.md": "nouvelle\n"}
            new, changed, removed = doc_watch.page_changes(pages, snap)
            self.assertEqual(new, [base + "b.md"])
            self.assertEqual([u for u, _ in changed], [base + "a.md"])
            self.assertEqual(removed, ["old"])
            terms = doc_watch.changed_terms([], changed)
            self.assertIn("max_travel_time", terms)
            self.assertIn("429", terms)
            imp = doc_watch.impact(["late_start", "zzz_inexistant"])
            self.assertTrue(imp["late_start"])            # le skill en parle
            self.assertEqual(imp["zzz_inexistant"], [])  # signalé « pas mentionné dans le skill »
            txt = "\n".join(doc_watch.render_pages(new, changed, removed, imp))
            self.assertIn("Page modifiée", txt)
            self.assertIn("pas mentionné", txt)
            with open(hashes, encoding="utf-8") as f:
                self.assertIn(base + "a.md", json.load(f)["pages"])

if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    unittest.main()
