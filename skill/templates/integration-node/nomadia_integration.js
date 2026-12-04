'use strict';
/**
 * Intégration Nomadia Scheduler API (Node >= 18, aucune dépendance) — générée par generate_adapter.py.
 * Modes NOMADIA_MODE : off (défaut, ancienne logique seule) | shadow (ancienne logique renvoyée, API appelée
 * en arrière-plan et comparée) | on (plan Nomadia, REPLI automatique sur l'ancienne logique si échec).
 * NOMADIA_ENV : test (défaut ; lit NOMADIA_TEST_API_KEY uniquement) | prod (exige NOMADIA_CONFIRM_PROD=yes
 * et NOMADIA_PROD_API_KEY). Autres : NOMADIA_BASE_URL, NOMADIA_TIMEOUT (s, défaut 50), NOMADIA_LOG,
 * NOMADIA_TEST_PLANS, NOMADIA_SANDBOX_FAIL (honoré seulement vers localhost).
 * Usage : const plan = await schedule(jobs, resources, { legacy: () => ancienPlanificateur(jobs, resources) });
 */
const fs = require('fs');

const MAPPING = /*__MAPPING__*/null;
const DEFAULT_URL = 'https://scheduler-api-test.nomadia-app.com/api'; // environnement de TEST Nomadia
const PROD_URL = 'https://scheduler-api.nomadia-app.com/api'; // production (adresse de la doc publique)
const pending = new Set();

class MappingError extends Error {}
class Unavailable extends Error { constructor(m, status, code) { super(m); this.status = status; this.code = code; } }

const get = (o, path) => String(path).split('.').reduce((c, p) => (c == null ? c : c[p]), o);
const arr = (v) => (Array.isArray(v) ? v : [v]).map(String);

function toIso(v, offset) {
  if (v == null || v === '') throw new MappingError('date manquante');
  let s = v instanceof Date ? v.toISOString().replace('Z', '+00:00') : String(v).replace('Z', '+00:00');
  if (!/([+-]\d{2}:\d{2})$/.test(s)) {
    if (!offset || offset.includes('CONFIRMER')) throw new MappingError("date sans fuseau et 'timezone_offset' non renseigné");
    s = s.replace(/\.\d+$/, '') + offset;
  }
  return s;
}

function toDuration(v, unit) {
  if (v == null || v === '') throw new MappingError('durée manquante');
  if (unit === 'iso') return String(v);
  const k = { seconds: 1, minutes: 60, hours: 3600 }[unit];
  if (!k) throw new MappingError(`duration_unit invalide ou non confirmé : ${unit}`);
  const s = Math.round(Number(v) * k);
  if (!(s > 0)) throw new MappingError('durée nulle ou négative');
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
  return 'PT' + (h ? h + 'H' : '') + (m ? m + 'M' : '') + (sec ? sec + 'S' : '');
}

function coords(o, spec, what) {
  const lat = get(o, spec.latitude), lng = get(o, spec.longitude);
  if (lat == null || lat === '' || lng == null || lng === '') throw new MappingError(`${what} sans coordonnées GPS (géocoder d'abord : POST /v1/geocode)`);
  return [Number(lat), Number(lng)];
}

