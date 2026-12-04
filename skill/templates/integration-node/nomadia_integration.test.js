'use strict';
// Tests contre la SANDBOX LOCALE (nomadia_sandbox_server.py, Python 3 requis) — aucune clé, aucun crédit.
// Lancer : node --test nomadia_integration.test.js
const { test, before, after, beforeEach } = require('node:test');
const assert = require('node:assert');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const PORT = 18000 + Math.floor(Math.random() * 1000);
let server; let mod; let M;
const logFile = path.join(os.tmpdir(), `nomadia-${process.pid}.jsonl`);

const setPath = (o, p, v) => { const k = p.split('.'); let c = o; for (const x of k.slice(0, -1)) c = c[x] = c[x] || {}; c[k.at(-1)] = v; };
function sample() {
  M = mod.MAPPING; const jm = M.job, rm = M.resource, off = (M.timezone_offset || '+00:00').includes('CONFIRMER') ? '+00:00' : M.timezone_offset;
  const unit = { minutes: 45, hours: 1, seconds: 2700 }[jm.duration_unit] || 'PT45M';
  const jobs = [], res = [];
  for (let i = 0; i < 6; i++) { const j = {}; setPath(j, jm.id, `J${i}`); setPath(j, jm.duration, unit);
    setPath(j, jm.earliest_start, `2026-12-07T08:00:00${off}`); setPath(j, jm.latest_start, `2026-12-07T16:00:00${off}`);
    setPath(j, jm.latitude, 48.85 + i * 0.01); setPath(j, jm.longitude, 2.35 + i * 0.01); jobs.push(j); }
  for (let i = 0; i < 2; i++) { const r = {}; setPath(r, rm.id, `R${i}`); setPath(r, rm.shift_start, `2026-12-07T08:00:00${off}`);
    setPath(r, rm.shift_end, `2026-12-07T18:00:00${off}`);
    if (rm.latitude) { setPath(r, rm.latitude, 48.85); setPath(r, rm.longitude, 2.35); } res.push(r); }
  return { jobs, res };
}
const records = async () => { await mod.shadowJoin(); return fs.existsSync(logFile) ? fs.readFileSync(logFile, 'utf8').trim().split('\n').filter(Boolean).map(JSON.parse) : []; };

before(async () => {
  server = spawn(process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3'), [path.join(__dirname, 'nomadia_sandbox_server.py'), '--port', String(PORT)], { env: { ...process.env, SANDBOX_QUIET: '1' } });
  for (let i = 0; i < 60; i++) { // attend que la sandbox réponde (démarrage lent sur certaines machines)
    try { if ((await fetch(`http://127.0.0.1:${PORT}/health`)).ok) break; } catch (_) { /* pas encore prête */ }
    await new Promise((r) => setTimeout(r, 250));
  }
  mod = require('./nomadia_integration.js');
});
after(() => server.kill());
beforeEach(() => {
  if (fs.existsSync(logFile)) fs.unlinkSync(logFile);
  for (const k of Object.keys(process.env)) if (k.startsWith('NOMADIA_')) delete process.env[k];
  Object.assign(process.env, { NOMADIA_BASE_URL: `http://127.0.0.1:${PORT}/api`, NOMADIA_TEST_API_KEY: 'sandbox', NOMADIA_LOG: logFile, NOMADIA_TIMEOUT: '5' });
});

test('off : ancienne logique seule', async () => {
  process.env.NOMADIA_MODE = 'off'; const { jobs, res } = sample();
  assert.strictEqual(await mod.schedule(jobs, res, { legacy: () => 'ANCIEN' }), 'ANCIEN');
  assert.deepStrictEqual(await records(), []);
});
test('shadow : renvoie l\'ancien résultat et journalise', async () => {
  process.env.NOMADIA_MODE = 'shadow'; const { jobs, res } = sample();
  assert.strictEqual(await mod.schedule(jobs, res, { legacy: () => 'ANCIEN' }), 'ANCIEN');
  const r = await records(); assert.strictEqual(r.length, 1); assert.ok(r[0].ok, JSON.stringify(r)); assert.strictEqual(r[0].kpis.jobs_submitted, 6);
});
test('shadow : panne API sans effet sur l\'appli', async () => {
  Object.assign(process.env, { NOMADIA_MODE: 'shadow', NOMADIA_SANDBOX_FAIL: 'engine_timeout' }); const { jobs, res } = sample();
  assert.strictEqual(await mod.schedule(jobs, res, { legacy: () => 'ANCIEN' }), 'ANCIEN');
  assert.strictEqual((await records())[0].ok, false);
});
test('on : plan Nomadia', async () => {
  process.env.NOMADIA_MODE = 'on'; const { jobs, res } = sample(); let called = 0;
  const out = await mod.schedule(jobs, res, { legacy: () => { called++; return 'ANCIEN'; } });
  assert.notStrictEqual(out, 'ANCIEN'); assert.strictEqual(called, 0);
});
test('on : repli en cas de panne', async () => {
  Object.assign(process.env, { NOMADIA_MODE: 'on', NOMADIA_SANDBOX_FAIL: 'engine_error' }); const { jobs, res } = sample();
  assert.strictEqual(await mod.schedule(jobs, res, { legacy: () => 'ANCIEN' }), 'ANCIEN');
});
test('prod refusée sans confirmation ; env test ignore la clé de prod', async () => {
  const { jobs, res } = sample();
  Object.assign(process.env, { NOMADIA_MODE: 'on', NOMADIA_ENV: 'prod', NOMADIA_PROD_API_KEY: 'p' });
  assert.strictEqual(await mod.schedule(jobs, res, { legacy: () => 'ANCIEN' }), 'ANCIEN');
  delete process.env.NOMADIA_TEST_API_KEY; Object.assign(process.env, { NOMADIA_ENV: 'test', NOMADIA_CONFIRM_PROD: 'yes' });
  assert.strictEqual(await mod.schedule(jobs, res, { legacy: () => 'ANCIEN' }), 'ANCIEN');
});
