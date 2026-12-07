# FSM-API-Copilote — the Nomadia Scheduler API, ready to use

[![Tests](https://github.com/bicher20/FSM-API-Copilote/actions/workflows/tests.yml/badge.svg)](https://github.com/bicher20/FSM-API-Copilote/actions/workflows/tests.yml)
[![Live check](https://github.com/bicher20/FSM-API-Copilote/actions/workflows/live-check.yml/badge.svg)](https://github.com/bicher20/FSM-API-Copilote/actions/workflows/live-check.yml)
[![Doc watch](https://github.com/bicher20/FSM-API-Copilote/actions/workflows/doc-watch.yml/badge.svg)](https://github.com/bicher20/FSM-API-Copilote/actions/workflows/doc-watch.yml)
[![Apache 2.0 licence](https://img.shields.io/badge/licence-Apache%202.0-blue.svg)](LICENSE)
[![Open in Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/bicher20/FSM-API-Copilote)

<p align="center"><img src="skill/assets/banner.svg" alt="FSM-API-Copilote" width="100%"></p>

**Send your jobs and your technicians, get optimised routes back.** This repository is the integration
copilot for the **Nomadia Scheduler API** (route planning, field service, delivery): a skill for AI
agents (Claude Code, Cursor, Copilot…) **and** a set of command-line tools, to go from “I have an Excel
export” to “I have a plan” in a few minutes.

> 🇫🇷 Français : [README.md](README.md). Most of the skill's reference docs and messages are in French;
> commands, file formats and the API itself are language-neutral.

> **Version 2.8 — API v1.** The skill follows the public Scheduler API documentation dated 3 Dec 2026. If you
> have payloads written before that (`sla`, `requirements`, `custom_duration`…), they need converting:
> `python skill/scripts/migrate_payload.py old.json -o new.json`. [Details](skill/CHANGELOG.md).

> 🧪 **Try it in 45 minutes**: [ESSAI-PILOTE.md](ESSAI-PILOTE.md) (in French) · 🗺️ **Live demo**: [23 real plans across some twenty trades, up to 800 deliveries, replayable hour by hour](https://bicher20.github.io/FSM-API-Copilote/en/)

[![Real plan computed by the API: heating and air-conditioning maintenance in Lyon](skill/assets/demo-plan-lyon.jpg)](https://bicher20.github.io/FSM-API-Copilote/en/maintenance_cvc_lyon.html)
<sub>Real plan returned by the API (test environment) for 6 technicians and 25 jobs in Lyon — click for the interactive map.</sub>

## Where to start, depending on your role

| You are… | What matters to you | Start with |
|---|---|---|
| **Developer** | a first result in 10 minutes, no key needed | `python skill/scripts/nomadia.py demo` (or the Codespaces button: nothing to install), then [Get started in 3 minutes](#get-started-in-3-minutes) |
| **AI agent user** (Claude, Cursor, VS Code) | letting the agent call the API itself, safely | [MCP server](#mcp-server--the-api-inside-your-ai-agent): 7 `nomadia_*` tools, dry run until you confirm |
| **Integrator / IT services firm** | quick estimates, breaking nothing on the client side, reusable work | `nomadia.py fit` → `nomadia.py estimate /client-repo` → [integration mode](skill/reference/integration-mode.md) (generated adapter, shadow mode, fallback) → `nomadia.py report` |
| **Decision maker (CIO, operations)** | a risk-free trial, figures on your own data, a decision you can defend | [Decision-maker file](skill/reference/dossier-decideur.md): trial protocol, exit criteria, reversibility; `nomadia.py map`: the plan on a map |
| **DPO / security** | which data leaves your systems, where the key goes | [Security and GDPR](skill/reference/securite-rgpd.md): IDs can be pseudonymised, no names sent, questions to ask Nomadia |
| **Java, C#, PHP, Go, Ruby, TypeScript… developer** | code in YOUR language, not Python | `nomadia.py snippet --detect .` → [ready-made client in 10 languages](skill/snippets/README.md), checked in CI; otherwise [OpenAPI](skill/reference/openapi-v1.json) + [Postman](skill/reference/nomadia.postman_collection.json) |

**What the copilot commits to**: **test** account by default (the production key is never read without explicit
confirmation) · nothing existing is changed on the client side apart from one call site · no invented gains (the
sandbox is a simulator) · “this is not for you” said early when the need goes beyond API v1.

## API key: which one, where, and when you need one

**Only one key is ever used: the Nomadia TEST environment key**, stored in the `NOMADIA_TEST_API_KEY`
environment variable. No production key for now, and no other key (maps, Google…) is ever requested.

| What you are doing | Key? |
|---|---|
| Browsing the [live demo](https://bicher20.github.io/FSM-API-Copilote/en/) | **none**, no account either |
| `nomadia demo`, `nomadia map … --demo`, the local sandbox | **none** (local simulator, nothing leaves your machine) |
| Checking a request (`doctor`), estimating the cost (`run` without `--yes`), converting a CSV, generating a client | **none** (free, local) |
| Computing a real plan (`run --yes`), geocoding, comparing two real scenarios, paid tools of the MCP server | **the test key** |

**Where to create it:** https://scheduler-api-test.nomadia-app.com/dashboard/cles-api (create an account if
needed, then create a key). It is **shown only once**: copy it straight away. At most 5 keys per account.

**Where to put it:** in an environment variable, never in a committed file or in a message.
```bash
export NOMADIA_TEST_API_KEY="…"          # macOS / Linux
$env:NOMADIA_TEST_API_KEY="…"            # Windows PowerShell
```
**If it has been shared in clear text** (email, chat, screenshot), delete it on the portal and create a new one.
**Common messages:** `401 invalid_api_key` = key missing, copied wrongly or created on another portal;
`402 trial_no_credits` = no trial credits left. “API KEY REQUIRED” written on a map = an old version of the page
kept by the browser (map tiles, not Nomadia): reload with Ctrl + Shift + R.

## Get started in 3 minutes

<p align="center"><img src="skill/assets/workflow.svg" alt="From CSV to plan in 5 steps" width="100%"></p>

```bash
git clone https://github.com/bicher20/FSM-API-Copilote && cd FSM-API-Copilote
python install.py            # installs the skill (Claude Code: ~/.claude/skills/nomadia) — Python 3, nothing else
python install.py --check    # optional: checks that everything works
```

Then, **with an AI agent**, restart it and simply say:

> “Use the nomadia skill: here is my job file and my list of technicians, plan my routes.”

It looks at your project, asks only the questions that matter, writes the payload, validates it, estimates the
cost and makes the call — then turns the result into business figures.

**Install without cloning** (Python 3.10+, no dependencies):

```bash
pip install "git+https://github.com/bicher20/FSM-API-Copilote"     # `nomadia` and `nomadia-mcp` commands
nomadia demo                                                        # first plan in 10 s, no key needed
```
(or with nothing installed: `uvx --from git+https://github.com/bicher20/FSM-API-Copilote nomadia demo`)

**From the cloned repository**, the same command is `python skill/scripts/nomadia.py`:

```bash
python skill/scripts/nomadia.py demo                  # a first plan in 10 s, no key, no network (simulator)
python skill/scripts/nomadia.py init my-project       # template jobs.csv + resources.csv + .env.example
# … fill in the CSV files (GPS coordinates, durations, time windows, skills) …
python skill/scripts/nomadia.py convert my-project/jobs.csv my-project/resources.csv -o payload.json
python skill/scripts/nomadia.py doctor payload.json   # validation + recommendations, free
python skill/scripts/nomadia.py run payload.json      # dry run: maximum cost, nothing is sent
export NOMADIA_TEST_API_KEY="…"                       # your TEST account key (PowerShell: $env:NOMADIA_TEST_API_KEY="…")
python skill/scripts/nomadia.py run payload.json --yes   # real call + plan analysis
python skill/scripts/nomadia.py map payload.json --demo --lang en -o plan.html   # the plan on a map, English interface
```

**Another language than Python?** An OpenAPI specification and a Postman collection (identical to the official
OpenAPI in the documentation, checked every week) live in `skill/reference/`: `openapi-v1.json`, `nomadia.postman_collection.json`.

Your key: see [API key: which one, where, and when](#api-key-which-one-where-and-when-you-need-one). Every command
targets the test environment `https://scheduler-api-test.nomadia-app.com/api` by default.

## What you get

| | |
|---|---|
| **A copilot, not a course** | scopes the need, reads your code before asking you anything, writes and checks the payload |
| **No nasty surprises** | `doctor.py` catches, *before* the call, whatever the API would reject (unknown fields, orphan IDs, skill name casing, load above capacity…) — free |
| **Costs under control** | `run.py` shows the maximum cost and only calls with `--yes`; API errors cost nothing |
| **From CSV to plan** | `csv_to_payload.py` converts an Excel export (jobs + technicians) into a payload |
| **Painless migration** | `migrate_payload.py` converts the old schema and lists honestly what has no equivalent |
| **Plugging in the client's app safely** | integration mode: repository scan, generated adapter (off / shadow / on + fallback), test account by default, tests against the local sandbox — `reference/integration-mode.md` |
| **A local sandbox** | `sandbox_server.py` simulates the API (no key, no credits) to test the exchanges; a simulator, not the Nomadia engine |
| **SDKs and Postman** | `openapi-v1.json` + Postman collection, identical to the official OpenAPI (weekly watch) and to the validator (tests) |
| **Estimate and prove it (IT services firms)** | `estimate` (effort range + signals outside v1), `report` (one-page trial report), `split` (batches of ≤ 50 resources / 2,000 jobs, optimisation loss stated upfront) |
| **Never caught out by the docs** | weekly GitHub Action `doc-watch.yml`: opens an issue if the public docs drift from the skill's schema |
| **The plan on a map** | `nomadia.py map`: standalone HTML page in French or English (`--lang en`), routes in colour, late arrivals and unscheduled jobs |
| **A plan you can explain** | allocation rate, unscheduled jobs *with the likely cause*, travel/work ratio, late arrivals, credit balance |
| **Figures to win people over** | `reference/kpis-metier.md`, `compare_scenarios.py` (before/after measured, never promised) |
| **A guided discovery interview** | conversational multiple-choice questionnaire with saved state and a final PRD (`interview_state.py`) |
| **Ready-made clients** | `skill/snippets/client.py` and `client.js`: retries on transient failures only, v1 error codes |

## What the API can do (self-service v1)

<p align="center"><img src="skill/assets/data-model.svg" alt="API v1 data model" width="100%"></p>

Time windows and priorities · mandatory skills · breaks and unavailability · resources already committed ·
overtime and costs · optimisation goals (`minimize_travel`, `minimize_resources`, `maximize_on_time_starts`,
`balance_workload`) · up to 2,000 jobs and 50 resources per call · geocoding.
Two-person crews, spare parts stock, ordering between jobs, bounded horizon, recurring availability: **Nomadia's
full offer** (`skill/reference/offre-complete-nomadia.md`) — see the contact below.

## Your language

| Python | JavaScript | TypeScript | Java / Kotlin | C# / .NET | PHP | Go | Ruby | Shell | PowerShell |
|---|---|---|---|---|---|---|---|---|---|
| ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |

One dependency-free client per language, **same contract** (errors by code, retries on 502/504 only,
`scheduleOrFallback` fallback, test environment), each one **tested on every commit** against the sandbox. The
skill detects your project's language (`nomadia.py snippet --detect .`) and tailors its advice to your ecosystem
(Spring, ASP.NET, Laravel, Rails, Django, NestJS…). Details: [`skill/snippets/README.md`](skill/snippets/README.md).

## MCP server — the API inside your AI agent

MCP-compatible agents (Claude Desktop, Claude Code, Cursor, VS Code…) call these tools directly:
`nomadia_validate` (free) · `nomadia_schedule` · `nomadia_geocode` · `nomadia_explain_plan` ·
`nomadia_csv_to_payload` · `nomadia_fit_check` · `nomadia_code_snippet` (the client in your language) · `nomadia_schema`.

- **Claude Code**: the repository's `.mcp.json` file already declares it (start Claude Code at the root of the repository).
- **Other clients** (Claude Desktop, Cursor, VS Code…), **without cloning the repository** — with `uv` installed:
  ```json
  {"mcpServers": {"nomadia": {"command": "uvx",
    "args": ["--from", "git+https://github.com/bicher20/FSM-API-Copilote", "nomadia-mcp"],
    "env": {"NOMADIA_TEST_API_KEY": "your test key"}}}}
  ```
  After `pip install "git+https://github.com/bicher20/FSM-API-Copilote"`, simply use `"command": "nomadia-mcp"`.
Safeguards: **test** environment, the key is never passed as an argument nor sent back, and every paid tool does a
**dry run** (maximum cost) until the agent sets `confirm=true` — after you have agreed.

## Examples by sector

[`skill/examples/secteurs/`](skill/examples/secteurs/README.md): heating and air-conditioning maintenance (Lyon),
home nursing care (Marseille), home appliance delivery (Greater Paris), building work over two days (Bordeaux). All
validated and sent to the real API by the live check. Every example can be replayed in the
[English live demo](https://bicher20.github.io/FSM-API-Copilote/en/).

## What's in the repository

```
install.py                 cross-platform installer (+ --check)
skill/                     ← the skill: everything that gets installed on the client side
  SKILL.md                 copilot procedure + key facts about API v1
  ONBOARDING.md            first contact: installation → key → first call → network troubleshooting
  llms.txt                 index for an AI agent discovering the skill
  troubleshooting.md       diagnosis by symptom (HTTP errors, unscheduled job, odd-looking plan)
  reference/               field schema, KPIs, full offer, needs discovery, interview
  scripts/                 doctor · run · scan_codebase · generate_adapter · sandbox_server · csv_to_payload · migrate_payload · validate · recommend ·
                           compare_scenarios · generate_load_test · match_data_model · interview_state + tests
  viewer/                  plan viewer (map, schedule, analysis) and demo site home page, in French and English
  snippets/                Python and JavaScript clients
  templates/               integration adapter templates (Python, Node)
  assets/                  SVG diagrams (banner, 5-step workflow, data model)
  examples/                valid payloads (+ offre-complete/: shapes outside the API, never to be sent)
app/index.html             sales discovery copilot as a chat (one page, no dependencies)
vendor-docs/               dated snapshot of the public docs (schema-2026-12-03.md) + archive of the old schema
internal/                  (not versioned, see .gitignore) sales material reserved for Nomadia: keep in a private repository
scripts/package_for_client.py   versioned package for a client (zip)
```

Agent-agnostic: everything works with any agent that has access to files and a shell
(Python 3 is enough, nothing else to install).

## For pre-sales

`app/index.html` is a discovery copilot in **chat** form (a single HTML page, no backend, no API key, free,
deployable on any static host): it asks a field service prospect the right questions, theme by theme, and every
question maps to the exact field in the model. At the end: a brief you can copy. It is a scripted sequence, not a
conversational AI engine.

## Distributing the skill to a client

A client can receive this repository as it is: nothing outside `skill/` (including `internal/`) is ever installed
on their side. Rules: **one API key per client, never shared** (no hard-coded key in this repository); **give the
exact version** (`version:` in `skill/SKILL.md`, `CHANGELOG.md` entry); the client uses their own agent.

```bash
python scripts/package_for_client.py --client "Client name"   # → dist/<client>-v<version>.zip
```

## Status and contributions

- The skill's schema is **identical to the official OpenAPI** published in the readme.io documentation (checked on
  4 Dec 2026; the `doc-watch.yml` GitHub Action checks it again every Monday and opens an issue if they differ).
  **Also checked with real calls** on the test environment (4 Dec 2026: scheduling, rejection of unknown fields,
  geocoding, credits), checked again every Monday by `live-check.yml`. Spotted a difference? [FEEDBACK.md](FEEDBACK.md).
- Contributing: [CONTRIBUTING.md](CONTRIBUTING.md). CI: `python install.py --check` (Linux, Windows, macOS; Python 3.10 and 3.13).
- Licence: [Apache 2.0](LICENSE) — free to use, including commercially, as long as you credit the source ([NOTICE](NOTICE)).
- Releases: a `vX.Y` tag publishes a release with the skill ready to install.

## Contact

**Marouane Bicher** — solutions engineer, Nomadia expert · marouane.bicher@nomadia.com · +33 7 80 90 16 25