function buildPayload(jobs, resources, m = MAPPING) {
  const off = m.timezone_offset, jm = m.job, rm = m.resource;
  const locs = [], ids = new Map(), skipped = [];
  // pseudonymize_ids : ids opaques (J1, R1...) vers l'API ; `reverse` rend les vrais ids (parsePlan)
  const pseudo = Boolean(m.pseudonymize_ids), jmap = new Map();
  const rmap = new Map(pseudo ? resources.map((r, i) => [String(get(r, rm.id)), 'R' + (i + 1)]) : []);
  const jidOut = (x) => (pseudo ? (jmap.has(x) || jmap.set(x, 'J' + (jmap.size + 1)), jmap.get(x)) : x);
  const ridOut = (x) => (pseudo && rmap.has(x) ? rmap.get(x) : x);
  const locId = (lat, lng) => {
    const key = lat.toFixed(6) + ',' + lng.toFixed(6);
    if (!ids.has(key)) { ids.set(key, 'L' + (ids.size + 1)); locs.push({ id: ids.get(key), latitude: lat, longitude: lng }); }
    return ids.get(key);
  };
  const outJobs = [], outRes = [];
  for (const j of jobs) {
    const id = String(get(j, jm.id));
    try {
      const [lat, lng] = coords(j, jm, 'job');
      const job = { id: jidOut(id), location_id: locId(lat, lng), duration: toDuration(get(j, jm.duration), jm.duration_unit),
        time_window: { earliest_start: toIso(get(j, jm.earliest_start), off), latest_start: toIso(get(j, jm.latest_start), off) } };
      if (jm.required_skills) { const sk = get(j, jm.required_skills); if (sk && sk.length !== 0) job.required_skills = arr(sk); }
      if (jm.priority) {
        const f = typeof jm.priority === 'object' ? jm.priority.field : jm.priority;
        const vals = (typeof jm.priority === 'object' && jm.priority.values) || {};
        const v = get(j, f), p = vals[String(v)] || (['low', 'normal', 'high', 'critical'].includes(String(v)) ? String(v) : null);
        if (p) job.priority = p;
      }
      if (jm.fixed_resource_id) { const fr = get(j, jm.fixed_resource_id); if (fr != null && fr !== '') job.fixed_resource_id = ridOut(String(fr)); }
      outJobs.push(job);
    } catch (e) { if (e instanceof MappingError) skipped.push({ kind: 'job', id, reason: e.message }); else throw e; }
  }
  for (const r of resources) {
    const id = String(get(r, rm.id));
    try {
      const res = { id: ridOut(id), shifts: [{ start: toIso(get(r, rm.shift_start), off), end: toIso(get(r, rm.shift_end), off) }] };
      if (rm.latitude) { const [lat, lng] = coords(r, rm, 'ressource'); res.start_location_id = res.end_location_id = locId(lat, lng); }
      if (rm.skills) { const sk = get(r, rm.skills); if (sk && sk.length !== 0) res.skills = arr(sk); }
      outRes.push(res);
    } catch (e) { if (e instanceof MappingError) skipped.push({ kind: 'resource', id, reason: e.message }); else throw e; }
  }
  const payload = { jobs: outJobs, resources: outRes, locations: locs };
  if (m.optimization_goal) payload.optimization_goal = m.optimization_goal;
  const reverse = new Map([...jmap, ...rmap].map(([k, v]) => [v, k]));
  return { payload, skipped, reverse };
}

function parsePlan(r, reverse) {
  const real = (x) => (reverse && reverse.has(x) ? reverse.get(x) : x);
  const assignments = [];
  for (const route of r.routes || []) for (const s of route.steps || [])
    if (s.type === 'visit') assignments.push({ job_id: real(s.job_id), resource_id: real(route.resource_id), start: s.start, end: s.end });
  return { assignments, unassigned: (r.unallocated_job_reasons || []).map((u) => ({ job_id: real(u.job_id), reason: u.unallocated_reason })),
    kpis: r.summary || {}, usage: r.usage || {} };
}

const cfg = () => ({
  mode: (process.env.NOMADIA_MODE || 'off').toLowerCase(), env: (process.env.NOMADIA_ENV || 'test').toLowerCase(),
  url: (process.env.NOMADIA_BASE_URL || ((process.env.NOMADIA_ENV || 'test').toLowerCase() === 'prod' ? PROD_URL : DEFAULT_URL)).replace(/\/$/, ''), timeout: Number(process.env.NOMADIA_TIMEOUT || 50) * 1000,
  log: process.env.NOMADIA_LOG || 'nomadia_shadow.jsonl',
  testPlans: new Set((process.env.NOMADIA_TEST_PLANS || 'trial,sandbox,test,partner').split(',').map((x) => x.trim())),
});

function apiKey(c) {
  if (c.env === 'prod') {
    if (process.env.NOMADIA_CONFIRM_PROD !== 'yes') throw new Unavailable('NOMADIA_ENV=prod sans NOMADIA_CONFIRM_PROD=yes : appel refusé');
    if (!process.env.NOMADIA_PROD_API_KEY) throw new Unavailable('clé absente : NOMADIA_PROD_API_KEY');
    return process.env.NOMADIA_PROD_API_KEY;
  }
  if (!process.env.NOMADIA_TEST_API_KEY) throw new Unavailable('clé absente : NOMADIA_TEST_API_KEY');
  return process.env.NOMADIA_TEST_API_KEY;
}

function log(c, rec) {
  try { fs.appendFileSync(c.log, JSON.stringify({ ts: new Date().toISOString(), env: c.env, ...rec }) + '\n'); } catch (_) { /* jamais bloquant */ }
}

