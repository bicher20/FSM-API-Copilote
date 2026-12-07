#!/usr/bin/env python3
"""
Génère reference/openapi-v1.json (OpenAPI 3.0) et reference/nomadia.postman_collection.json.

Aligné sur l'OpenAPI officiel publié dans la doc readme.io (vérifié le 2026-12-04 ; doc_watch.py le revérifie).
Vérifié par de vrais appels sur l'environnement de test (live_check.py). Sert à générer des SDK (Java, .NET, Go...) et à
tester à la main dans Postman. test_openapi.py vérifie qu'il reste cohérent avec validate_payload.py.

Usage :  python3 build_openapi.py          # réécrit les deux fichiers dans ../reference/
"""
import json
import sys
import os

HERE = os.path.dirname(os.path.abspath(__file__))
REF = os.path.join(os.path.dirname(HERE), "reference")
EX = os.path.join(os.path.dirname(HERE), "examples")

DUR = {"type": "string", "format": "duration", "example": "PT30M", "description": "Durée ISO 8601"}
DT = {"type": "string", "format": "date-time", "example": "2026-12-07T08:00:00+01:00",
      "description": "ISO 8601 avec offset (une date sans offset est ambiguë)"}
STR = {"type": "string"}
NUM = {"type": "number"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}
SKILLS = {"type": "array", "items": STR, "description": "Compétences, sensibles à la casse"}


def ref(n):
    return {"$ref": f"#/components/schemas/{n}"}


def arr(n):
    return {"type": "array", "items": ref(n)}


def obj(props, required=(), desc=None):
    o = {"type": "object", "additionalProperties": False, "properties": props}
    if required:
        o["required"] = list(required)
    if desc:
        o["description"] = desc
    return o


