# FSM-API-Copilote — Nomadia Scheduler API, ready to use

<p align="center"><img src="skill/assets/banner.svg" alt="FSM-API-Copilote" width="100%"></p>

**Send your jobs and technicians, get optimized routes.** This repo is the integration copilot for the
**Nomadia Scheduler API** (field service, routing, delivery): a skill for AI agents (Claude Code, Cursor,
Copilot…) **and** command-line tools. Python 3 standard library only — nothing else to install.

> Most docs and messages are in French; commands and file formats are language-neutral.
> The API v1 schema follows Nomadia's public docs (2026-12-03). It has not yet been confirmed by a live call.

**API key**: only one is ever needed, the Nomadia **test environment** key (`NOMADIA_TEST_API_KEY`), created at
https://scheduler-api-test.nomadia-app.com/dashboard/cles-api (shown once). Not needed to view the live demo, to run
`nomadia demo` / the local sandbox, or to validate a request and estimate its cost; only for real calls.

**Live demo**: [23 real plans across some twenty industries, up to 800 deliveries, replayable hour by hour](https://bicher20.github.io/FSM-API-Copilote/), computed by the real API.

[![Real plan from the API: HVAC maintenance in Lyon](skill/assets/demo-plan-lyon.jpg)](https://bicher20.github.io/FSM-API-Copilote/maintenance_cvc_lyon.html)

## Start here, by role

| You are… | Start with |
|---|---|
| **Developer** | `python skill/scripts/nomadia.py demo` — a first plan in 10 s, no key, no network (local simulator) |
| **Integrator / IT services firm** | `nomadia.py fit` (v1 or full offer?) → `nomadia.py estimate /client-repo` (effort range) → integration mode: `nomadia.py scan` + `nomadia.py adapter` (generated adapter, off / shadow / on modes, automatic fallback) → `nomadia.py report` (one-page trial report) |
| **Decision maker** | [skill/reference/dossier-decideur.md](skill/reference/dossier-decideur.md): risk-free trial protocol, exit criteria written upfront, one-variable rollback |
| **DPO / security** | [skill/reference/securite-rgpd.md](skill/reference/securite-rgpd.md): pseudonymized IDs, no names sent, questions to ask Nomadia |
| **Java, .NET, Go…** | [OpenAPI 3](skill/reference/openapi-v1.json) + [Postman collection](skill/reference/nomadia.postman_collection.json) (unofficial, checked against the validator in CI) |

## Quick start

Install without cloning (Python 3.10+, no dependencies): `pip install "git+https://github.com/bicher20/FSM-API-Copilote"`,
then `nomadia demo`. MCP server for Claude / Cursor / VS Code: `uvx --from git+https://github.com/bicher20/FSM-API-Copilote nomadia-mcp`.

From a clone:

```bash
git clone https://github.com/bicher20/FSM-API-Copilote && cd FSM-API-Copilote
python skill/scripts/nomadia.py demo
python skill/scripts/nomadia.py init my-project          # CSV templates + .env.example
python skill/scripts/nomadia.py convert my-project/jobs.csv my-project/resources.csv -o payload.json
python skill/scripts/nomadia.py doctor payload.json      # free validation + recommendations
python skill/scripts/nomadia.py run payload.json         # dry run: max cost, nothing sent
export NOMADIA_TEST_API_KEY="…"                          # TEST account key, never production
python skill/scripts/nomadia.py run payload.json --yes   # real call + plan analysis
```

## Commitments

- **Test account by default**: the production key is never read without `NOMADIA_ENV=prod` and `NOMADIA_CONFIRM_PROD=yes`.
- **Nothing existing is modified** in a client codebase except one call site, on a dedicated branch.
- **No invented gains**: the local sandbox is a simulator; only the real test account produces numbers you can use.
- **Honest fit**: needs outside API v1 (crews, spare parts, job ordering) are flagged early, not worked around.
- **Doc watch**: a weekly GitHub Action opens an issue if the public docs diverge from the skill's schema.

## Contact

Marouane Bicher — Nomadia — marouane.bicher@nomadia.com — +33 7 80 90 16 25
