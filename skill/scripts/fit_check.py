#!/usr/bin/env python3
"""
Test d'adéquation en 2 minutes : l'API v1 self-service convient-elle, ou faut-il l'offre complète ?

Dire « ce n'est pas pour vous » tôt évite un projet raté. Les questions reprennent
reference/offre-complete-nomadia.md et les limites de l'API v1 (doc publique du 2026-12-03).

Usage :
    python3 fit_check.py                       # questions interactives (o/n)
    python3 fit_check.py --answers a.json      # pour un agent : {"binome": false, "stock": true, ...}
    python3 fit_check.py --list                # liste des clés de question
Code de sortie : 0 = v1 convient, 1 = v1 avec adaptations, 2 = offre complète.
"""
import argparse
import json
import sys

CONTACT = "Marouane Bicher — expert Nomadia — marouane.bicher@nomadia.com — +33 7 80 90 16 25"

# clé -> (question, niveau si OUI, explication si OUI). niveau : 2 = offre complète, 1 = adaptation, 0 = ok
QUESTIONS = [
    ("binome", "Certaines interventions exigent PLUSIEURS techniciens en même temps (binôme, équipe) ?", 2,
     "jobs multi-ressources : absents de l'API v1 (offre complète §1)"),
    ("stock", "Faut-il tenir compte des pièces / du stock embarqué dans le véhicule pour affecter ?", 2,
     "pièces et stock : absents de l'API v1 (offre complète §2)"),
    ("ordre", "Certaines interventions doivent se faire dans un ORDRE imposé (B après A) ?", 2,
     "dépendances entre jobs : absentes de l'API v1 (offre complète §3)"),
    ("dispo_multiple", "Un client propose-t-il PLUSIEURS créneaux possibles pour une même intervention ?", 1,
     "v1 = une seule time_window par job : choisir un créneau, ou offre complète (§5) pour des disponibilités récurrentes"),
    ("plus_50", "Plus de 50 techniciens doivent-ils être planifiés ENSEMBLE (même zone, mêmes jobs possibles) ?", 1,
     "limite de 50 ressources par appel : découper par zone (nomadia.py split) — l'optimisation entre lots est perdue"),
    ("plus_2000", "Plus de 2 000 interventions par appel (même zone, même horizon) ?", 1,
     "limite de 2 000 jobs par appel : découper par jour ou par zone"),
    ("sans_gps", "Les adresses sont-elles SANS coordonnées GPS ?", 0,
     "géocodage nécessaire avant planification : POST /v1/geocode, 1 crédit par lot de 10 adresses"),
    ("temps_reel", "Faut-il replanifier en cours de journée (urgence, retard, absence) ?", 0,
     "possible en v1 : figer l'engagé (fixed_resource_id, fixed_start) et rappeler l'API — voir reference/replanification-temps-reel.md ; chaque appel coûte des crédits"),
    ("prio_rdv", "Les rendez-vous client doivent-ils primer sur TOUT le reste, sans exception ?", 1,
     "v1 : priority high/critical + late_start forbidden couvre la plupart des cas ; une priorité de rendez-vous dédiée relève de l'offre complète (§6)"),
]


def verdict(answers):
    level, reasons = 0, []
    for key, _q, lvl, why in QUESTIONS:
        if answers.get(key):
            level = max(level, lvl)
            reasons.append((lvl, why))
    return level, reasons


def render(level, reasons):
    head = {0: "✅ L'API v1 self-service convient.",
            1: "🟡 L'API v1 convient, avec des adaptations à prévoir.",
            2: "🔴 Besoin hors API v1 : c'est l'offre complète Nomadia qu'il faut."}[level]
    out = [head]
    for lvl, why in sorted(reasons, key=lambda x: -x[0]):
        out.append(f"  {'⛔' if lvl == 2 else '⚠️ ' if lvl == 1 else 'ℹ️ '} {why}")
    if level == 2:
        out.append(f"\nNe pas contourner ces besoins en v1 (l'API rejette les champs inconnus). Contact : {CONTACT}")
    elif level == 1:
        out.append("\nSuite : `nomadia.py demo`, puis un essai sur le compte TEST en tenant compte des points ⚠️.")
    else:
        out.append("\nSuite : `nomadia.py demo`, puis `nomadia.py init mon-projet`.")
    return "\n".join(out)


def ask():
    answers = {}
    print("Test d'adéquation — réponds par o (oui) ou n (non).\n")
    for key, q, _lvl, _why in QUESTIONS:
        while True:
            r = input(f"{q} [o/n] ").strip().lower()
            if r in ("o", "oui", "y", "yes", "n", "non", "no"):
                answers[key] = r[0] in ("o", "y")
                break
    return answers


def main():
    ap = argparse.ArgumentParser(description="Test d'adéquation API v1 / offre complète.")
    ap.add_argument("--answers", help="fichier JSON {clé: true/false}")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    if a.list:
        for key, q, _l, _w in QUESTIONS:
            print(f"{key:<15} {q}")
        return 0
    if a.answers:
        with open(a.answers, encoding="utf-8") as f:
            answers = json.load(f)
        unknown = set(answers) - {k for k, *_ in QUESTIONS}
        if unknown:
            print(f"[ERROR] clés inconnues : {', '.join(sorted(unknown))} (voir --list)")
            return 3
    else:
        answers = ask()
    level, reasons = verdict(answers)
    print("\n" + render(level, reasons))
    return level


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    sys.exit(main())