SCHEMAS = {
    "InputDataset": obj({
        "jobs": {**arr("Job"), "maxItems": 2000}, "resources": {**arr("Resource"), "maxItems": 50},
        "locations": arr("Location"), "resource_types": arr("ResourceType"), "job_types": arr("JobType"),
        "optimization_goal": {**ref("OptimizationGoal"), "description": "défaut : minimize_travel"},
    }, ("jobs", "resources", "locations"), "Les champs inconnus sont rejetés (400 invalid_request)."),
    "Job": obj({"id": STR, "location_id": STR, "duration": DUR, "time_window": ref("TimeWindow"),
                "priority": {"type": "string", "default": "normal",
                             "description": "low | normal | high | critical, ou l'id d'un job_types[] custom"},
                "fixed_resource_id": STR, "required_skills": SKILLS, "split_allowed": BOOL, "fixed_start": DT},
               ("id", "duration", "location_id", "time_window")),
    "TimeWindow": obj({"earliest_start": DT, "latest_start": DT,
                       "late_start": {**ref("LateStart"), "description": "défaut : forbidden"},
                       "start_preference": {**ref("StartPreference"), "description": "défaut : none"}},
                      ("earliest_start", "latest_start")),
    "JobType": obj({"id": STR, "required_skills": SKILLS, "value_per_hour": NUM, "split_allowed": BOOL}, ("id",),
                   "Prédéfinis : low, normal, high, critical ; un id identique surcharge champ par champ."),
    "Resource": obj({"id": STR, "cost_level": {"type": "string", "default": "standard",
                                                "description": "low | standard | high, ou l'id d'un resource_types[] custom"},
                     "max_overtime": DUR, "shifts": arr("Shift"), "unavailabilities": arr("ResourceUnavailability"),
                     "skills": SKILLS, "start_location_id": STR, "end_location_id": STR}, ("id",)),
    "ResourceType": obj({"id": STR, "start_location_id": STR, "end_location_id": STR, "skills": SKILLS,
                         "cost_per_kilometre": NUM, "cost_per_hour": NUM,
                         "max_travel_time_from_start_location": DUR, "max_individual_travel_time": DUR,
                         "max_travel_time_per_shift": DUR, "travel_time_multiplier": {**NUM, "default": 1},
                         "work_time_multiplier": {**NUM, "default": 1}, "min_jobs_per_shift": INT,
                         "max_jobs_per_shift": INT, "pre_shift_travel_period": DUR, "post_shift_travel_period": DUR,
                         "overtime_period": DUR, "overtime_cost_multiplier": {**NUM, "default": 1.5},
                         "shift_penalty": {**NUM, "default": 0}}, ("id",),
                        "Prédéfinis : low, standard, high."),
    "Location": obj({"id": STR, "latitude": NUM, "longitude": NUM, "additional_travel_time": DUR},
                    ("id", "latitude", "longitude")),
    "Shift": obj({"start": DT, "end": DT, "breaks": arr("Break"), "start_location_id": STR, "end_location_id": STR},
                 ("start", "end")),
    "Break": obj({"earliest_start": DT, "latest_start": DT, "duration": DUR, "fixed_start": DT}),
    "ResourceUnavailability": obj({"start": DT, "end": DT, "location_id": STR}, ("start", "end")),
    "OptimizationGoal": {"type": "string", "enum": ["minimize_travel", "minimize_resources", "maximize_on_time_starts",
                                                    "balance_workload"]},
    "LateStart": {"type": "string", "enum": ["forbidden", "allowed"]},
    "StartPreference": {"type": "string", "enum": ["none", "earliest"]},
    "RouteStepType": {"type": "string", "enum": ["travel", "visit", "break"]},
    "OutputDataset": {"type": "object", "properties": {
        "summary": ref("ScheduleSummary"), "routes": arr("Route"),
        "unallocated_job_reasons": arr("UnallocatedJobReason"), "usage": ref("UsageSummary")}},
    "ScheduleSummary": {"type": "object", "properties": {
        **{k: INT for k in ("jobs_submitted", "jobs_allocated", "jobs_unallocated", "resources_used", "on_time_starts",
                            "late_starts")},
        "work_time": DUR, "travel_time": DUR, "distance_in_metres": NUM}},
    "UnallocatedJobReason": {"type": "object", "properties": {
        "job_id": STR, "unallocated_reason": {"type": "string", "description": "Liste ouverte (ex. NoPossibleResources, "
                                              "NoValidTimeWithinSchedulingWindow, AllPossibleResourcesFull…)"}}},
    "UsageSummary": {"type": "object", "properties": {"credits_consumed": NUM, "credits_out_of_plan": NUM,
                                                      "credit_balance": NUM, "plan": STR, "credits_expire_on": STR}},
    "Route": {"type": "object", "properties": {"resource_id": STR, "summary": ref("RouteSummary"), "steps": arr("RouteStep")}},
    "RouteSummary": {"type": "object", "properties": {"jobs": INT, "start": DT, "end": DT, "work_time": DUR,
                                                      "travel_time": DUR, "break_time": DUR, "distance_in_metres": NUM,
                                                      "late_starts": INT}},
    "RouteStep": {"type": "object", "properties": {
        "type": ref("RouteStepType"), "start": DT, "end": DT, "job_id": STR, "visit_id": INT, "location_id": STR,
        "start_location_id": STR, "end_location_id": STR, "distance_in_metres": NUM}},
    "GeocodeAddress": obj({k: STR for k in ("id", "address_line", "address_line_ext", "city", "district", "post_code",
                                           "region", "country_code")}, desc="Au moins un parmi address_line, city, post_code."),
    "GeocodeRequest": obj({"addresses": {**arr("GeocodeAddress"), "minItems": 1, "maxItems": 100}}, ("addresses",)),
    "GeocodeResult": {"type": "object", "properties": {
        "id": STR, "found": BOOL, "latitude": NUM, "longitude": NUM, "score": NUM, "quality": STR,
        "address_line": STR, "post_code": STR, "city": STR, "region": STR, "country_code": STR}},
    "GeocodeResponse": {"type": "object", "properties": {"results": arr("GeocodeResult"), "usage": ref("UsageSummary")}},
    "ErrorResponse": {"type": "object", "properties": {
        "code": {"type": "string", "enum": ["invalid_request", "too_many_jobs", "too_many_resources", "invalid_api_key",
                                            "trial_no_credits", "no_credits", "account_blocked", "trial_expired",
                                            "result_too_large", "engine_error", "engine_timeout", "geocoding_unavailable"]},
        "error": {"type": "string", "description": "Texte humain : ne pas parser, se fier à `code`"},
        "addresses": {"type": "array", "items": STR},
        "details": {"type": "object", "description": "Détail de l'erreur (ex. champs invalides)"}}},
}


def _resp(desc, schema="ErrorResponse"):
    return {"description": desc, "content": {"application/json": {"schema": ref(schema)}}}


ERRS = {"400": _resp("invalid_request, too_many_jobs, too_many_resources"), "401": _resp("invalid_api_key"),
        "402": _resp("trial_no_credits, no_credits"), "403": _resp("account_blocked, trial_expired"),
        "422": _resp("result_too_large"), "502": _resp("engine_error, geocoding_unavailable"),
        "504": _resp("engine_timeout (réponse jusqu'à ~45 s sur les gros plans)")}


