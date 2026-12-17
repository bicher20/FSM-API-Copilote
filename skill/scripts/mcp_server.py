#!/usr/bin/env python3
"""
Serveur MCP Nomadia Scheduler — les agents IA (Claude Desktop, Claude Code, Cursor, VS Code…) appellent
directement des outils `nomadia_*`, au lieu de lancer des scripts. Python 3 stdlib, transport stdio.

Garde-fous intégrés (identiques au reste du skill) :
  * environnement de TEST par défaut (https://scheduler-api-test.nomadia-app.com/api) ; clé lue dans
    NOMADIA_TEST_API_KEY, jamais passée en argument d'outil, jamais renvoyée ;
  * tout outil qui consomme des crédits fait un ESSAI À BLANC tant que `confirm` n'est pas `true`
    (validation + coût maximum) : l'agent doit obtenir l'accord de l'utilisateur avant de confirmer ;
  * validation gratuite avant chaque appel réel ; aucune donnée écrite sur disque.

Configuration (exemple Claude Desktop / Claude Code, fichier de config MCP) :
    {"mcpServers": {"nomadia": {"command": "python",
        "args": ["/chemin/FSM-API-Copilote/skill/scripts/mcp_server.py"],
        "env": {"NOMADIA_TEST_API_KEY": "…"}}}}
Test manuel :  python mcp_server.py --self-test
"""
import csv
import io
import json
import math
import os
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_openapi  # noqa: E402
import csv_to_payload  # noqa: E402
import fit_check  # noqa: E402
import languages  # noqa: E402
import recommend_improvements as ri  # noqa: E402
import validate_payload as vp  # noqa: E402

SERVER = {"name": "nomadia-scheduler", "version": "2.12.0"}
PROTOCOL = "2025-06-18"
TEST_URL = "https://scheduler-api-test.nomadia-app.com/api"


def _base():
    return (os.environ.get("NOMADIA_BASE_URL") or TEST_URL).rstrip("/")


def _post(path, body):
    key = os.environ.get("NOMADIA_TEST_API_KEY")
    if not key:
        return None, {"code": "no_key", "error": "NOMADIA_TEST_API_KEY absente de l'environnement du serveur MCP "
                      "(clé du portail de test : https://scheduler-api-test.nomadia-app.com/dashboard/cles-api)."}
    req = urllib.request.Request(_base() + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "x-api-key": key,
                                          "User-Agent": "FSM-API-Copilote MCP"})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {}
    except (urllib.error.URLError, OSError) as e:
        return 0, {"code": "network", "error": f"serveur injoignable : {getattr(e, 'reason', e)}"}


def _recs(recs):
    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    return [f"[{r['priority']}] {r['finding']} → {r['action']}" for r in sorted(recs, key=lambda r: order.get(r["priority"], 9))]


def _cost(payload):
    return 5 + len(payload.get("resources") or []) * len(payload.get("jobs") or [])


# ---------------------------------------------------------------- outils
def t_validate(a):
    p = a["payload"]
    errors, warnings = vp.validate(p)
    out = {"valid": not errors, "errors": errors, "warnings": warnings,
           "max_cost_credits": _cost(p) if isinstance(p, dict) else None}
    if not errors:
        out["recommendations"] = _recs(ri.recommend_from_payload(p))
    return out


def t_schedule(a):
    p = a["payload"]
    errors, warnings = vp.validate(p)
    if errors:
        return {"called": False, "reason": "payload invalide (aucun crédit consommé)", "errors": errors}
    if not a.get("confirm"):
        return {"called": False, "dry_run": True, "max_cost_credits": _cost(p), "server": _base(), "warnings": warnings,
                "next": "Montre ce coût maximum à l'utilisateur ; rappelle l'outil avec confirm=true seulement après son accord."}
    st, body = _post("/v1/schedule", p)
    if st != 200:
        return {"called": True, "ok": False, "http_status": st, "code": body.get("code"), "error": body.get("error"),
                "details": body.get("details"), "note": "aucun crédit n'est débité sur une erreur"}
    return {"called": True, "ok": True, "summary": body.get("summary"), "usage": body.get("usage"),
            "unallocated_job_reasons": body.get("unallocated_job_reasons"),
            "recommendations": _recs(ri.recommend_from_response(body, p)), "response": body}


