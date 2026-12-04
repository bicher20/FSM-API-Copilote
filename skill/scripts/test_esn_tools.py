#!/usr/bin/env python3
"""Tests : découpage en lots, test d'adéquation, estimation d'intégration, rapport shadow."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import estimate_integration as est  # noqa: E402
import fit_check  # noqa: E402
import shadow_report  # noqa: E402
import split_batches  # noqa: E402
import validate_payload as vp  # noqa: E402

CITIES = [(48.85, 2.35), (45.76, 4.84), (43.30, 5.37)]  # Paris, Lyon, Marseille


def big_payload(n_res=120, n_jobs=300):
    locs, res, jobs = [], [], []
    for c, (la, lo) in enumerate(CITIES):
        locs.append({"id": f"DEPOT{c}", "latitude": la, "longitude": lo})
    for i in range(n_res):
        c = i % 3
        r = {"id": f"R{i}", "start_location_id": f"DEPOT{c}", "end_location_id": f"DEPOT{c}",
             "shifts": [{"start": "2026-12-07T08:00:00+01:00", "end": "2026-12-07T18:00:00+01:00"}]}
        if i % 10 == 0:
            r["skills"] = ["Gaz"]
        res.append(r)
    for k in range(n_jobs):
        c = k % 3
        la, lo = CITIES[c]
        locs.append({"id": f"L{k}", "latitude": la + (k % 7) * 0.01, "longitude": lo + (k % 5) * 0.01})
        j = {"id": f"J{k}", "location_id": f"L{k}", "duration": "PT45M",
             "time_window": {"earliest_start": "2026-12-07T08:00:00+01:00", "latest_start": "2026-12-07T16:00:00+01:00"}}
        if k % 25 == 0:
            j["required_skills"] = ["Gaz"]
        jobs.append(j)
    jobs[1]["fixed_resource_id"] = "R100"
    return {"jobs": jobs, "resources": res, "locations": locs, "optimization_goal": "minimize_travel"}


class Split(unittest.TestCase):
    def test_lots_valides_complets_sans_partage(self):
        p = big_payload()
        self.assertTrue(vp.validate(p)[0])  # trop de ressources -> invalide tel quel
        batches, notes = split_batches.split(p)
        self.assertEqual(len(batches), 3)
        for b in batches:
            self.assertEqual(vp.validate(b)[0], [])
            self.assertLessEqual(len(b["resources"]), 50)
        ids = [j["id"] for b in batches for j in b["jobs"]]
        self.assertEqual(sorted(ids), sorted(j["id"] for j in p["jobs"]))  # aucun job perdu ni dupliqué
        rids = [r["id"] for b in batches for r in b["resources"]]
        self.assertEqual(len(rids), len(set(rids)))  # aucun technicien partagé
        fixed = next(b for b in batches if any(j["id"] == "J1" for j in b["jobs"]))
        self.assertIn("R100", [r["id"] for r in fixed["resources"]])
        for b in batches:  # job avec compétence -> lot qui a la compétence
            have = set().union(*[set(r.get("skills", [])) for r in b["resources"]])
            for j in b["jobs"]:
                self.assertTrue(set(j.get("required_skills", [])) <= have, j["id"])
        self.assertIn("ne traverse pas", notes[0])

    def test_refuse_un_lot_trop_gros(self):
        with self.assertRaises(split_batches.SplitError):
            split_batches.split(big_payload(n_res=60, n_jobs=300), max_jobs=50)

    def test_rien_a_faire_si_dans_les_limites(self):
        p = big_payload(n_res=10, n_jobs=20)
        self.assertEqual(split_batches.split(p)[0], [p])


class Fit(unittest.TestCase):
    def test_niveaux(self):
        self.assertEqual(fit_check.verdict({})[0], 0)
        self.assertEqual(fit_check.verdict({"sans_gps": True})[0], 0)
        self.assertEqual(fit_check.verdict({"plus_50": True})[0], 1)
        self.assertEqual(fit_check.verdict({"plus_50": True, "stock": True})[0], 2)
        self.assertIn("marouane.bicher@nomadia.com", fit_check.render(*fit_check.verdict({"ordre": True})))

    def test_cle_inconnue_refusee(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump({"inconnue": True}, f)
        r = subprocess.run([sys.executable, os.path.join(HERE, "fit_check.py"), "--answers", f.name], capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(r.returncode, 3)


class Estimate(unittest.TestCase):
    def test_fourchette_et_hors_perimetre(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "app.java"), "w", encoding="utf-8") as f:
                f.write("public class Intervention { private String id; private int stockPieces; }\n"
                        "class Planning { void dispatch() {} void assign() {} }\n")
            import scan_codebase
            rep = scan_codebase.scan(d)
            rep["mapping_draft"], rep["to_confirm"] = scan_codebase.draft_mapping(rep)
            e = est.estimate(rep, est.detect_out_of_scope(d))
        labels = [l for l, _, _ in e["lines"]]
        self.assertTrue(any("client Java vérifié" in l for l in labels))  # java : client prêt, pas d'adaptateur généré
        self.assertIn("pièces / stock", e["out_of_scope"])
        self.assertLess(e["low"], e["high"])
        self.assertIn("Non contractuel", est.render(e, md=True))


class Report(unittest.TestCase):
    def write(self, recs):
        f = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
        for r in recs:
            f.write(json.dumps(r) + "\n")
        f.close()
        return f.name

    def rec(self, ok=True, lat=2.0, env="test", plan="trial", **kw):
        r = {"ts": "2026-12-07T10:00:00", "mode": "shadow", "ok": ok, "latency_s": lat, "env": env, "plan": plan}
        if ok:
            r.update({"kpis": {"jobs_submitted": 10, "jobs_allocated": 9}, "credits": 50, "same_resource_rate": 0.6,
                      "skipped_inputs": []})
        else:
            r.update({"code": "engine_timeout"})
        r.update(kw)
        return r

    def test_criteres_atteints(self):
        s = shadow_report.analyse(shadow_report.load(self.write([self.rec() for _ in range(200)])))
        self.assertEqual(s["blockers"], [])
        self.assertAlmostEqual(s["alloc_rate"], 0.9)
        self.assertEqual(s["credits"], 10000)

    def test_bloquants_et_sandbox_exclue(self):
        recs = [self.rec() for _ in range(10)] + [self.rec(ok=False)] + [self.rec(env="prod")] + \
               [self.rec(plan="sandbox", ok=False) for _ in range(50)]
        s = shadow_report.analyse(shadow_report.load(self.write(recs)))
        self.assertEqual(s["shadow_calls"], 12)  # lignes sandbox exclues
        txt = " ".join(s["blockers"])
        self.assertIn("taux de succès", txt)
        self.assertIn("prod", txt)
        self.assertIn("Critères", shadow_report.render(s, md=True))


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    unittest.main()
