#!/usr/bin/env python3
"""Tests de plan_map.py (modèle du visualiseur, page) et du site de démo : retards, non planifiés, plusieurs jours,
couleurs par agence, mention simulateur, échappement, cache des grands plans."""
import html
import json
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan_map  # noqa: E402

ROOT = os.path.dirname(HERE)
EX = json.load(open(os.path.join(ROOT, "examples", "01_minimal.json"), encoding="utf-8"))


def boot_data(page):
    m = re.search(r"window\.NOMADIA_PLAN=(.*?);</script>", page, re.S)
    return json.loads(m.group(1))


class ViewModel(unittest.TestCase):
    def test_demo_complete(self):
        resp = plan_map.demo_response(EX)
        d = plan_map.viewmodel(EX, resp)
        visits = sum(1 for r in d["resources"] for s in r["steps"] if s[0] == "v")
        self.assertEqual(visits, resp["summary"]["jobs_allocated"])
        self.assertEqual(d["kpis"]["allocated"], resp["summary"]["jobs_allocated"])
        self.assertIsNotNone(d["resources"][0]["depot"])  # dépôt hérité du resource type
        self.assertEqual(d["meta"]["source"], "sandbox")  # jamais présenté comme un plan réel
        self.assertEqual(d["meta"]["payload_hash"], plan_map.payload_hash(EX))

    def test_retard_non_planifie_et_echappement(self):
        p = json.loads(json.dumps(EX))
        p["jobs"][0]["id"] = "</script><b>x"
        resp = {"summary": {"jobs_allocated": 1, "jobs_submitted": 2, "work_time": "PT30M", "travel_time": "PT0S",
                            "distance_in_metres": 0.0}, "usage": {"plan": "partner", "credits_consumed": 6},
                "routes": [{"resource_id": "RES-1", "summary": {"jobs": 1}, "steps": [
                    {"type": "visit", "job_id": p["jobs"][1]["id"], "location_id": p["jobs"][1]["location_id"],
                     "start": "2026-12-31T23:00:00+01:00", "end": "2026-12-31T23:30:00+01:00"}]}],
                "unallocated_job_reasons": [{"job_id": "</script><b>x", "unallocated_reason": "NoPossibleResources"}]}
        d = plan_map.viewmodel(p, resp)
        v = [s for s in d["resources"][0]["steps"] if s[0] == "v"][0]
        self.assertEqual(v[5], 1)  # arrivée en retard
        self.assertEqual(d["kpis"]["late"], 1)
        self.assertIn("compétences", d["unallocated"][0]["reason"])
        self.assertEqual(d["kpis"]["credits"], 6)
        self.assertEqual(d["meta"]["source"], "api")
        page = plan_map.render(p, resp)
        self.assertNotIn("</script><b>", page)
        self.assertEqual(boot_data(page)["unallocated"][0]["job"], "</script><b>x")  # intact une fois relu

    def test_grand_volume_plusieurs_jours_et_agences(self):
        p = json.load(open(os.path.join(ROOT, "examples", "volumetrie", "maintenance_grand_ouest.json"), encoding="utf-8"))
        d = plan_map.viewmodel(p, plan_map.demo_response(p))
        self.assertEqual(d["color_by"], "group")
        self.assertEqual([g["label"] for g in d["groups"]], ["Nantes", "Rennes", "Angers", "Le Mans"])
        self.assertEqual(len(d["days"]), 2)
        self.assertEqual(d["meta"]["volumetry"], {"resources": 48, "jobs": 420, "days": 2})
        self.assertEqual(d["kpis"]["allocated"] + len(d["unallocated"]), 420)
        self.assertLess(len(json.dumps(d)), 400_000)  # reste léger pour le navigateur

    def test_page_autonome_et_page_du_site(self):
        resp = plan_map.demo_response(EX)
        alone = plan_map.render(EX, resp, "Titre <test>")
        self.assertIn("Titre &lt;test&gt;", alone)
        self.assertIn("leaflet", alone)
        self.assertNotIn("{{", alone)
        self.assertIn("function where(", alone)  # visualiseur en ligne
        site = plan_map.page("T", data_url="data/x.json", assets_prefix="assets/", back_href="./")
        self.assertIn('window.NOMADIA_PLAN_URL="data/x.json"', site)
        self.assertRegex(site, r'href="assets/viewer\.css\?v=[0-9a-f]{10}"')
        self.assertIn("Tous les exemples", site)
        self.assertIn('<html lang="fr">', site)
        self.assertNotIn('rel="alternate"', site)

    def test_page_anglaise(self):
        en = plan_map.page("T", data_url="../data/x.json", assets_prefix="../assets/", back_href="./", lang="en",
                           alt_href="../x.html")
        self.assertIn('<html lang="en">', en)
        self.assertIn("All examples", en)
        self.assertIn('data-alt="../x.html" data-alt-lang="fr"', en)
        self.assertIn('<link rel="alternate" hreflang="fr" href="../x.html">', en)
        self.assertNotIn("{{", en)
        alone = plan_map.render(EX, plan_map.demo_response(EX), lang="en")
        self.assertIn('<html lang="en">', alone)
        self.assertEqual(boot_data(alone)["meta"]["title"], "Nomadia route plan")

    def test_codes_pour_la_traduction(self):
        p = json.load(open(os.path.join(ROOT, "examples", "volumetrie", "maintenance_grand_ouest.json"), encoding="utf-8"))
        d = plan_map.viewmodel(p, plan_map.demo_response(p))
        self.assertEqual(d["meta"]["goal_code"], p.get("optimization_goal", "minimize_travel"))
        for day in d["days"]:
            self.assertRegex(day["date"], r"^\d{4}-\d{2}-\d{2}$")
            self.assertTrue(day["label"].endswith(day["date"][8:10] + "/" + day["date"][5:7]))

    def test_dictionnaire_du_visualiseur(self):
        """Les blocs fr et en de viewer.js ont exactement les mêmes clés, et chaque data-i18n de viewer.html existe."""
        js = open(os.path.join(plan_map.VIEWER, "viewer.js"), encoding="utf-8").read()
        fr = js[js.index("/* i18n:fr */"):js.index("/* i18n:en */")]
        en = js[js.index("/* i18n:en */"):js.index("/* i18n:end */")]
        keys = lambda b: set(re.findall(r"(?:^      |, )([a-z_]+): ", b, re.M)) - set(plan_map.GOALS)  # noqa: E731
        self.assertEqual(keys(fr), keys(en))
        self.assertGreater(len(keys(en)), 60)
        tpl = open(os.path.join(plan_map.VIEWER, "viewer.html"), encoding="utf-8").read()
        for k in re.findall(r'data-i18n(?:-aria)?="([a-z_]+)"', tpl):
            self.assertIn(k, keys(en))
        for code in plan_map.REASONS:
            self.assertIn(code + ":", en)
        for code in plan_map.GOALS:
            self.assertIn(code + ":", en)


