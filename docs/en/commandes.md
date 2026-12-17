# Installing and using the commands

[← Back to the README](../../README.en.md) · 🇫🇷 [Français](../commandes.md)

Every command targets the **test** environment `https://scheduler-api-test.nomadia-app.com/api` by default.
For the key, see [API key: which one, where, and when](../../README.en.md#api-key-which-one-where-and-when-you-need-one).

## Installing

**Without cloning** (Python 3.10+, no dependencies):

```bash
pip install "git+https://github.com/bicher20/FSM-API-Copilote"     # `nomadia` and `nomadia-mcp` commands
nomadia demo                                                        # first plan in 10 s, no key needed
```
(or with nothing installed: `uvx --from git+https://github.com/bicher20/FSM-API-Copilote nomadia demo`, or the
[Codespaces](https://codespaces.new/bicher20/FSM-API-Copilote) button)

**By cloning the repository** (to install the skill in your AI agent):

```bash
git clone https://github.com/bicher20/FSM-API-Copilote && cd FSM-API-Copilote
python install.py            # installs the skill (Claude Code: ~/.claude/skills/nomadia) — Python 3, nothing else
python install.py --check    # optional: checks that everything works
```

From the cloned repository, the `nomadia` command is `python skill/scripts/nomadia.py`.

## With an AI agent

After `python install.py`, restart your agent and simply say:

> “Use the nomadia skill: here is my job file and my list of technicians, plan my routes.”

It looks at your project, asks only the questions that matter, writes the payload, validates it, estimates the
cost and makes the call — then turns the result into business figures.

Agent-agnostic: everything works with any agent that has access to files and a shell (Python 3 is enough,
nothing else to install). To let the agent call the API directly: [MCP server](mcp.md).

## The shortest path: `nomadia essai`

You have a customer file with **postal addresses** (no GPS coordinates needed):

```bash
nomadia essai my-trial          # 1. creates my-trial/jobs.csv and resources.csv: paste in your customers and technicians
nomadia essai my-trial --demo   # 2. the whole journey locally, no key (simulated positions and plan)
nomadia essai my-trial --yes    # 3. with NOMADIA_TEST_API_KEY: addresses geocoded, real plan → my-trial/plan.html
```
Your plan on a map in 15 minutes. The cost is shown before every call, addresses that cannot be found are listed line
by line, and addresses already geocoded are never paid for twice. From the cloned repository:
`python skill/scripts/nomadia.py essai my-trial`. Timed walkthrough (in French): [ESSAI-PILOTE.md](../../ESSAI-PILOTE.md).

## The detailed path, step by step

<p align="center"><img src="../../skill/assets/workflow.svg" alt="From CSV to plan in 5 steps" width="100%"></p>

```bash
python skill/scripts/nomadia.py demo                  # a first plan in 10 s, no key, no network (simulator)
python skill/scripts/nomadia.py init my-project       # template jobs.csv + resources.csv + .env.example
# … fill in the CSV files (postal addresses or GPS coordinates, durations, time windows, skills) …
python skill/scripts/nomadia.py convert my-project/jobs.csv my-project/resources.csv -o payload.json   # geocodes the addresses (test key, or --demo)
python skill/scripts/nomadia.py doctor payload.json   # validation + recommendations, free
python skill/scripts/nomadia.py run payload.json      # dry run: maximum cost, nothing is sent
export NOMADIA_TEST_API_KEY="…"                       # your TEST account key (PowerShell: $env:NOMADIA_TEST_API_KEY="…")
python skill/scripts/nomadia.py run payload.json --yes   # real call + plan analysis
python skill/scripts/nomadia.py map payload.json --demo --lang en -o plan.html   # the plan on a map, English interface
```

## All commands

`nomadia COMMAND --help` shows the help for each command. The older scripts in `skill/scripts/` still work on
their own. The command output is in French.

| Command | What it does |
|---|---|
| `essai FOLDER` | your CSV files (addresses) → geocoding → plan → map, in one command (`--demo` with no key) |
| `demo` | first plan with no key and no network (in-memory sandbox) |
| `init FOLDER` | starter folder: template CSV files + `.env.example` |
| `convert` | `jobs.csv resources.csv -o payload.json` (geocodes the addresses; `--template FOLDER`) |
| `doctor` | validates a payload, then suggests improvements (free) |
| `validate` · `recommend` | validation only · recommendations only (payload or response) |
| `run` | dry run, then real call (`--yes`); saves and analyses the response |
| `map` | HTML map of the plan: payload + response (or `--demo`); `--lang en` for English |
| `migrate` | old schema → API v1 |
| `sandbox` | local sandbox on 127.0.0.1:8787: an API simulator (not the Nomadia engine) |
| `scan` · `adapter` | integration mode: scan a client repository (read-only) · generate the adapter (off/shadow/on) |
| `mcp` | MCP server for AI agents (stdio); `--self-test` to check it — see [mcp.md](mcp.md) |
| `snippet` | client in YOUR language: `--lang java\|csharp\|php\|go\|ruby\|typescript\|…` or `--detect /repo` — see [langages.md](langages.md) |
| `fit` | 2-minute fit test: API v1 or full offer? |
| `estimate` | IT services firms: integration effort range from the client repository — see [esn.md](esn.md) |
| `report` | one-page report on the shadow-mode log (`--md`) |
| `split` | split a payload with > 50 resources / 2,000 jobs into batches (`essai` does it on its own) |
| `kpi` | key indicators of one or more plans (planned, duration, travel, km, shifts, averages); compares with another engine's plan given as CSV |
| `compare` · `loadtest` · `match` | compare two configurations · generate a load-test payload · map client fields to Nomadia vocabulary |
| `live` | live check on the test environment (`NOMADIA_TEST_API_KEY` key) |
| `watch` | compare the whole public doc (OpenAPI and every page) with the skill: exact diff, files to review (network needed) |
| `update` | is the skill up to date? has the public doc changed since this version? (`--quiet`: silent when all is well) |
| `openapi` | regenerate the OpenAPI file and the Postman collection |
| `adoption` | pilot: usage report (views, clones, pilot feedback) through `gh`, no tracking — see [avant-vente.md](avant-vente.md) |

## Payloads written before version 2.8

**Version 2.8 — API v1.** The skill follows the public Scheduler API documentation dated 3 Dec 2026. If you
have payloads written before that (`sla`, `requirements`, `custom_duration`…), they need converting:
`python skill/scripts/migrate_payload.py old.json -o new.json` (or `nomadia migrate`).
[Details](../../skill/CHANGELOG.md).

## Going further

- Step-by-step guide for a client receiving the skill (in French): [skill/ONBOARDING.md](../../skill/ONBOARDING.md).
- Diagnosis by symptom (in French): [skill/troubleshooting.md](../../skill/troubleshooting.md).
- What each tool does: [fonctionnalites.md](fonctionnalites.md).