def t_geocode(a):
    addrs = a["addresses"]
    if not isinstance(addrs, list) or not 1 <= len(addrs) <= 100:
        return {"called": False, "error": "addresses : liste de 1 à 100 adresses"}
    cost = math.ceil(len(addrs) / 10)
    if not a.get("confirm"):
        return {"called": False, "dry_run": True, "cost_credits": cost,
                "next": "Rappelle avec confirm=true après accord de l'utilisateur."}
    st, body = _post("/v1/geocode", {"addresses": addrs})
    return {"called": True, "ok": st == 200, "http_status": st, **({"results": body.get("results"), "usage": body.get("usage")}
                                                                    if st == 200 else {"code": body.get("code"), "error": body.get("error")})}


def t_explain(a):
    return {"recommendations": _recs(ri.recommend_from_response(a["response"], a.get("payload") or {}))}


def t_csv(a):
    def rows(text):
        sample = text[:2000]
        delim = ";" if sample.count(";") > sample.count(",") else ","
        return [{(k or "").strip().lower(): (v or "").strip() for k, v in r.items()}
                for r in csv.DictReader(io.StringIO(text.lstrip("﻿")), delimiter=delim)]
    try:
        payload = csv_to_payload.build(rows(a["jobs_csv"]), rows(a["resources_csv"]), a.get("tz") or csv_to_payload.DEFAULT_TZ,
                                       a.get("optimization_goal"))
    except csv_to_payload.CsvError as e:
        return {"ok": False, "error": str(e)}
    errors, warnings = vp.validate(payload)
    return {"ok": not errors, "payload": payload, "errors": errors, "warnings": warnings}


def t_fit(a):
    level, reasons = fit_check.verdict(a.get("answers") or {})
    return {"level": ["v1", "v1_with_adaptations", "full_offer"][level], "text": fit_check.render(level, reasons)}


def t_schema(a):
    sch = build_openapi.openapi()["components"]["schemas"]
    name = a.get("entity")
    if not name:
        return {"entities": sorted(sch)}
    m = {k.lower(): k for k in sch}
    k = m.get(str(name).lower())
    return {"entity": k, "schema": sch[k]} if k else {"error": f"inconnu : {name}", "entities": sorted(sch)}


def t_snippet(a):
    lang = languages.normalize(a.get("language"))
    if not lang:
        return {"error": f"langage non pris en charge : {a.get('language')}", "available": list(languages.LANGS),
                "hint": "pour un autre langage : générer un client depuis reference/openapi-v1.json"}
    d = languages.LANGS[lang]
    files = {}
    for rel, path in zip(d["files"], languages.snippet_paths(lang)):
        with open(path, encoding="utf-8") as f:
            files[rel] = f.read()
    return {"language": lang, "label": d["label"], "run": d["run"], "dependencies": d["deps"],
            "integration": d["ecosystem"], "generated_adapter": d["adapter"], "files": files}


def t_updates(a):
    import check_updates
    r = check_updates.check(force=bool(a.get("force")))
    return dict(r, summary=check_updates.lines(r))


