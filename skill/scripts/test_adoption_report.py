#!/usr/bin/env python3
"""Tests de adoption_report.py : sorties `gh` simulées, aucun appel réseau, aucun `gh` réel."""
import io
import json
import os
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import adoption_report as ar  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))
TEMPLATE = os.path.join(ROOT, ".github", "ISSUE_TEMPLATE", "retour-pilote.yml")

BODY_OK = """### Code prospect

P1

### Vous êtes

Développeur

### Jusqu'où êtes-vous allé ?

Plan réel (--yes, clé de test)

### Temps jusqu'au premier plan simulé (minutes)

8 min

### Temps jusqu'au premier plan réel (minutes)

1 h 10

### Temps par étape affiché par nomadia essai

1 lecture et géocodage : 12 s
2 conversion : 0,5 s
3 vérification : 1 s
4 coût : 1 s
5 calcul du plan : 18 s
6 carte : 1 s

### Étape de blocage

5. Calcul du plan

### Le blocage en détail

401 invalid_api_key avec la clé abcdef1234567890ABCDEF1234567890 copiée

### Crédits consommés

12

### Langage utilisé dans votre projet

Java

### Votre outil de planification actuel

Excel

### Satisfaction

4 - Convaincant

### Votre décision aujourd'hui

Je continue

### En une ou deux phrases, votre avis franc

Le plan est | crédible.

### Confidentialité

- [X] Je n'ai collé ni clé API ni données clients dans ce formulaire.
"""

BODY_MIN = """### Code prospect

_No response_

### Vous êtes

Décideur (DSI, opérations)

### Jusqu'où êtes-vous allé ?

Plan simulé (--demo)

### Temps jusqu'au premier plan simulé (minutes)

20

### Temps jusqu'au premier plan réel (minutes)

_No response_

### Étape de blocage

Aucun blocage

### Satisfaction

3 - Intéressant, pas encore utilisable

### Votre décision aujourd'hui

J'attends quelque chose (précisez)
"""

TRAFFIC_VIEWS = {"count": 53, "uniques": 2, "views": [
    {"timestamp": "2026-12-03T00:00:00Z", "count": 0, "uniques": 0},
    {"timestamp": "2026-12-04T00:00:00Z", "count": 52, "uniques": 1},
    {"timestamp": "2026-12-05T00:00:00Z", "count": 1, "uniques": 1}]}
TRAFFIC_CLONES = {"count": 7, "uniques": 3, "clones": [{"timestamp": "2026-12-04T00:00:00Z", "count": 7, "uniques": 3}]}
ISSUES = [
    {"number": 12, "state": "open", "created_at": "2026-12-08T10:00:00Z", "body": BODY_OK,
     "title": "Retour pilote : P1", "labels": [{"name": "retour-pilote"}]},
    # étiquette absente du dépôt : GitHub l'ignore, le titre du formulaire suffit
    {"number": 13, "state": "closed", "created_at": "2026-12-09T10:00:00Z", "body": BODY_MIN,
     "title": "Retour pilote : essai", "labels": []},
    {"number": 14, "state": "open", "created_at": "2026-12-09T11:00:00Z", "body": "x", "title": "Retour pilote : PR",
     "pull_request": {}},
    {"number": 15, "state": "open", "created_at": "2026-12-09T12:00:00Z", "body": BODY_OK, "title": "Bug : carte",
     "labels": [{"name": "bug"}]},
]


def fake_runner(traffic_ok=True, calls=None):
    def run(args):
        if calls is not None:
            calls.append(args)
        assert args[:3] == ["api", "-X", "GET"], args  # lecture seule, toujours
        path = args[3]
        if path.endswith("/traffic/views"):
            return (0, json.dumps(TRAFFIC_VIEWS), "") if traffic_ok else \
                (1, "", "gh: Must have push access to repository (HTTP 403)")
        if path.endswith("/traffic/clones"):
            return (0, json.dumps(TRAFFIC_CLONES), "") if traffic_ok else (1, "", "gh: Not Found (HTTP 404)")
        if "/issues?" in path:
            return 0, json.dumps(ISSUES), ""
        if path.startswith("repos/"):
            return 0, json.dumps({"stargazers_count": 5, "forks_count": 2}), ""
        return 1, "", "inconnu"
    return run


