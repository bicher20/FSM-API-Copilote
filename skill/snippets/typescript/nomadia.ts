/**
 * Client TypeScript du Scheduler API Nomadia (v1) — Node 18+ / Deno / Bun / navigateur, aucune dépendance.
 * Environnement de TEST par défaut. Clé : NOMADIA_TEST_API_KEY (jamais dans le code).
 * Démo : node --experimental-strip-types nomadia.ts payload.json   (Node ≥ 23 : node nomadia.ts payload.json)
 */
export const TEST_URL = "https://scheduler-api-test.nomadia-app.com/api";

export type Priority = "low" | "normal" | "high" | "critical" | (string & {});
export interface TimeWindow { earliest_start: string; latest_start: string; late_start?: "forbidden" | "allowed"; start_preference?: "none" | "earliest" }
export interface Job { id: string; location_id: string; duration: string; time_window: TimeWindow; priority?: Priority; required_skills?: string[]; fixed_resource_id?: string; fixed_start?: string; split_allowed?: boolean }
export interface Shift { start: string; end: string; breaks?: { earliest_start?: string; latest_start?: string; duration?: string; fixed_start?: string }[]; start_location_id?: string; end_location_id?: string }
export interface Resource { id: string; cost_level?: string; skills?: string[]; shifts?: Shift[]; unavailabilities?: { start: string; end: string; location_id?: string }[]; start_location_id?: string; end_location_id?: string; max_overtime?: string }
export interface Location { id: string; latitude: number; longitude: number; additional_travel_time?: string }
export interface Payload { jobs: Job[]; resources: Resource[]; locations: Location[]; resource_types?: Record<string, unknown>[]; job_types?: Record<string, unknown>[]; optimization_goal?: "minimize_travel" | "minimize_resources" | "maximize_on_time_starts" | "balance_workload" }
export interface Step { type: "travel" | "visit" | "break"; start: string; end: string; job_id?: string; visit_id?: number; location_id?: string; start_location_id?: string; end_location_id?: string; distance_in_metres?: number }
/** Réponse de POST /v1/schedule. Les durées (work_time, travel_time, break_time) sont au format ISO 8601, ex. "PT1H30M". */
export interface Plan {
  summary: { jobs_submitted: number; jobs_allocated: number; jobs_unallocated: number; resources_used: number; work_time: string; travel_time: string; distance_in_metres: number; on_time_starts: number; late_starts: number };
  routes: { resource_id: string; summary: Record<string, unknown>; steps: Step[] }[];
  unallocated_job_reasons: { job_id: string; unallocated_reason: string }[];
  usage: { credits_consumed: number; credits_out_of_plan: number; credit_balance: number; plan: string; credits_expire_on: string | null };
}

export class NomadiaError extends Error {
  status: number; code: string | undefined; body: unknown;
  constructor(status: number, code: string | undefined, body: unknown) {
    super(`Nomadia HTTP ${status} ${code ?? ""}`.trim());
    this.status = status; this.code = code; this.body = body;
  }
}

declare const process: { env: Record<string, string | undefined>; argv: string[]; exit(c: number): never } | undefined;
const env = (k: string) => (typeof process !== "undefined" ? process.env[k] : undefined);

export class NomadiaClient {
  private apiKey: string; private baseUrl: string; private timeoutMs: number;
  constructor(apiKey = env("NOMADIA_TEST_API_KEY") ?? "", baseUrl = env("NOMADIA_BASE_URL") || TEST_URL, timeoutMs = 90_000) {
    if (!apiKey) throw new NomadiaError(0, "no_key", "NOMADIA_TEST_API_KEY absente");
    this.apiKey = apiKey; this.baseUrl = baseUrl; this.timeoutMs = timeoutMs;
  }

  private async post<T>(path: string, body: unknown): Promise<T> {
    let last: unknown;
    for (let attempt = 0; attempt < 2; attempt++) {           // une seule nouvelle tentative, sur 502/504/réseau
      try {
        const res = await fetch(this.baseUrl.replace(/\/$/, "") + path, {
          method: "POST", body: JSON.stringify(body), signal: AbortSignal.timeout(this.timeoutMs),
          headers: { "Content-Type": "application/json", "x-api-key": this.apiKey },
        });
        const data = await res.json().catch(() => ({}));
        if (res.ok) return data as T;
        last = new NomadiaError(res.status, (data as { code?: string }).code, data);
        if (res.status !== 502 && res.status !== 504) throw last;  // 4xx : réessayer ne corrige rien
      } catch (e) {
        if (e instanceof NomadiaError && e.status !== 502 && e.status !== 504) throw e;
        last = e instanceof NomadiaError ? e : new NomadiaError(0, "network", String(e));
      }
      await new Promise((r) => setTimeout(r, 1000));
    }
    throw last;
  }

  /** POST /v1/schedule — coût : 5 + ressources × jobs planifiés crédits ; aucune erreur n'est facturée. */
  schedule(payload: Payload): Promise<Plan> { return this.post<Plan>("/v1/schedule", payload); }

  /** POST /v1/geocode — 1 à 100 adresses, 1 crédit par lot de 10. */
  geocode(addresses: Record<string, string>[]) { return this.post<{ results: Record<string, unknown>[]; usage: Plan["usage"] }>("/v1/geocode", { addresses }); }

  /** Nomadia si tout va bien, sinon l'ancienne logique : l'application ne casse jamais à cause de l'API. */
  async scheduleOrFallback<T>(payload: Payload, legacy: () => T | Promise<T>, onError?: (e: unknown) => void): Promise<Plan | T> {
    try { return await this.schedule(payload); } catch (e) { onError?.(e); return legacy(); }
  }
}

// --- démo en ligne de commande (même sortie dans tous les langages) ---
async function main(file: string) {
  const fsModule = "node:fs"; // import dynamique : le client reste utilisable hors Node (navigateur, Deno)
  const { readFileSync } = await import(fsModule);
  try {
    const plan = await new NomadiaClient().schedule(JSON.parse(readFileSync(file, "utf8")));
    console.log(`OK — jobs planifiés : ${plan.summary.jobs_allocated}/${plan.summary.jobs_submitted} ; crédits : ${plan.usage.credits_consumed}`);
  } catch (e) {
    if (e instanceof NomadiaError) { console.log(`ERREUR — HTTP ${e.status} code=${e.code}`); process!.exit(e.code === "no_key" ? 2 : 1); }
    console.log(`ERREUR — ${(e as Error).message}`); process!.exit(1);
  }
}
if (typeof process !== "undefined" && process.argv[1]?.endsWith("nomadia.ts") && process.argv[2]) void main(process.argv[2]);