def openapi():
    return {
        "openapi": "3.0.3",
        "info": {"title": "Nomadia Scheduler API (v1) — copie du skill FSM-API-Copilote", "version": "1.0-doc-2026-12-04",
                 "description": "Alignée sur l'OpenAPI officiel de https://scheduler-json-api.readme.io (vérifié le 2026-12-04)."
                                " Source de vérité : https://scheduler-json-api.readme.io. Aucun crédit n'est débité sur "
                                "une erreur. Schedule : 5 + ressources × jobs planifiés crédits ; geocode : 1 crédit par lot de 10."},
        "servers": [{"url": "https://scheduler-api-test.nomadia-app.com/api", "description": "Environnement de TEST Nomadia (à utiliser)"},
                    {"url": "https://scheduler-api.nomadia-app.com/api", "description": "Production (adresse de la doc publique)"}],
        "security": [{"ApiKey": []}],
        "paths": {
            "/v1/schedule": {"post": {"operationId": "schedule", "summary": "Planifier jobs et ressources",
                "requestBody": {"required": True, "content": {"application/json": {"schema": ref("InputDataset")}}},
                "responses": {"200": _resp("Plan calculé", "OutputDataset"), **ERRS}}},
            "/v1/geocode": {"post": {"operationId": "geocode",
                "summary": "Géocoder 1 à 100 adresses (chemin /v1/geocode confirmé par l'OpenAPI officiel du 04/12)",
                "requestBody": {"required": True, "content": {"application/json": {"schema": ref("GeocodeRequest")}}},
                "responses": {"200": _resp("Résultats dans le même ordre", "GeocodeResponse"),
                              **{k: v for k, v in ERRS.items() if k not in ("422", "504")}}}},
        },
        "components": {"securitySchemes": {"ApiKey": {"type": "apiKey", "in": "header", "name": "x-api-key"}},
                       "schemas": SCHEMAS},
    }


def postman():
    def item(name, path, body_file, tests):
        with open(os.path.join(EX, body_file), encoding="utf-8") as f:
            body = f.read()
        return {"name": name, "event": [{"listen": "test", "script": {"type": "text/javascript", "exec": tests}}],
                "request": {"method": "POST", "header": [{"key": "x-api-key", "value": "{{api_key}}"},
                                                         {"key": "Content-Type", "value": "application/json"}],
                            "body": {"mode": "raw", "raw": body},
                            "url": {"raw": "{{base_url}}" + path, "host": ["{{base_url}}"], "path": path.strip("/").split("/")}}}
    ok = ["pm.test('200', () => pm.response.to.have.status(200));",
          "pm.test('plan présent', () => pm.expect(pm.response.json()).to.have.property('routes'));"]
    geo = {"name": "Géocodage", "request": {
        "method": "POST", "header": [{"key": "x-api-key", "value": "{{api_key}}"}, {"key": "Content-Type", "value": "application/json"}],
        "body": {"mode": "raw", "raw": json.dumps({"addresses": [{"address_line": "1 rue de Rivoli", "city": "Paris",
                                                                  "post_code": "75001", "country_code": "FR"}]}, indent=2)},
        "url": {"raw": "{{base_url}}/v1/geocode", "host": ["{{base_url}}"], "path": ["v1", "geocode"]}}}
    return {"info": {"name": "Nomadia Scheduler API v1 (FSM-API-Copilote)", "schema":
                     "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
                     "description": "base_url = https://scheduler-api-test.nomadia-app.com/api (environnement de TEST) ou "
                                    "http://127.0.0.1:8787/api (sandbox locale : python scripts/nomadia.py sandbox). "
                                    "api_key : clé du compte test, jamais en clair dans la collection."},
            "variable": [{"key": "base_url", "value": "https://scheduler-api-test.nomadia-app.com/api"}, {"key": "api_key", "value": ""}],
            "item": [item("Planifier — minimal", "/v1/schedule", "01_minimal.json", ok),
                     item("Planifier — compétence requise", "/v1/schedule", "02_competence_requise.json", ok), geo]}


def main():
    for name, data in (("openapi-v1.json", openapi()), ("nomadia.postman_collection.json", postman())):
        with open(os.path.join(REF, name), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        print("écrit :", os.path.join("reference", name))


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    main()
