#!/usr/bin/env python3
"""
Test réel contre l'API Nomadia, sur le COMPTE TEST — la preuve que le skill parle bien à l'API.

Trois appels, ~8 crédits par passage :
  1. POST /v1/schedule avec un petit payload valide (2 jobs, 1 ressource, dates de la semaine prochaine)
     -> 200, réponse conforme au schéma OutputDataset du skill, jobs planifiés, crédits = 5 + 1 × jobs planifiés ;
  2. POST /v1/schedule avec un champ inconnu -> 400 `invalid_request` (gratuit : vérifie le rejet des champs inconnus) ;
  3. POST /v1/geocode avec une adresse -> 200, `results` + `usage` (1 crédit).

Clé : NOMADIA_TEST_API_KEY uniquement (jamais la clé de production). Sans clé : le script s'arrête proprement.

Usage :
    python3 live_check.py                  # appels réels
    python3 live_check.py --md rapport.md  # + rapport Markdown (GitHub Action)
    python3 live_check.py --save-dir out/  # enregistre les réponses (données de test uniquement)
    python3 live_check.py --examples       # + envoie TOUS les exemples du skill (environ 1 600 crédits)
    options : --base-url URL (défaut NOMADIA_BASE_URL ou l'API réelle)
Codes de sortie : 0 = tout conforme, 1 = écart, 2 = pas de clé.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_openapi  # noqa: E402
import validate_payload as vp  # noqa: E402

DEFAULT_URL = "https://scheduler-api-test.nomadia-app.com/api"


def next_monday():
    d = date.today() + timedelta(days=1)
    while d.weekday() != 0:
        d += timedelta(days=1)
    return d.isoformat()


def payload(day):
    t = lambda h: f"{day}T{h}:00+01:00"  # noqa: E731
    return {
        "locations": [{"id": "DEPOT", "latitude": 48.8566, "longitude": 2.3522},
                      {"id": "LOC-1", "latitude": 48.8738, "longitude": 2.2950},
                      {"id": "LOC-2", "latitude": 48.8462, "longitude": 2.3372}],
        "resources": [{"id": "RES-1", "start_location_id": "DEPOT", "end_location_id": "DEPOT",
                       "shifts": [{"start": t("08:00"), "end": t("18:00")}]}],
        "jobs": [{"id": "JOB-1", "location_id": "LOC-1", "duration": "PT30M",
                  "time_window": {"earliest_start": t("08:00"), "latest_start": t("16:00")}},
                 {"id": "JOB-2", "location_id": "LOC-2", "duration": "PT30M",
                  "time_window": {"earliest_start": t("08:00"), "latest_start": t("16:00")}}],
    }


def post(base, path, key, body, timeout=60):
    """Comme les clients : une seule nouvelle tentative, et seulement sur 502/504 ou une erreur réseau."""
    st, data = _post_once(base, path, key, body, timeout)
    if st in (0, 502, 504):
        time.sleep(2)
        st, data = _post_once(base, path, key, body, timeout)
    return st, data


# En-têtes où l'API peut renvoyer l'identifiant de la requête (journalisation côté moteur en cours) :
# à donner au support pour qu'il rejoue un cas en échec.
REQUEST_ID_HEADERS = ("x-request-id", "request-id", "x-correlation-id", "x-amzn-requestid", "x-amz-request-id")
LAST_REQUEST_ID = {"id": None}


def request_id(headers):
    """Identifiant de requête renvoyé par l'API, s'il existe (sinon None)."""
    if not headers:
        return None
    for h in REQUEST_ID_HEADERS:
        v = headers.get(h)
        if v:
            return v.strip()
    return None


def _post_once(base, path, key, body, timeout=60):
    req = urllib.request.Request(base.rstrip("/") + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "x-api-key": key,
                                          "User-Agent": "FSM-API-Copilote live_check"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            LAST_REQUEST_ID["id"] = request_id(r.headers)
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        LAST_REQUEST_ID["id"] = request_id(e.headers)
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {}
    except (urllib.error.URLError, OSError) as e:  # DNS, réseau, délai : rapporté, jamais un plantage
        return 0, {"code": "network", "details": f"serveur injoignable : {getattr(e, 'reason', e)}"}


TYPES = {"string": lambda v: isinstance(v, str), "boolean": lambda v: isinstance(v, bool),
         "integer": lambda v: isinstance(v, int) and not isinstance(v, bool) or (isinstance(v, float) and v.is_integer()),
         "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
         "array": lambda v: isinstance(v, list), "object": lambda v: isinstance(v, dict)}


def shape_errors(obj, schema_name, schemas, path="réponse"):
    """Champs renvoyés par l'API que le schéma du skill ne connaît pas (récursif, objets et listes)."""
    errs = []
    sch = schemas[schema_name]
    props = sch.get("properties", {})
    if not isinstance(obj, dict):
        return [f"{path} : objet attendu"]
    for k, v in obj.items():
        if k not in props:
            errs.append(f"{path}.{k} : champ renvoyé par l'API, inconnu du skill")
            continue
        p = props[k]
        want = p.get("type")
        if v is not None and want in TYPES and not TYPES[want](v):
            errs.append(f"{path}.{k} : type {type(v).__name__} renvoyé, le skill attend {want}"
                        + (f" ({p['format']})" if p.get("format") else ""))
            continue
        ref = p.get("$ref") or p.get("items", {}).get("$ref")
        if ref:
            sub = ref.rsplit("/", 1)[1]
            if "properties" not in schemas[sub]:
                continue  # énumération
            items = v if isinstance(v, list) else [v]
            for i, it in enumerate(items[:20]):
                if it is not None:
                    errs += shape_errors(it, sub, schemas, f"{path}.{k}[{i}]" if isinstance(v, list) else f"{path}.{k}")
    return errs


