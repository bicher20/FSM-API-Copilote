"""Point d'entrée unique : schedule(jobs, resources, legacy=...).

Modes (variable NOMADIA_MODE) :
  off     (défaut) -> exécute SEULEMENT l'ancienne logique. Aucun appel réseau. Comportement inchangé.
  shadow  -> exécute l'ancienne logique et RENVOIE son résultat ; l'API Nomadia est appelée en parallèle
             (thread d'arrière-plan), comparée, journalisée. Rien n'est appliqué, rien ne peut casser.
  on      -> renvoie le plan Nomadia (converti par adapters.neutral_to_client) ; au moindre échec
             (réseau, délai, erreur API, payload invalide, crédits) -> REPLI sur l'ancienne logique.

Environnement (NOMADIA_ENV) : "test" (défaut) ou "prod".
  test -> lit NOMADIA_TEST_API_KEY uniquement. La clé de prod n'est jamais lue.
  prod -> exige NOMADIA_CONFIRM_PROD=yes ET NOMADIA_PROD_API_KEY ; sinon repli sur l'ancienne logique.
"""
import json
import os
import threading
import time
from datetime import datetime, timezone

from . import adapters, client, mapper

_HERE = os.path.dirname(os.path.abspath(__file__))
_pending = []
DEFAULT_URL = "https://scheduler-api-test.nomadia-app.com/api"  # environnement de TEST Nomadia
PROD_URL = "https://scheduler-api.nomadia-app.com/api"  # production (adresse de la doc publique)


def _cfg():
    env = os.environ.get("NOMADIA_ENV", "test").lower()
    return {"mode": os.environ.get("NOMADIA_MODE", "off").lower(), "env": env,
            "url": os.environ.get("NOMADIA_BASE_URL") or (PROD_URL if env == "prod" else DEFAULT_URL),
            "timeout": float(os.environ.get("NOMADIA_TIMEOUT", "50")),
            "log": os.environ.get("NOMADIA_LOG", "nomadia_shadow.jsonl"),
            "test_plans": {p.strip() for p in os.environ.get("NOMADIA_TEST_PLANS", "trial,sandbox,test,partner").split(",")}}


def _key(cfg):
    if cfg["env"] == "prod":
        if os.environ.get("NOMADIA_CONFIRM_PROD") != "yes":
            raise client.NomadiaUnavailable("NOMADIA_ENV=prod sans NOMADIA_CONFIRM_PROD=yes : appel refusé")
        k = os.environ.get("NOMADIA_PROD_API_KEY")
    else:
        k = os.environ.get("NOMADIA_TEST_API_KEY")
    if not k:
        raise client.NomadiaUnavailable(f"clé API absente pour NOMADIA_ENV={cfg['env']} "
                                        f"({'NOMADIA_PROD_API_KEY' if cfg['env'] == 'prod' else 'NOMADIA_TEST_API_KEY'})")
    return k


