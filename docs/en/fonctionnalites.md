# What you get, what the API can do

[← Back to the README](../../README.en.md) · 🇫🇷 [Français](../fonctionnalites.md)

## What the copilot commits to

**Test** account by default (the production key is never read without explicit confirmation) · nothing existing is
changed on the client side apart from one call site · no invented gains (the sandbox is a simulator) · “this is not
for you” said early when the need goes beyond API v1.

## What you get

| | |
|---|---|
| **A copilot, not a course** | scopes the need, reads your code before asking you anything, writes and checks the payload |
| **No nasty surprises** | `doctor.py` catches, *before* the call, whatever the API would reject (unknown fields, orphan IDs, skill name casing, load above capacity…) — free |
| **Costs under control** | `run.py` shows the maximum cost and only calls with `--yes`; API errors cost nothing |
| **From CSV to plan** | `csv_to_payload.py` converts an Excel export (jobs + technicians) into a payload |
| **Painless migration** | `migrate_payload.py` converts the old schema and lists honestly what has no equivalent |
| **Plugging in the client's app safely** | integration mode: repository scan, generated adapter (off / shadow / on + fallback), test account by default, tests against the local sandbox — [`integration-mode.md`](../../skill/reference/integration-mode.md) |
| **A local sandbox** | `sandbox_server.py` simulates the API (no key, no credits) to test the exchanges; a simulator, not the Nomadia engine |
| **SDKs and Postman** | `openapi-v1.json` + Postman collection, identical to the official OpenAPI (weekly watch) and to the validator (tests) |
| **Estimate and prove it (IT services firms)** | `estimate` (effort range + signals outside v1), `report` (one-page trial report), `split` (batches of ≤ 50 resources / 2,000 jobs, optimisation loss stated upfront) — see [esn.md](esn.md) |
| **Never caught out by the docs** | weekly GitHub Action `doc-watch.yml`: opens an issue if the public docs drift from the skill's schema |
| **The plan on a map** | `nomadia.py map`: standalone HTML page in French or English (`--lang en`), routes in colour, late arrivals and unscheduled jobs |
| **A plan you can explain** | allocation rate, unscheduled jobs *with the likely cause*, travel/work ratio, late arrivals, credit balance |
| **Figures to win people over** | [`kpis-metier.md`](../../skill/reference/kpis-metier.md), `compare_scenarios.py` (before/after measured, never promised) |
| **A guided discovery interview** | conversational multiple-choice questionnaire with saved state and a final PRD (`interview_state.py`) |
| **Ready-made clients** | `skill/snippets/client.py` and `client.js`: retries on transient failures only, v1 error codes; plus 8 other languages: [langages.md](langages.md) |

## What the API can do (self-service v1)

<p align="center"><img src="../../skill/assets/data-model.svg" alt="API v1 data model" width="100%"></p>

Time windows and priorities · mandatory skills · breaks and unavailability · resources already committed ·
overtime and costs · optimisation goals (`minimize_travel`, `minimize_resources`, `maximize_on_time_starts`,
`balance_workload`) · up to 2,000 jobs and 50 resources per call · geocoding.

Two-person crews, spare parts stock, ordering between jobs, bounded horizon, recurring availability: **Nomadia's
full offer** ([`offre-complete-nomadia.md`](../../skill/reference/offre-complete-nomadia.md), in French) — see the
[README contact](../../README.en.md#contact). `nomadia fit` tells you in 2 minutes: API v1 or full offer?

Every field in detail (in French): [`skill/reference/entities.md`](../../skill/reference/entities.md).

## Examples by sector

[`skill/examples/secteurs/`](../../skill/examples/secteurs/README.md): heating and air-conditioning maintenance (Lyon),
home nursing care (Marseille), home appliance delivery (Greater Paris), building work over two days (Bordeaux). All
validated and sent to the real API by the live check. Every example can be replayed in the
[English live demo](https://bicher20.github.io/FSM-API-Copilote/en/).