def run(base, key, save_dir=None):
    schemas = build_openapi.openapi()["components"]["schemas"]
    results = []  # (nom, ok, détail)
    p = payload(next_monday())
    assert not vp.validate(p)[0], "payload de test invalide"

    st, body = post(base, "/v1/schedule", key, p)
    if save_dir:
        os.makedirs(save_dir, exist_ok=True)
        with open(os.path.join(save_dir, "schedule_response.json"), "w", encoding="utf-8") as f:
            json.dump(body, f, ensure_ascii=False, indent=2)
    if st != 200:
        results.append(("schedule 200", False, f"HTTP {st} {body.get('code', '')} {str(body.get('details', ''))[:300]}"))
    else:
        shape = shape_errors(body, "OutputDataset", schemas)
        results.append(("schedule : forme de la réponse = schéma du skill", not shape, "; ".join(shape[:10]) or "conforme"))
        s, u = body.get("summary", {}), body.get("usage", {})
        alloc = s.get("jobs_allocated")
        results.append(("schedule : jobs planifiés", alloc == 2, f"{alloc}/2 (non planifiés : {body.get('unallocated_job_reasons')})"))
        exp = 5 + 1 * (alloc or 0)
        results.append(("schedule : crédits = 5 + ressources × jobs planifiés", u.get("credits_consumed") == exp,
                        f"consommés {u.get('credits_consumed')}, attendu {exp} ; plan={u.get('plan')} ; solde={u.get('credit_balance')}"))

    bad = dict(p, champ_inconnu=1)
    st, body = post(base, "/v1/schedule", key, bad)
    results.append(("champ inconnu rejeté (400 invalid_request)", st == 400 and body.get("code") == "invalid_request",
                    f"HTTP {st} code={body.get('code')}"))

    st, body = post(base, "/v1/geocode", key, {"addresses": [{"id": "A1", "address_line": "1 rue de Rivoli",
                                                               "city": "Paris", "post_code": "75001", "country_code": "FR"}]})
    if save_dir:
        with open(os.path.join(save_dir, "geocode_response.json"), "w", encoding="utf-8") as f:
            json.dump(body, f, ensure_ascii=False, indent=2)
    if st != 200:
        results.append(("geocode /v1/geocode 200", False, f"HTTP {st} {body.get('code', '')}"))
    else:
        shape = shape_errors(body, "GeocodeResponse", schemas)
        r0 = (body.get("results") or [{}])[0]
        results.append(("geocode : forme de la réponse = schéma du skill", not shape, "; ".join(shape[:10]) or "conforme"))
        results.append(("geocode : adresse trouvée", bool(r0.get("found")),
                        f"found={r0.get('found')} score={r0.get('score')} quality={r0.get('quality')}"))
    return results