class DemoSite(unittest.TestCase):
    def test_site_sandbox(self):
        import build_demo_site
        with tempfile.TemporaryDirectory() as d:
            build_demo_site.build(d, sandbox=True)
            idx = open(os.path.join(d, "index.html"), encoding="utf-8").read()
            self.assertIn("SIMULATEUR", idx)
            self.assertNotIn("{{", idx)
            for name, *_ in build_demo_site.VOLUME + build_demo_site.METIERS + build_demo_site.SECTORS:
                self.assertIn(f'href="{name}.html"', idx)
                vm = json.load(open(os.path.join(d, "data", name + ".json"), encoding="utf-8"))
                self.assertEqual(vm["meta"]["source"], "sandbox")
                self.assertTrue(os.path.exists(os.path.join(d, name + ".html")))
            self.assertTrue(os.path.exists(os.path.join(d, "assets", "viewer.js")))
            # site anglais : même données, mêmes assets, une page d'accueil et une page de plan par exemple
            en = open(os.path.join(d, "en", "index.html"), encoding="utf-8").read()
            self.assertNotIn("{{", en)
            self.assertIn('<html lang="en">', en)
            self.assertIn("SIMULATOR", en)
            self.assertIn("Frequently asked questions", en)
            self.assertNotIn("Questions fréquentes", en)
            self.assertIn('href="../"', en)  # retour au français
            self.assertIn('href="en/"', idx)  # et vers l'anglais
            for name, *_ in build_demo_site.VOLUME + build_demo_site.METIERS + build_demo_site.SECTORS:
                self.assertIn(f'href="{name}.html"', en)
                self.assertIn(html.escape(build_demo_site.EN[name][0]), en)
                pg = open(os.path.join(d, "en", name + ".html"), encoding="utf-8").read()
                self.assertNotIn("{{", pg)
                self.assertIn(f'window.NOMADIA_PLAN_URL="../data/{name}.json"', pg)
                self.assertIn('src="../assets/viewer.js', pg)
                self.assertIn('<html lang="en">', pg)
                self.assertIn(f'data-alt="../{name}.html"', pg)
                vm = json.load(open(os.path.join(d, "data", name + ".json"), encoding="utf-8"))
                self.assertEqual(vm["meta"]["i18n"]["en"]["title"], build_demo_site.EN[name][0])
                fr = open(os.path.join(d, name + ".html"), encoding="utf-8").read()
                self.assertIn(f'data-alt="en/{name}.html"', fr)
            for fam in build_demo_site.FAMILIES:
                self.assertIn(f'data-f="{html.escape(build_demo_site.FAMILIES_EN[fam])}"', en)

    def test_cache_des_grands_plans(self):
        import build_demo_site
        p = json.load(open(os.path.join(ROOT, "examples", "volumetrie", "fibre_hauts_de_france.json"), encoding="utf-8"))
        prev = plan_map.viewmodel(p, plan_map.demo_response(p), {"source": "api"})
        args = ("fibre_hauts_de_france", "volumetrie", "T", "P", "D", {}, "volume", False)
        with mock.patch.object(build_demo_site, "previous", return_value=prev), \
             mock.patch.object(build_demo_site, "call_api", side_effect=AssertionError("pas d'appel attendu")):
            vm, how = build_demo_site.plan_for(*args, False)
            self.assertIs(vm, prev)
            self.assertIn("repris", how)
        stale = json.loads(json.dumps(prev))
        stale["meta"]["payload_hash"] = "autre"
        resp = plan_map.demo_response(p)
        resp["usage"]["plan"] = "partner"
        for prv, refresh in ((stale, False), (prev, True)):  # fichier modifié, ou recalcul demandé
            with mock.patch.object(build_demo_site, "previous", return_value=prv), \
                 mock.patch.object(build_demo_site, "call_api", return_value=resp) as call:
                vm, how = build_demo_site.plan_for(*args, refresh)
                call.assert_called_once()
                self.assertEqual(how, "calculé")
        with mock.patch.object(build_demo_site, "previous", return_value=prev), \
             mock.patch.object(build_demo_site, "call_api", side_effect=RuntimeError("HTTP 504")):
            vm, how = build_demo_site.plan_for(*args, True)
            self.assertIs(vm, prev)  # échec de l'API : on garde le plan publié
        with mock.patch.object(build_demo_site, "previous", return_value=None), \
             mock.patch.object(build_demo_site, "call_api", side_effect=RuntimeError("HTTP 504")):
            self.assertIsNone(build_demo_site.plan_for(*args, False)[0])


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    unittest.main()