ANY = {"type": "object", "description": "Payload JSON de l'API v1 (jobs, resources, locations…)"}
TOOLS = {
    "nomadia_validate": (t_validate, "Valide GRATUITEMENT un payload Scheduler API v1 (champs, ids, compétences, limites) et "
                         "donne le coût maximum et des recommandations. À appeler avant tout nomadia_schedule.",
                         {"type": "object", "properties": {"payload": ANY}, "required": ["payload"]}),
    "nomadia_schedule": (t_schedule, "Planifie jobs et ressources sur l'environnement de TEST Nomadia. Sans confirm=true : essai "
                         "à blanc (coût maximum, rien n'est envoyé). Avec confirm=true (après accord explicite de "
                         "l'utilisateur) : appel réel, consomme des crédits.",
                         {"type": "object", "properties": {"payload": ANY, "confirm": {"type": "boolean", "default": False}},
                          "required": ["payload"]}),
    "nomadia_geocode": (t_geocode, "Géocode 1 à 100 adresses (1 crédit par lot de 10). Essai à blanc sans confirm=true.",
                        {"type": "object", "properties": {
                            "addresses": {"type": "array", "items": {"type": "object"}, "description":
                                          "objets {id, address_line, city, post_code, country_code…}"},
                            "confirm": {"type": "boolean", "default": False}}, "required": ["addresses"]}),
    "nomadia_explain_plan": (t_explain, "Explique un plan renvoyé par l'API : jobs non planifiés et cause probable, trajets, "
                             "retards, crédits. Gratuit.",
                             {"type": "object", "properties": {"response": {"type": "object"}, "payload": ANY},
                              "required": ["response"]}),
    "nomadia_csv_to_payload": (t_csv, "Convertit deux CSV (interventions, techniciens) en payload v1 validé. Gratuit.",
                               {"type": "object", "properties": {"jobs_csv": {"type": "string"},
                                                                 "resources_csv": {"type": "string"},
                                                                 "tz": {"type": "string", "default": "Europe/Paris",
                                                                        "description": "fuseau des heures du CSV (heure d'été gérée) ou décalage fixe +01:00"},
                                                                 "optimization_goal": {"type": "string"}},
                                "required": ["jobs_csv", "resources_csv"]}),
    "nomadia_fit_check": (t_fit, "Dit si le besoin relève de l'API v1 self-service ou de l'offre complète Nomadia. Clés "
                          "booléennes : binome, stock, ordre, dispo_multiple, plus_50, plus_2000, sans_gps, temps_reel, prio_rdv.",
                          {"type": "object", "properties": {"answers": {"type": "object"}}, "required": ["answers"]}),
    "nomadia_code_snippet": (t_snippet, "Renvoie le client Nomadia prêt à l'emploi dans le langage du projet (python, "
                             "javascript, typescript, java, csharp, php, go, ruby, shell, powershell ; kotlin -> java) "
                             "avec la commande pour le lancer et les conseils d'intégration propres à l'écosystème "
                             "(Spring, ASP.NET, Laravel, Rails…). Toujours répondre dans le langage de l'utilisateur.",
                             {"type": "object", "properties": {"language": {"type": "string"}}, "required": ["language"]}),
    "nomadia_schema": (t_schema, "Référence des champs de l'API v1 (sans argument : liste des entités).",
                       {"type": "object", "properties": {"entity": {"type": "string"}}}),
    "nomadia_check_updates": (t_updates, "Dit si une version plus récente du skill existe (et ce qu'elle apporte) et si la "
                              "doc publique du Scheduler API a changé depuis cette version. Lecture seule, sans clé ; "
                              "une vérification par 24 h (force=true pour ignorer le cache).",
                              {"type": "object", "properties": {"force": {"type": "boolean", "default": False}}}),
}


# ---------------------------------------------------------------- protocole
def handle(msg):
    mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
    if mid is None:
        return None  # notification
    if method == "initialize":
        result = {"protocolVersion": params.get("protocolVersion") or PROTOCOL, "capabilities": {"tools": {}},
                  "serverInfo": SERVER,
                  "instructions": "Outils Nomadia Scheduler (environnement de TEST). Toujours nomadia_validate avant "
                                  "nomadia_schedule ; ne jamais passer confirm=true sans l'accord explicite de l'utilisateur."}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": [{"name": n, "description": d, "inputSchema": s} for n, (_, d, s) in TOOLS.items()]}
    elif method == "tools/call":
        name = params.get("name")
        if name not in TOOLS:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"outil inconnu : {name}"}}
        try:
            out = TOOLS[name][0](params.get("arguments") or {})
            is_err = bool(out.get("errors")) or out.get("ok") is False
            result = {"content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False, indent=2)}],
                      "structuredContent": out, "isError": is_err}
        except KeyError as e:
            result = {"content": [{"type": "text", "text": f"argument manquant : {e}"}], "isError": True}
        except Exception as e:  # noqa: BLE001 — un outil ne doit jamais faire tomber le serveur
            result = {"content": [{"type": "text", "text": f"{type(e).__name__}: {e}"}], "isError": True}
    else:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"méthode inconnue : {method}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def serve(stdin=sys.stdin, stdout=sys.stdout):
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            stdout.write(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "JSON invalide"}}) + "\n")
            stdout.flush()
            continue
        for m in (msg if isinstance(msg, list) else [msg]):
            resp = handle(m)
            if resp is not None:
                stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                stdout.flush()


def self_test():
    ex = json.load(open(os.path.join(os.path.dirname(HERE), "examples", "01_minimal.json"), encoding="utf-8"))
    r = handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "nomadia_validate", "arguments": {"payload": ex}}})
    print(r["result"]["content"][0]["text"][:600])
    print(f"\n{len(TOOLS)} outils : {', '.join(TOOLS)}")


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    if {"-h", "--help"} & set(sys.argv[1:]):
        print("Serveur MCP Nomadia (stdio) pour agents IA : `nomadia mcp` (ou `nomadia-mcp`) à déclarer dans le client MCP.\n"
              "  --self-test   vérifie le serveur sans client MCP\n"
              "  Variable : NOMADIA_TEST_API_KEY (vrais appels seulement ; validation, CSV, schéma : sans clé)\n"
              f"Outils : {', '.join(TOOLS)}")
        sys.exit(0)
    self_test() if "--self-test" in sys.argv else serve()