async function post(c, body, retries = 1) {
  const headers = { 'Content-Type': 'application/json', 'x-api-key': apiKey(c) };
  const fail = process.env.NOMADIA_SANDBOX_FAIL;
  if (fail && /127\.0\.0\.1|localhost/.test(c.url)) headers['x-sandbox-fail'] = fail;
  let last;
  for (let i = 0; i <= retries; i++) {
    try {
      const res = await fetch(c.url + '/v1/schedule', { method: 'POST', headers, body: JSON.stringify(body), signal: AbortSignal.timeout(c.timeout) });
      const text = await res.text();
      let j = {}; try { j = JSON.parse(text); } catch (_) { /* corps non JSON */ }
      if (res.ok) return j;
      last = new Unavailable(`HTTP ${res.status} ${j.code || ''}`, res.status, j.code);
      if (![502, 504].includes(res.status)) throw last;
    } catch (e) {
      if (e instanceof Unavailable && ![502, 504].includes(e.status)) throw e;
      last = e instanceof Unavailable ? e : new Unavailable(`réseau/délai : ${e.message}`);
    }
    if (i < retries) await new Promise((r) => setTimeout(r, 1000));
  }
  throw last;
}

async function callNomadia(jobs, resources, c) {
  const { payload, skipped, reverse } = buildPayload(jobs, resources);
  if (!payload.jobs.length || !payload.resources.length) throw new Unavailable(`rien à envoyer après mapping (${skipped.length} écartés)`);
  const plan = parsePlan(await post(c, payload), reverse);
  plan.skipped_inputs = skipped;
  const name = plan.usage && plan.usage.plan;
  if (c.env === 'test' && name && !c.testPlans.has(name)) plan.warning = `NOMADIA_ENV=test mais plan=${name} : clé d'essai ?`;
  return plan;
}

// --- À ADAPTER au code du client ------------------------------------------------------------------
const hooks = {
  // Résultat de l'ANCIENNE planification -> plan neutre {assignments:[{job_id,resource_id,start,end}], unassigned:[]}.
  // Renvoyer null tant que non implémenté : la comparaison shadow est alors ignorée.
  legacyToNeutral: (legacyResult) => null,
  // Plan Nomadia -> format que l'application attend (mode 'on'). Par défaut : plan neutre tel quel.
  neutralToClient: (plan) => plan,
};

function compare(legacyResult, plan) {
  let n; try { n = hooks.legacyToNeutral(legacyResult); } catch (e) { return { comparison: 'indisponible', why: String(e) }; }
  if (!n) return { comparison: 'indisponible', why: 'legacyToNeutral non implémenté' };
  const a = new Map(n.assignments.map((x) => [x.job_id, x.resource_id])), b = new Map(plan.assignments.map((x) => [x.job_id, x.resource_id]));
  const common = [...a.keys()].filter((k) => b.has(k));
  return { comparison: 'ok', legacy_allocated: a.size, nomadia_allocated: b.size,
    same_resource_rate: common.length ? +(common.filter((k) => a.get(k) === b.get(k)).length / common.length).toFixed(3) : null,
    only_legacy: [...a.keys()].filter((k) => !b.has(k)).slice(0, 50), only_nomadia: [...b.keys()].filter((k) => !a.has(k)).slice(0, 50) };
}

async function schedule(jobs, resources, { legacy } = {}) {
  const c = cfg();
  if (c.mode !== 'on' && !legacy) throw new Error('schedule(): passer { legacy } tant que NOMADIA_MODE != on');
  if (c.mode !== 'shadow' && c.mode !== 'on') return legacy();
  if (c.mode === 'shadow') {
    const result = await legacy();
    const snapJ = [...jobs], snapR = [...resources], t0 = Date.now();
    const p = callNomadia(snapJ, snapR, c).then(
      (plan) => log(c, { mode: 'shadow', ok: true, latency_s: (Date.now() - t0) / 1000, kpis: plan.kpis, credits: plan.usage.credits_consumed, plan: plan.usage.plan,
        unassigned: plan.unassigned.length, skipped_inputs: plan.skipped_inputs.slice(0, 20), warning: plan.warning, ...compare(result, plan) }),
      (e) => log(c, { mode: 'shadow', ok: false, latency_s: (Date.now() - t0) / 1000, error: `${e.name}: ${e.message}`, code: e.code }),
    ).finally(() => pending.delete(p));
    pending.add(p);
    return result;
  }
  try {
    const plan = await callNomadia(jobs, resources, c);
    log(c, { mode: 'on', ok: true, kpis: plan.kpis, unassigned: plan.unassigned.length, credits: plan.usage.credits_consumed, plan: plan.usage.plan, warning: plan.warning });
    return hooks.neutralToClient(plan);
  } catch (e) {
    log(c, { mode: 'on', ok: false, fallback: Boolean(legacy), error: `${e.name}: ${e.message}`, code: e.code });
    if (!legacy) throw e;
    return legacy();
  }
}

const shadowJoin = () => Promise.allSettled([...pending]);
module.exports = { schedule, shadowJoin, buildPayload, parsePlan, hooks, MAPPING };
