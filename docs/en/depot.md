# The repository: contents, status, contributing

[← Back to the README](../../README.en.md) · 🇫🇷 [Français](../depot.md)

## What's in the repository

```
install.py                 cross-platform installer (+ --check)
skill/                     ← the skill: everything that gets installed on the client side
  SKILL.md                 copilot procedure + key facts about API v1
  ONBOARDING.md            first contact: installation → key → first call → network troubleshooting
  llms.txt                 index for an AI agent discovering the skill
  troubleshooting.md       diagnosis by symptom (HTTP errors, unscheduled job, odd-looking plan)
  reference/               field schema, KPIs, full offer, needs discovery, interview
  scripts/                 nomadia (entry point) · doctor · run · scan_codebase · generate_adapter · sandbox_server ·
                           csv_to_payload · migrate_payload · validate · recommend · compare_scenarios ·
                           generate_load_test · match_data_model · interview_state · mcp_server … + tests
  viewer/                  plan viewer (map, schedule, analysis) and demo site home page, in French and English
  snippets/                ready-made clients in 10 languages (Python, JavaScript, TypeScript, Java, C#, PHP, Go, Ruby…)
  templates/               integration adapter templates (Python, Node)
  assets/                  SVG diagrams (banner, 5-step workflow, data model)
  examples/                valid payloads (+ offre-complete/: shapes outside the API, never to be sent)
app/index.html             sales discovery copilot as a chat (one page, no dependencies)
docs/                      detailed pages linked from the README (docs/en/: in English)
pilote/                    kit for the pilot with prospects (invitation, tracking sheet, report)
vendor-docs/               dated snapshot of the public docs (schema-2026-12-03.md) + archive of the old schema
internal/                  (not versioned, see .gitignore) sales material reserved for Nomadia: keep in a private repository
scripts/package_for_client.py   versioned package for a client (zip)
```

What each skill file is for (“when to open what”, in French): [skill/SKILL.md](../../skill/SKILL.md), section 5.

## Status

- The skill's schema is **identical to the official OpenAPI** published in the readme.io documentation (checked on
  4 Dec 2026; the `doc-watch.yml` GitHub Action checks it again every Monday and opens an issue if they differ).
- **Also checked with real calls** on the test environment (4 Dec 2026: scheduling, rejection of unknown fields,
  geocoding, credits), checked again every Monday by `live-check.yml`.
- Spotted a difference? [FEEDBACK.md](../../FEEDBACK.md).
- Releases: a `vX.Y` tag publishes a release with the skill ready to install. History: [CHANGELOG](../../skill/CHANGELOG.md).

## Contributing

[CONTRIBUTING.md](../../CONTRIBUTING.md). CI: `python install.py --check` (Linux, Windows, macOS; Python 3.10 and 3.13).

Licence: [Apache 2.0](../../LICENSE) — free to use, including commercially, as long as you credit the source ([NOTICE](../../NOTICE)).
