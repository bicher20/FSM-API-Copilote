#!/usr/bin/env python3
"""
Le premier appel réel en une commande : valide → estime le coût → appelle l'API → analyse.
CLI, sans dépendance (urllib).

Usage :
    python3 scripts/run.py payload.json              # valide + estime le coût, N'APPELLE PAS
    python3 scripts/run.py payload.json --yes        # appelle réellement, sauve la réponse, analyse

La clé API vient de la variable d'environnement NOMADIA_TEST_API_KEY (jamais en argument, jamais
écrite sur disque, jamais affichée). Confirme avec l'utilisateur que c'est bien SA clé avant --yes.

Options :
    --yes             confirme l'appel réel (consomme des crédits : 5 + ressources × jobs planifiés)
    --out FICHIER     réponse sauvegardée ici (défaut : <payload>.response.json)
    --base-url URL    défaut https://scheduler-api-test.nomadia-app.com/api (ou NOMADIA_BASE_URL)

Sans --yes, rien n'est envoyé : c'est le « dry run » qui montre le coût maximum et les [HIGH] éventuels.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from recommend_improvements import print_recs, recommend_from_payload, recommend_from_response  # noqa: E402
from validate_payload import validate  # noqa: E402
from live_check import request_id  # noqa: E402

HINTS = {
    "invalid_request": "requête invalide (champ inconnu ? id non référencé ?) — voir `details` ci-dessus",
    "too_many_jobs": "plus de 2000 jobs : découper en lots", "too_many_resources": "plus de 50 ressources : découper",
    "invalid_api_key": "clé manquante/inconnue/révoquée — la recréer sur le portail de test (https://scheduler-api-test.nomadia-app.com/dashboard/cles-api)",
    "trial_no_credits": "essai sans crédits", "no_credits": "plus de crédits",
    "trial_expired": "essai terminé : abonnement requis", "account_blocked": "compte bloqué : contacter Nomadia",
    "result_too_large": "plan trop volumineux : réduire jobs/ressources", "engine_error": "erreur moteur : réessayer une fois",
    "engine_timeout": "calcul trop long : l'API répond en synchrone, en 45 s au plus — découper par dépôt ou par zone (nomadia split)",
    "geocoding_unavailable": "service de géocodage indisponible (aucun crédit débité) : réessayer plus tard, ou fournir latitude/longitude",
}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("payload")
    ap.add_argument("--yes", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--base-url", default=os.environ.get("NOMADIA_BASE_URL", "https://scheduler-api-test.nomadia-app.com/api"))
    a = ap.parse_args()

    try:
        with open(a.payload, encoding="utf-8") as f:
            payload = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        print(f"[ERROR] {a.payload} illisible : {e}")
        sys.exit(1)

    print("=== 1/3 Validation locale (gratuite) ===")
    errors, warnings = validate(payload)
    for w in warnings:
        print(f"[WARN] {w}")
    for e in errors:
        print(f"[ERROR] {e}")
    if errors:
        print("\n❌ Payload invalide : l'API le rejetterait (400). Corrige, puis relance. "
              "Ancien schéma ? scripts/migrate_payload.py")
        sys.exit(1)
    print("✅ Payload valide.\n")

    n_jobs, n_res = len(payload.get("jobs", [])), len(payload.get("resources", []))
    max_cost = 5 + n_res * n_jobs
    print("=== 2/3 Coût ===")
    print(f"{n_jobs} jobs × {n_res} ressources → coût MAXIMUM {max_cost} crédits "
          f"(5 + ressources × jobs planifiés ; moins si des jobs ne sont pas planifiés ; erreurs gratuites).")
    high = [r for r in recommend_from_payload(payload) if r["priority"] == "HIGH"]
    if high:
        print("\nÀ traiter avant d'appeler :")
        print_recs(high)

    if not a.yes:
        print("\nDry run : rien n'a été envoyé. Pour appeler réellement : relance avec --yes "
              "(après avoir confirmé que NOMADIA_TEST_API_KEY est bien la clé de l'utilisateur).")
        return

    key = os.environ.get("NOMADIA_TEST_API_KEY") or os.environ.get("NOMADIA_API_KEY")  # clé du compte TEST d'abord
    if not key:
        print("\n[ERROR] NOMADIA_TEST_API_KEY non définie. Crée une clé sur le portail de test "
              "(https://scheduler-api-test.nomadia-app.com/dashboard/cles-api), puis "
              "`export NOMADIA_TEST_API_KEY=...` (PowerShell : `$env:NOMADIA_TEST_API_KEY=\"...\"`).")
        sys.exit(1)

    print(f"\n=== 3/3 Appel réel vers {a.base_url.rstrip('/')}/v1/schedule ===")
    req = urllib.request.Request(f"{a.base_url.rstrip('/')}/v1/schedule", data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json", "x-api-key": key}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            rid = request_id(resp.headers)
            response = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        rid = request_id(e.headers)
        if rid:
            print(f"   Identifiant de la requête : {rid} (à donner au support Nomadia pour qu'il rejoue ce cas)")
        body = e.read().decode("utf-8", errors="replace")
        try:
            code = json.loads(body).get("code")
        except (ValueError, AttributeError):
            code = None
        print(f"[ERROR] HTTP {e.code} {code or ''} — {HINTS.get(code, 'erreur inattendue')}\n{body[:800]}")
        print("Aucun crédit n'est débité sur une erreur. Voir troubleshooting.md §1.")
        sys.exit(1)
    except urllib.error.URLError as e:
        print(f"[ERROR] réseau : {e.reason} — voir troubleshooting.md §8 (DNS, proxy, sandbox).")
        sys.exit(1)

    out = a.out or os.path.splitext(a.payload)[0] + ".response.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(response, f, indent=2, ensure_ascii=False)
    s, u = response.get("summary") or {}, response.get("usage") or {}
    print(f"✅ Réponse sauvegardée dans {out}" + (f" — identifiant de la requête : {rid}" if rid else ""))
    print(f"   {s.get('jobs_allocated', '?')}/{s.get('jobs_submitted', '?')} jobs planifiés, "
          f"{s.get('resources_used', '?')} ressource(s), {s.get('late_starts', 0)} retard(s) — "
          f"crédits consommés : {u.get('credits_consumed', '?')} (solde : {u.get('credit_balance', '?')})\n")
    print_recs(recommend_from_response(response, payload))
    if "summary" not in response:
        print("⚠️ La réponse n'a pas le format attendu (summary/routes/usage) : compare avec "
              "reference/entities.md et signale-le (FEEDBACK.md).")


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    main()
