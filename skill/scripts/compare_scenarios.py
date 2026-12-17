#!/usr/bin/env python3
"""
Comparateur de scénarios — exécutable en CLI, sans dépendance (urllib natif).

Pourquoi ce script : les solveurs "scientifiques" généralistes vendent souvent le
benchmarking/l'analyse de score comme fonctionnalité avancée (souvent payante en
édition Enterprise). Le Scheduler API de Nomadia n'expose pas de score détaillé par
contrainte, mais on peut obtenir le même type de preuve empirique en comparant
plusieurs variantes d'un même payload (ex : avec/sans shift_penalty, autre
optimization_goal) sur les mêmes jobs/ressources — avant/après chiffré, pas juste une promesse.

Deux modes :
  1. Sans clé API : comparaison statique de configuration (diff des leviers ROI entre
     scénarios, via recommend_improvements.py) — gratuit, zéro crédit consommé.
  2. Avec clé API : appelle réellement POST /v1/schedule pour chaque scénario et compare
     allocation, ressources utilisées, retards, distance, crédits (champs `summary`/`usage`). CONSOMME DES
     CRÉDITS RÉELS (un appel par scénario) — à n'utiliser qu'avec l'accord explicite de
     l'utilisateur, jamais en boucle automatique.

Usage :
    python3 scripts/compare_scenarios.py --scenario "Baseline" payload_a.json --scenario "Avec shift_penalty" payload_b.json
    python3 scripts/compare_scenarios.py --scenario "Baseline" payload_a.json --scenario "V2" payload_b.json --api-key "$NOMADIA_TEST_API_KEY"

Sécurité : ne jamais écrire une clé API en dur dans un fichier. Passer --api-key en
argument de commande ou définir la variable d'environnement NOMADIA_TEST_API_KEY — ce script
ne l'imprime ni ne la journalise jamais.
"""
import argparse
import json
import os
import sys
import urllib.request
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from recommend_improvements import recommend_from_payload  # noqa: E402

# API v1 : un seul serveur (plus d'environnement de test séparé dans la doc du 03/12/2026).
# Surchargeable via NOMADIA_BASE_URL (ex. une URL de test fournie par Nomadia).
BASE_URL = os.environ.get("NOMADIA_BASE_URL", "https://scheduler-api-test.nomadia-app.com/api").rstrip("/")

_announced = False


def _announce():
    """Rappelle une fois par process que l'appel est réel et consomme des crédits."""
    global _announced
    if _announced:
        return
    _announced = True
    print(f"[INFO] Appels réels vers {BASE_URL} — chaque scénario consomme des crédits "
          f"(5 + ressources × jobs planifiés).")


_ERROR_HINTS = {
    "invalid_request": "requête invalide (champ inconnu ? id non référencé ?) — voir `details` et scripts/validate_payload.py",
    "too_many_jobs": "plus de 2000 jobs — découper en lots",
    "too_many_resources": "plus de 50 ressources — découper",
    "invalid_api_key": "clé API manquante, inconnue ou révoquée",
    "trial_no_credits": "essai sans crédits restants",
    "no_credits": "plus de crédits",
    "account_blocked": "compte bloqué",
    "trial_expired": "période d'essai terminée",
    "result_too_large": "plan trop volumineux pour être renvoyé — réduire jobs/ressources",
    "engine_error": "le moteur n'a pas pu traiter la requête",
    "engine_timeout": "le moteur n'a pas répondu à temps — réduire la taille ou réessayer",
}


