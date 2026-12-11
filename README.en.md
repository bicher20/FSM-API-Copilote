# FSM-API-Copilote — the Nomadia Scheduler API, ready to use

[![Tests](https://github.com/bicher20/FSM-API-Copilote/actions/workflows/tests.yml/badge.svg)](https://github.com/bicher20/FSM-API-Copilote/actions/workflows/tests.yml)
[![Live check](https://github.com/bicher20/FSM-API-Copilote/actions/workflows/live-check.yml/badge.svg)](https://github.com/bicher20/FSM-API-Copilote/actions/workflows/live-check.yml)
[![Doc watch](https://github.com/bicher20/FSM-API-Copilote/actions/workflows/doc-watch.yml/badge.svg)](https://github.com/bicher20/FSM-API-Copilote/actions/workflows/doc-watch.yml)
[![Apache 2.0 licence](https://img.shields.io/badge/licence-Apache%202.0-blue.svg)](LICENSE)
[![Open in Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/bicher20/FSM-API-Copilote)

<p align="center"><img src="skill/assets/banner.svg" alt="FSM-API-Copilote" width="100%"></p>

**Send your jobs and your technicians, get optimised routes back.** This repository is the integration copilot
for the **Nomadia Scheduler API** (route planning, field service, delivery), for developers and teams who want to
go from an Excel export to a plan: a set of `nomadia` commands and a skill for AI agents.

> 🇫🇷 Français : [README.md](README.md). Most of the skill's reference docs and messages are in French;
> commands, file formats and the API itself are language-neutral.

🗺️ **Live demo, no account needed**: [23 real plans across some twenty trades, replayable hour by hour](https://bicher20.github.io/FSM-API-Copilote/en/).

[![Real plan computed by the API: heating and air-conditioning maintenance in Lyon](skill/assets/demo-plan-lyon.jpg)](https://bicher20.github.io/FSM-API-Copilote/en/maintenance_cvc_lyon.html)
<sub>Real plan returned by the API (test environment) for 6 technicians and 25 jobs in Lyon — click for the interactive map.</sub>

## Your plan in 15 minutes

You need Python 3.10+ and a customer file with **postal addresses** (no GPS coordinates needed).

```bash
pip install "git+https://github.com/bicher20/FSM-API-Copilote"   # no dependencies
nomadia essai my-trial          # creates my-trial/jobs.csv and resources.csv: paste in your customers and technicians
nomadia essai my-trial --demo   # the whole journey locally, no key (simulated positions and plan)
export NOMADIA_TEST_API_KEY="…" # your test key, see below
nomadia essai my-trial --yes    # addresses geocoded, real plan computed by Nomadia
```

You get `my-trial/plan.html`: a map with one route per technician, unscheduled jobs with their likely cause, and
late arrivals. The cost is shown before every call, addresses that cannot be found are listed line by line, and an
address already geocoded is never paid for twice.

Timed walkthrough and what to do if you get stuck (in French): [ESSAI-PILOTE.md](ESSAI-PILOTE.md). Nothing to
install: use the Codespaces button above. Every command, and installing the skill in your AI agent:
[docs/en/commandes.md](docs/en/commandes.md).

## API key: which one, where, and when you need one

**Only one key is ever used: the Nomadia TEST environment key**, stored in the `NOMADIA_TEST_API_KEY`
environment variable. No production key for now, and no other key (maps, Google…) is ever requested.

| What you are doing | Key? |
|---|---|
| Browsing the [live demo](https://bicher20.github.io/FSM-API-Copilote/en/) | **none**, no account either |
| `nomadia demo`, `nomadia map … --demo`, the local sandbox | **none** (local simulator, nothing leaves your machine) |
| Checking a request (`doctor`), estimating the cost (`run` without `--yes`), converting a CSV, generating a client | **none** (free, local) |
| Computing a real plan (`run --yes`), geocoding, comparing two real scenarios, paid tools of the MCP server | **the test key** |

- **Where to create it**: https://scheduler-api-test.nomadia-app.com/dashboard/cles-api (create an account if
  needed, then a key). It is **shown only once**: copy it straight away. At most 5 keys per account.
- **Where to put it**: in an environment variable, never in a committed file or in a message.
  `export NOMADIA_TEST_API_KEY="…"` (macOS, Linux) or `$env:NOMADIA_TEST_API_KEY="…"` (Windows PowerShell).
- **If it has been shared in clear text** (email, chat, screenshot): delete it on the portal and create a new one.
- **Common messages**: `401 invalid_api_key` = key missing, copied wrongly or created on another portal;
  `402 trial_no_credits` = no trial credits left. “API KEY REQUIRED” written on a map = an old version of the page
  kept by the browser (map tiles, not Nomadia): reload with Ctrl + Shift + R.

## Depending on who you are

- **Software vendor** (FSM, ERP, CRM, CMMS…) offering optimisation to your customers: recommended architecture
  (job queue, 45 s of computation, per-customer keys, geocoding cache) → [docs/en/editeurs.md](docs/en/editeurs.md)
- **Developer, in your own language** (Java, C#, PHP, Go, Ruby, TypeScript… 10 languages): `nomadia snippet --detect .`
  gives you a ready-made client, tested in CI. OpenAPI and Postman too → [docs/en/langages.md](docs/en/langages.md)
- **Your AI agent does the work** (Claude, Cursor, VS Code): the MCP server gives it 8 `nomadia_*` tools, with a dry
  run until you confirm → [docs/en/mcp.md](docs/en/mcp.md)
- **Pre-sales, decision maker, DPO**: live demo, pilot kit, decision-maker file, security and GDPR →
  [docs/en/avant-vente.md](docs/en/avant-vente.md)
- **IT services firm, integrator**: estimate (`fit`, `estimate`), plug in without breaking anything (integration
  mode, shadow, fallback), deliver to the client → [docs/en/esn.md](docs/en/esn.md)
- **Everything else**: what each tool does, what the API can do, examples by sector →
  [docs/en/fonctionnalites.md](docs/en/fonctionnalites.md); repository contents, status, contributing →
  [docs/en/depot.md](docs/en/depot.md)

## Limits of the self-service offer

- **Test environment only** for now: no production key. The copilot never reads a production key without your
  explicit confirmation.
- **2,000 jobs and 50 resources per call.** Beyond that, `nomadia split` cuts the payload into batches, but
  optimisation does not cross batches.
- **Outside API v1**: two-person crews, spare parts stock, ordering between jobs, bounded horizon, recurring
  availability. That is [Nomadia's full offer](skill/reference/offre-complete-nomadia.md) (in French);
  `nomadia fit` tells you in 2 minutes.
- **`--demo` mode and the sandbox are simulators**: they check your data, not the quality of the plan. No gain is
  quantified before a real computation.

## Licence

[Apache 2.0](LICENSE) — free to use, including commercially, as long as you credit the source ([NOTICE](NOTICE)).

## Contact

**Marouane Bicher** — solutions engineer, Nomadia expert · +33 7 80 90 16 25 · contact details also on the
[live demo](https://bicher20.github.io/FSM-API-Copilote/en/) · or describe your need in the
[GitHub form](https://github.com/bicher20/FSM-API-Copilote/issues/new?template=besoin.yml).