def _log(cfg, rec):
    rec = {"ts": datetime.now(timezone.utc).isoformat(), "env": cfg["env"], **rec}
    try:
        with open(cfg["log"], "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
    except OSError:
        pass


def _call_nomadia(jobs, resources, cfg):
    """-> plan neutre. Lève NomadiaUnavailable / MappingError ; l'appelant décide du repli."""
    with open(os.path.join(_HERE, "mapping.json"), encoding="utf-8") as f:
        m = json.load(f)
    payload, skipped, reverse = mapper.build_payload(jobs, resources, m)
    if not payload["jobs"] or not payload["resources"]:
        raise client.NomadiaUnavailable(f"rien à envoyer après mapping ({len(skipped)} éléments écartés)")
    try:  # validation gratuite avant tout appel (fichier copié par generate_adapter.py)
        from . import _validate
        errors, _warn = _validate.validate(payload)
        if errors:
            raise client.NomadiaUnavailable("payload invalide : " + " | ".join(errors[:3]))
    except ImportError:
        pass
    extra = {}
    fail = os.environ.get("NOMADIA_SANDBOX_FAIL")
    if fail and ("127.0.0.1" in cfg["url"] or "localhost" in cfg["url"]):  # jamais vers l'API réelle
        extra["x-sandbox-fail"] = fail
    resp = client.post(cfg["url"], "/v1/schedule", _key(cfg), payload, cfg["timeout"], extra)
    plan = mapper.parse_plan(resp, reverse)
    plan["skipped_inputs"] = skipped
    plan_name = (plan["usage"] or {}).get("plan")
    if cfg["env"] == "test" and plan_name and plan_name not in cfg["test_plans"]:
        plan["warning"] = f"NOMADIA_ENV=test mais plan={plan_name!r} : la clé de test est-elle bien un compte d'essai ?"
    return plan


def _compare(legacy_result, plan):
    neutral = None
    try:
        neutral = adapters.legacy_to_neutral(legacy_result)
    except Exception as e:  # noqa: BLE001 — la comparaison ne doit jamais faire échouer l'appli
        return {"comparison": "indisponible", "why": f"legacy_to_neutral a échoué : {e}"}
    if not neutral:
        return {"comparison": "indisponible", "why": "legacy_to_neutral non implémenté dans adapters.py"}
    a = {x["job_id"]: x["resource_id"] for x in neutral["assignments"]}
    b = {x["job_id"]: x["resource_id"] for x in plan["assignments"]}
    common = set(a) & set(b)
    return {"comparison": "ok", "legacy_allocated": len(a), "nomadia_allocated": len(b),
            "same_resource_rate": round(sum(1 for j in common if a[j] == b[j]) / len(common), 3) if common else None,
            "only_legacy": sorted(set(a) - set(b))[:50], "only_nomadia": sorted(set(b) - set(a))[:50]}


def _shadow_worker(jobs, resources, legacy_result, cfg):
    t0 = time.time()
    try:
        plan = _call_nomadia(jobs, resources, cfg)
        _log(cfg, {"mode": "shadow", "ok": True, "latency_s": round(time.time() - t0, 2), "kpis": plan["kpis"],
                   "credits": (plan["usage"] or {}).get("credits_consumed"), "plan": (plan["usage"] or {}).get("plan"),
                   "unassigned": len(plan["unassigned"]),
                   "skipped_inputs": plan["skipped_inputs"][:20], "warning": plan.get("warning"),
                   **_compare(legacy_result, plan)})
    except Exception as e:  # noqa: BLE001
        _log(cfg, {"mode": "shadow", "ok": False, "latency_s": round(time.time() - t0, 2),
                   "error": f"{type(e).__name__}: {e}", "code": getattr(e, "code", None)})


def schedule(jobs, resources, legacy=None):
    """À appeler À LA PLACE de l'ancienne planification. `legacy` : fonction sans argument qui exécute
    l'ancienne logique et renvoie son résultat habituel (lambda: ancien_planificateur(jobs, resources))."""
    cfg = _cfg()
    if cfg["mode"] != "on" and legacy is None:
        raise RuntimeError("schedule(): passer legacy=... (ancienne logique) tant que NOMADIA_MODE != on")
    if cfg["mode"] not in ("shadow", "on"):
        return legacy()
    if cfg["mode"] == "shadow":
        result = legacy()
        snap_j, snap_r = list(jobs), list(resources)  # copie : l'appli peut muter ses listes ensuite
        th = threading.Thread(target=_shadow_worker, args=(snap_j, snap_r, result, cfg), daemon=True)
        _pending.append(th)
        th.start()
        return result
    # mode on
    try:
        plan = _call_nomadia(jobs, resources, cfg)
        _log(cfg, {"mode": "on", "ok": True, "kpis": plan["kpis"], "unassigned": len(plan["unassigned"]),
                   "credits": (plan["usage"] or {}).get("credits_consumed"), "plan": (plan["usage"] or {}).get("plan"),
                   "warning": plan.get("warning")})
        return adapters.neutral_to_client(plan)
    except Exception as e:  # noqa: BLE001
        _log(cfg, {"mode": "on", "ok": False, "fallback": legacy is not None,
                   "error": f"{type(e).__name__}: {e}", "code": getattr(e, "code", None)})
        if legacy is None:
            raise
        return legacy()


def shadow_join(timeout=60):
    """Attend la fin des comparaisons en arrière-plan (tests, arrêt propre)."""
    for th in list(_pending):
        th.join(timeout)
    _pending.clear()


def status():
    c = _cfg()
    return {"mode": c["mode"], "env": c["env"], "url": c["url"], "log": c["log"],
            "key_present": bool(os.environ.get("NOMADIA_PROD_API_KEY" if c["env"] == "prod" else "NOMADIA_TEST_API_KEY"))}