class Parsing(unittest.TestCase):
    def test_corps_complet(self):
        r = ar.indicators({"number": 12, "state": "open", "body": BODY_OK})
        self.assertEqual(r["prospect"], "P1")
        self.assertEqual(r["temps_simule"], 8)
        self.assertEqual(r["temps_reel"], 70)
        self.assertEqual(r["etapes"], {1: 12, 2: 0.5, 3: 1, 4: 1, 5: 18, 6: 1})
        self.assertEqual(r["etape_blocage"], 5)
        self.assertEqual(r["credits"], 12)
        self.assertEqual(r["satisfaction"], 4)
        self.assertEqual(r["decision"], "Je continue")
        self.assertNotIn("abcdef1234567890", r["blocage_texte"])  # clé collée par erreur : masquée
        self.assertIn("[masqué]", r["blocage_texte"])
        self.assertIn("invalid_api_key", r["blocage_texte"])  # les codes d'erreur restent lisibles

    def test_corps_partiel(self):
        r = ar.indicators({"number": 13, "state": "closed", "body": BODY_MIN})
        self.assertEqual(r["prospect"], "?")
        self.assertIsNone(r["temps_reel"])
        self.assertIsNone(r["etape_blocage"])
        self.assertEqual(r["etapes"], {})
        self.assertEqual(r["satisfaction"], 3)

    def test_minutes(self):
        self.assertEqual(ar.minutes("25"), 25)
        self.assertEqual(ar.minutes("1h30"), 90)
        self.assertEqual(ar.minutes("90 s"), 1.5)
        self.assertEqual(ar.minutes("environ 12,5 minutes"), 12.5)
        self.assertIsNone(ar.minutes(""))

    def test_blocage_avant_parcours(self):
        body = "### Étape de blocage\n\n0. Avant le parcours (Python, installation, clé de test)\n"
        self.assertEqual(ar.indicators({"body": body})["etape_blocage"], 0)


class Template(unittest.TestCase):
    """Le script lit les libellés du formulaire : ils doivent rester identiques."""

    def setUp(self):
        self.text = open(TEMPLATE, encoding="utf-8").read()

    def test_libelles_alignes(self):
        labels = re.findall(r"^      label: (.+)$", self.text, re.M)
        labels = [lab.strip().strip('"') for lab in labels]
        self.assertEqual(set(ar.FIELDS), set(labels))

    def test_etapes_alignees_sur_nomadia_essai(self):
        for k, name in ar.ETAPES.items():
            self.assertIn(f'"{k}. {name[0].upper() + name[1:]}"', self.text)

    def test_rappel_cle_et_yaml(self):
        self.assertIn("JAMAIS", self.text)
        self.assertIn("clé API", self.text)
        try:
            import yaml
        except ImportError:
            return
        d = yaml.safe_load(self.text)
        ids = [b["id"] for b in d["body"] if "id" in b]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(d["labels"], [ar.LABEL])


class Rapport(unittest.TestCase):
    def test_rapport_complet(self):
        calls = []
        rep = ar.render(ar.collect("o/r", fake_runner(calls=calls)))
        self.assertIn("**53** dont **2** uniques", rep)
        self.assertIn("2026-12-04 : 52", rep)
        self.assertNotIn("2026-12-03", rep)  # jours à zéro omis
        self.assertIn("**7** dont **3** uniques", rep)
        self.assertIn("Étoiles : **5** — forks : **2**", rep)
        self.assertIn("**2** retours : 1 ouverts, 1 fermés", rep)  # pull request et autre issue ignorées
        self.assertIn("| Temps jusqu'au premier plan simulé | 14 min |", rep)  # médiane de 8 et 20
        self.assertIn("| 5. calcul du plan | 18 s | 1 |", rep)
        self.assertIn("- 5. calcul du plan : 1", rep)
        self.assertIn("- aucun blocage : 1", rep)
        self.assertIn("Plan réel obtenu : **1** sur 2", rep)
        self.assertIn("Le plan est / crédible.", rep)  # pas de tableau cassé
        self.assertNotIn("abcdef1234567890", rep)
        self.assertTrue(all(c[:3] == ["api", "-X", "GET"] for c in calls))
        self.assertEqual(len(calls), 4)

    def test_sans_droits_trafic(self):
        rep = ar.render(ar.collect("o/r", fake_runner(traffic_ok=False)))
        self.assertIn("Vues : indisponible — droits insuffisants", rep)
        self.assertIn("Clones : indisponible — droits insuffisants", rep)
        self.assertIn("Étoiles : **5**", rep)  # le reste du rapport est produit
        self.assertIn("**2** retours", rep)

    def test_gh_absent_ou_deconnecte(self):
        def absent(args):
            raise FileNotFoundError("gh")
        rep = ar.render(ar.collect("o/r", absent))
        self.assertIn("gh introuvable", rep)
        self.assertEqual(ar.gh_json("x", lambda a: (1, "", "To get started with GitHub CLI, please run:  gh auth login"))[1],
                         "gh n'est pas connecté (gh auth login)")
        self.assertEqual(ar.gh_json("x", lambda a: (0, "pas du json", ""))[1], "réponse illisible de gh")

    def test_aucun_retour(self):
        def run(args):
            if "/issues?" in args[3]:
                return 0, "[]", ""
            return fake_runner()(args)
        rep = ar.render(ar.collect("o/r", run))
        self.assertIn("**0** retours", rep)
        self.assertNotIn("### Indicateurs", rep)

    def test_cli_md(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "rapport.md")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = ar.main(["--repo", "o/r", "--md", out], runner=fake_runner())
            self.assertEqual(rc, 0)
            self.assertTrue(open(out, encoding="utf-8").read().startswith("# Rapport d'adoption — o/r"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
