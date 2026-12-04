"""
Client minimal pour le Scheduler API de Nomadia (Python / requests) — API v1.
Point de départ à adapter — pas une lib officielle.

Avant tout appel réel, valider le payload avec le script complet (gratuit) :
    python3 scripts/doctor.py payload.json
La fonction validate_payload() ci-dessous est une version allégée, utile dans du code
mais moins exhaustive que le script CLI (qui connaît tout le schéma, y compris les champs
inconnus que l'API rejette).
"""
import os
import time
from datetime import datetime

import requests

# Environnement de TEST Nomadia par défaut (surchargeable via NOMADIA_BASE_URL).
# Clé : NOMADIA_TEST_API_KEY. Démo : python client.py payload.json   (dépendance : requests)
BASE_URL = os.environ.get("NOMADIA_BASE_URL", "https://scheduler-api-test.nomadia-app.com/api").rstrip("/")

# Codes d'erreur de la doc (champ `code` du corps JSON). Ne pas parser `error` (texte humain).
# Aucun crédit n'est débité sur une erreur.
_ERROR_HINTS = {
    "invalid_request": "requête invalide — champ inconnu ou id non référencé ; voir body['details']",
    "too_many_jobs": "plus de 2000 jobs par requête — découper en lots",
    "too_many_resources": "plus de 50 ressources par requête — découper",
    "invalid_api_key": "clé API manquante, inconnue ou révoquée (header x-api-key)",
    "trial_no_credits": "essai sans crédits restants",
    "no_credits": "plus de crédits",
    "account_blocked": "compte bloqué",
    "trial_expired": "période d'essai terminée",
    "result_too_large": "plan trop volumineux pour être renvoyé — réduire jobs/ressources",
    "engine_error": "le moteur n'a pas pu traiter la requête",
    "engine_timeout": "le moteur n'a pas répondu à temps (jusqu'à ~45 s sur les plus gros plans)",
    "geocoding_unavailable": "service de géocodage indisponible",
}

# On ne réessaie que sur les pannes transitoires. JAMAIS sur 400/401/402/403/422 : erreurs de
# payload ou de compte, réessayer ne corrige rien.
_RETRYABLE_STATUS = {502, 504}


class NomadiaApiError(Exception):
    def __init__(self, status_code, body):
        code = body.get("code") if isinstance(body, dict) else None
        super().__init__(f"Nomadia API {status_code} {code or ''}: {_ERROR_HINTS.get(code, 'erreur inattendue')}")
        self.status_code = status_code
        self.code = code
        self.body = body


def _with_retry(fn, retries=2, base_delay=1.0):
    last_err = None
    for attempt in range(retries + 1):
        try:
            return fn()
        except NomadiaApiError as e:
            last_err = e
            if e.status_code not in _RETRYABLE_STATUS or attempt == retries:
                raise
        except requests.RequestException as e:
            last_err = e
            if attempt == retries:
                raise
        time.sleep(base_delay * (2 ** attempt))
    raise last_err


def _post(path, api_key, json_body, timeout):
    def _call():
        res = requests.post(f"{BASE_URL}{path}", json=json_body, headers={"x-api-key": api_key}, timeout=timeout)
        if not res.ok:
            raise NomadiaApiError(res.status_code, _safe_json(res))
        return res.json()
    return _with_retry(_call)


def schedule_request(api_key: str, payload: dict) -> dict:
    """POST /v1/schedule. Réponse : summary, routes[].steps[], unallocated_job_reasons, usage.
    Coût : 5 + (ressources x jobs planifiés) crédits. Schéma : skill/reference/entities.md."""
    return _post("/v1/schedule", api_key, payload, timeout=90)


def geocode_request(api_key: str, addresses: list[dict]) -> dict:
    """POST /v1/geocode (la page geocode de la doc écrit /api/geocode sans /v1 — repli ci-dessous).
    addresses : 1 à 100 par appel, [{id?, address_line?, city?, post_code?, country_code?...}],
    au moins un de address_line/city/post_code par adresse. 1 crédit par lot de 10."""
    if not 1 <= len(addresses) <= 100:
        raise ValueError("geocode_request: entre 1 et 100 adresses par appel — découpe en lots")
    try:
        return _post("/v1/geocode", api_key, {"addresses": addresses}, timeout=30)
    except NomadiaApiError as e:
        if e.status_code != 404:
            raise
        return _post("/geocode", api_key, {"addresses": addresses}, timeout=30)


def validate_payload(payload: dict) -> list[str]:
    """Validation locale allégée — voir scripts/validate_payload.py pour la version complète."""
    errors = []
    loc_ids = {l["id"] for l in payload.get("locations", [])}
    job_type_ids = {t["id"] for t in payload.get("job_types", [])} | {"low", "normal", "high", "critical"}
    res_type_ids = {t["id"] for t in payload.get("resource_types", [])} | {"low", "standard", "high"}

    for job in payload.get("jobs", []):
        jid = job.get("id")
        if job.get("location_id") not in loc_ids:
            errors.append(f'job {jid}: location_id "{job.get("location_id")}" absent de locations[]')
        if job.get("priority") and job["priority"] not in job_type_ids:
            errors.append(f'job {jid}: priority "{job["priority"]}" absente de job_types[]')
        for required in ("duration", "time_window"):
            if required not in job:
                errors.append(f"job {jid}: {required} obligatoire")

    for resource in payload.get("resources", []):
        rid = resource.get("id")
        if resource.get("cost_level") and resource["cost_level"] not in res_type_ids:
            errors.append(f'resource {rid}: cost_level "{resource["cost_level"]}" absent de resource_types[]')
        for shift in resource.get("shifts", []):
            try:
                if datetime.fromisoformat(shift["start"]) >= datetime.fromisoformat(shift["end"]):
                    errors.append(f"resource {rid}: shift avec start >= end")
            except (KeyError, ValueError, TypeError):
                errors.append(f"resource {rid}: dates de shift invalides (champs `start`/`end`, ISO 8601)")
    return errors


def _safe_json(res):
    try:
        return res.json()
    except ValueError:
        return None


def schedule_or_fallback(api_key, payload, legacy, on_error=None):
    """Nomadia si tout va bien, sinon l'ancienne logique : l'application ne casse jamais à cause de l'API."""
    try:
        return schedule_request(api_key, payload)
    except Exception as e:  # noqa: BLE001
        if on_error:
            on_error(e)
        return legacy()


if __name__ == "__main__":
    import json
    import sys
    for _s in (sys.stdout, sys.stderr):  # Windows : console en UTF-8
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    key = os.environ.get("NOMADIA_TEST_API_KEY")
    if not key:
        print("ERREUR — HTTP 0 code=no_key")
        sys.exit(2)
    try:
        with open(sys.argv[1], encoding="utf-8") as f:
            plan = schedule_request(key, json.load(f))
        s = plan["summary"]
        print(f"OK — jobs planifiés : {s['jobs_allocated']}/{s['jobs_submitted']} ; crédits : {plan['usage']['credits_consumed']}")
    except NomadiaApiError as e:
        print(f"ERREUR — HTTP {e.status_code} code={e.code}")
        sys.exit(1)
    except requests.RequestException:
        print("ERREUR — HTTP 0 code=network")
        sys.exit(1)