def run_examples(base, key):
    """Envoie chaque exemple du skill à l'API réelle : prouve que ce qu'on montre aux prospects passe vraiment."""
    root = os.path.join(os.path.dirname(HERE), "examples")
    files = sorted(f for f in os.listdir(root) if f.endswith(".json")) + \
        sorted(os.path.join("secteurs", f) for f in os.listdir(os.path.join(root, "secteurs")) if f.endswith(".json"))
    out = []
    for f in files:
        with open(os.path.join(root, f), encoding="utf-8") as fh:
            p = json.load(fh)
        st, body = post(base, "/v1/schedule", key, p, timeout=120)
        if st == 200:
            s = body.get("summary", {})
            reasons = sorted({u.get("unallocated_reason") for u in body.get("unallocated_job_reasons", [])})
            out.append((f"exemple {f}", True, f"{s.get('jobs_allocated')}/{s.get('jobs_submitted')} planifiés"
                        + (f" ; non planifiés : {', '.join(reasons)}" if reasons else "")
                        + f" ; {body.get('usage', {}).get('credits_consumed')} crédits"))
        else:
            out.append((f"exemple {f}", False, f"HTTP {st} {body.get('code', '')} {str(body.get('details', ''))[:200]}"))
    return out


def render(results, base, md=False):
    ok = all(r[1] for r in results)
    who = "L'API Nomadia (environnement de test)" if base.rstrip("/") == DEFAULT_URL else f"Le serveur {base}"
    head = f"✅ {who} répond exactement comme le skill l'attend." if ok else f"❌ Écart entre {who} et le skill."
    out = (["# Test réel Nomadia (compte test)", "", head, "", f"Serveur : `{base}`", "",
            "| Vérification | Résultat | Détail |", "|---|---|---|"] if md else [head, f"Serveur : {base}"])
    for name, good, detail in results:
        out.append(f"| {name} | {'✅' if good else '❌'} | {detail} |" if md else f"  {'OK ' if good else 'KO '} {name} — {detail}")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description="Test réel sur le compte test Nomadia.")
    ap.add_argument("--base-url", default=os.environ.get("NOMADIA_BASE_URL") or DEFAULT_URL)
    ap.add_argument("--md")
    ap.add_argument("--save-dir")
    ap.add_argument("--examples", action="store_true", help="envoie aussi tous les exemples du skill (plus de crédits)")
    a = ap.parse_args()
    key = os.environ.get("NOMADIA_TEST_API_KEY")
    if not key:
        print("NOMADIA_TEST_API_KEY absente : test réel non lancé (clé du compte TEST uniquement).")
        if a.md:
            with open(a.md, "w", encoding="utf-8") as f:
                f.write("# Test réel Nomadia\n\nSecret `NOMADIA_TEST_API_KEY` absent : test non lancé.\n")
        return 2
    results = run(a.base_url, key, a.save_dir)
    if a.examples:
        results += run_examples(a.base_url, key)
    report = render(results, a.base_url, md=bool(a.md))
    print(render(results, a.base_url))
    if a.md:
        with open(a.md, "w", encoding="utf-8") as f:
            f.write(report + "\n")
    return 0 if all(r[1] for r in results) else 1


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    sys.exit(main())
