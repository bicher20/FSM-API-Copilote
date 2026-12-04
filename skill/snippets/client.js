/**
 * Client minimal pour le Scheduler API de Nomadia (Node.js / navigateur avec fetch) — API v1.
 * Point de départ à adapter — pas une lib officielle.
 *
 * Valider d'abord le payload avec le script complet (gratuit) :
 *   python3 scripts/doctor.py payload.json
 */

// Environnement de TEST Nomadia par défaut (surchargeable via NOMADIA_BASE_URL).
// Clé : NOMADIA_TEST_API_KEY. Démo : node client.js payload.json
const BASE_URL = (
  (typeof process !== "undefined" && process.env && process.env.NOMADIA_BASE_URL) ||
  "https://scheduler-api-test.nomadia-app.com/api"
).replace(/\/+$/, "");

// Codes d'erreur de la doc (champ `code` du corps JSON). Ne pas parser `error` (texte humain).
// Aucun crédit n'est débité sur une erreur.
const ERROR_HINTS = {
  invalid_request: "requête invalide — champ inconnu ou id non référencé ; voir body.details",
  too_many_jobs: "plus de 2000 jobs par requête — découper en lots",
  too_many_resources: "plus de 50 ressources par requête — découper",
  invalid_api_key: "clé API manquante, inconnue ou révoquée (header x-api-key)",
  trial_no_credits: "essai sans crédits restants",
  no_credits: "plus de crédits",
  account_blocked: "compte bloqué",
  trial_expired: "période d'essai terminée",
  result_too_large: "plan trop volumineux pour être renvoyé — réduire jobs/ressources",
  engine_error: "le moteur n'a pas pu traiter la requête",
  engine_timeout: "le moteur n'a pas répondu à temps (jusqu'à ~45 s sur les plus gros plans)",
  geocoding_unavailable: "service de géocodage indisponible",
};

class NomadiaApiError extends Error {
  constructor(status, body) {
    const code = body && typeof body === "object" ? body.code : undefined;
    super(`Nomadia API ${status} ${code || ""}: ${ERROR_HINTS[code] || "erreur inattendue"}`);
    this.status = status;
    this.code = code;
    this.body = body;
  }
}

// On ne réessaie que sur les pannes transitoires (502/504) et les erreurs réseau. JAMAIS sur
// 400/401/402/403/422 : erreurs de payload ou de compte, réessayer ne corrige rien.
const RETRYABLE_STATUS = new Set([502, 504]);

async function withRetry(fn, { retries = 2, baseDelayMs = 1000 } = {}) {
  let lastErr;
  for (let attempt = 0; attempt <= retries; attempt++) {
    try {
      return await fn();
    } catch (err) {
      lastErr = err;
      const retryable = err instanceof NomadiaApiError ? RETRYABLE_STATUS.has(err.status) : true;
      if (!retryable || attempt === retries) throw err;
      await new Promise((r) => setTimeout(r, baseDelayMs * 2 ** attempt));
    }
  }
  throw lastErr;
}

async function post(path, apiKey, body) {
  return withRetry(async () => {
    const res = await fetch(`${BASE_URL}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "x-api-key": apiKey },
      body: JSON.stringify(body),
    });
    const json = await res.json().catch(() => null);
    if (!res.ok) throw new NomadiaApiError(res.status, json);
    return json;
  });
}

/**
 * POST /v1/schedule — coût : 5 + (ressources x jobs planifiés) crédits.
 * @param {string} apiKey
 * @param {object} payload - schéma : skill/reference/entities.md
 * @returns {Promise<{summary, routes, unallocated_job_reasons, usage}>}
 */
function scheduleRequest(apiKey, payload) {
  return post("/v1/schedule", apiKey, payload);
}

/**
 * POST /v1/geocode (la page geocode de la doc écrit /api/geocode sans /v1 — repli ci-dessous).
 * @param {Array<{id?:string, address_line?:string, city?:string, post_code?:string, country_code?:string}>} addresses
 *   1 à 100 par appel, au moins un de address_line/city/post_code par adresse. 1 crédit par lot de 10.
 */
async function geocodeRequest(apiKey, addresses) {
  if (addresses.length < 1 || addresses.length > 100) {
    throw new Error("geocodeRequest: entre 1 et 100 adresses par appel — découpe en lots");
  }
  try {
    return await post("/v1/geocode", apiKey, { addresses });
  } catch (err) {
    if (!(err instanceof NomadiaApiError) || err.status !== 404) throw err;
    return post("/geocode", apiKey, { addresses });
  }
}

/** Validation locale allégée — voir scripts/validate_payload.py pour la version complète. */
function validatePayload(payload) {
  const errors = [];
  const locIds = new Set((payload.locations || []).map((l) => l.id));
  const jobTypeIds = new Set([...(payload.job_types || []).map((t) => t.id), "low", "normal", "high", "critical"]);
  const resTypeIds = new Set([...(payload.resource_types || []).map((t) => t.id), "low", "standard", "high"]);

  for (const job of payload.jobs || []) {
    if (!locIds.has(job.location_id)) errors.push(`job ${job.id}: location_id "${job.location_id}" absent de locations[]`);
    if (job.priority && !jobTypeIds.has(job.priority)) errors.push(`job ${job.id}: priority "${job.priority}" absente de job_types[]`);
    for (const f of ["duration", "time_window"]) if (!(f in job)) errors.push(`job ${job.id}: ${f} obligatoire`);
  }
  for (const resource of payload.resources || []) {
    if (resource.cost_level && !resTypeIds.has(resource.cost_level)) {
      errors.push(`resource ${resource.id}: cost_level "${resource.cost_level}" absent de resource_types[]`);
    }
    for (const shift of resource.shifts || []) {
      if (!(new Date(shift.start) < new Date(shift.end))) errors.push(`resource ${resource.id}: shift avec start >= end (champs start/end, ISO 8601)`);
    }
  }
  return errors;
}

/** Nomadia si tout va bien, sinon l'ancienne logique : l'application ne casse jamais à cause de l'API. */
async function scheduleOrFallback(apiKey, payload, legacy, onError) {
  try { return await scheduleRequest(apiKey, payload); } catch (e) { if (onError) onError(e); return legacy(); }
}

module.exports = { scheduleRequest, geocodeRequest, validatePayload, scheduleOrFallback, NomadiaApiError };

// --- démo en ligne de commande (même sortie dans tous les langages) ---
if (typeof require !== "undefined" && require.main === module && process.argv[2]) {
  (async () => {
    const key = process.env.NOMADIA_TEST_API_KEY;
    if (!key) { console.log("ERREUR — HTTP 0 code=no_key"); process.exit(2); }
    try {
      const plan = await scheduleRequest(key, JSON.parse(require("fs").readFileSync(process.argv[2], "utf8")));
      console.log(`OK — jobs planifiés : ${plan.summary.jobs_allocated}/${plan.summary.jobs_submitted} ; crédits : ${plan.usage.credits_consumed}`);
    } catch (e) {
      console.log(`ERREUR — HTTP ${e.status || 0} code=${e.code || "network"}`); process.exit(1);
    }
  })();
}