def call_schedule(api_key: str, payload: dict) -> dict:
    _announce()
    req = urllib.request.Request(
        f"{BASE_URL}/v1/schedule",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-api-key": api_key},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        try:
            code = json.loads(body).get("code")
        except (ValueError, AttributeError):
            code = None
        hint = _ERROR_HINTS.get(code, "erreur inattendue")
        raise RuntimeError(f"HTTP {e.code} {code or ''} ({hint}) : {body[:300]}") from None
    except urllib.error.URLError as e:
        raise RuntimeError(f"réseau : {e.reason}") from None


def analyze_live(label: str, payload_path: str, api_key: str) -> dict:
    with open(payload_path, encoding="utf-8") as f:
        payload = json.load(f)
    response = call_schedule(api_key, payload)
    summ = response.get("summary") or {}
    usage = response.get("usage") or {}
    return {
        "label": label,
        "jobs": summ.get("jobs_submitted", len(payload.get("jobs", []))),
        "allocated": summ.get("jobs_allocated", 0),
        "unallocated": summ.get("jobs_unallocated", len(response.get("unallocated_job_reasons", []))),
        "resources_used": summ.get("resources_used", 0),
        "late_starts": summ.get("late_starts", 0),
        "distance_km": round((summ.get("distance_in_metres") or 0) / 1000, 1),
        "credits": usage.get("credits_consumed", "?"),
    }


def analyze_static(label: str, payload_path: str) -> dict:
    with open(payload_path, encoding="utf-8") as f:
        payload = json.load(f)
    recs = recommend_from_payload(payload)
    high = sum(1 for r in recs if r["priority"] == "HIGH")
    medium = sum(1 for r in recs if r["priority"] == "MEDIUM")
    low = sum(1 for r in recs if r["priority"] == "LOW")
    return {
        "label": label,
        "jobs": len(payload.get("jobs", [])),
        "resources": len(payload.get("resources", [])),
        "reco_high": high,
        "reco_medium": medium,
        "reco_low": low,
    }


def print_live_table(rows: list[dict]):
    print(f"{'Scénario':<26} {'Jobs':>5} {'Alloués':>8} {'Non all.':>9} {'Ress.':>6} {'Retards':>8} {'Km':>8} {'Crédits':>8}")
    for r in rows:
        print(f"{r['label']:<26} {r['jobs']:>5} {r['allocated']:>8} {r['unallocated']:>9} "
              f"{r['resources_used']:>6} {r['late_starts']:>8} {r['distance_km']:>8} {r['credits']:>8}")
    if len(rows) >= 2:
        base, last = rows[0], rows[-1]
        print(f"\nDelta '{base['label']}' -> '{last['label']}' : "
              f"{last['allocated'] - base['allocated']:+d} job(s) alloué(s), "
              f"{last['distance_km'] - base['distance_km']:+.1f} km, "
              f"{last['resources_used'] - base['resources_used']:+d} ressource(s) utilisée(s)")


def print_static_table(rows: list[dict]):
    print(f"{'Scénario':<28} {'Jobs':>6} {'Ressources':>11} {'HIGH':>5} {'MEDIUM':>7} {'LOW':>5}")
    for r in rows:
        print(f"{r['label']:<28} {r['jobs']:>6} {r['resources']:>11} "
              f"{r['reco_high']:>5} {r['reco_medium']:>7} {r['reco_low']:>5}")
    print("\n(mode sans clé API — comparaison de configuration uniquement, aucun crédit "
          "consommé. Relancer avec --api-key pour un avant/après chiffré sur le vrai "
          "résultat de planification.)")


def main():
    parser = argparse.ArgumentParser(description="Compare plusieurs configurations (scénarios) sur l'environnement de test.")
    parser.add_argument("--scenario", nargs=2, action="append", metavar=("LABEL", "PAYLOAD_PATH"),
                         required=True, help="répétable : un label + un fichier payload par scénario")
    parser.add_argument("--api-key", default=os.environ.get("NOMADIA_TEST_API_KEY") or os.environ.get("NOMADIA_API_KEY"),
                         help="clé API Nomadia (ou variable d'env NOMADIA_TEST_API_KEY) — jamais en dur dans un fichier")
    args = parser.parse_args()

    if len(args.scenario) < 2:
        print("[ERROR] fournis au moins 2 scénarios (--scenario LABEL PAYLOAD.json) pour comparer")
        sys.exit(1)

    if args.api_key:
        rows = []
        for label, path in args.scenario:
            try:
                rows.append(analyze_live(label, path, args.api_key))
            except RuntimeError as e:
                print(f"[ERROR] scénario '{label}' : {e}")
                sys.exit(1)
        print_live_table(rows)
    else:
        rows = [analyze_static(label, path) for label, path in args.scenario]
        print_static_table(rows)

    sys.exit(0)


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    main()
