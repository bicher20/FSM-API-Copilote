# Pre-sales, decision makers and DPOs

[← Back to the README](../../README.en.md) · 🇫🇷 [Français](../avant-vente.md)

## Showing it

- **The [live demo](https://bicher20.github.io/FSM-API-Copilote/en/)** ([en français](https://bicher20.github.io/FSM-API-Copilote/)):
  23 real plans across some twenty trades, up to 800 deliveries, replayable hour by hour. No key, no account.
- **The prospect's plan on a map**: `nomadia map --lang en` (standalone HTML page, routes in colour, late arrivals
  and unscheduled jobs; `--demo` = simulator, tell the prospect).
- **A trial on their own addresses** in 15 minutes: [ESSAI-PILOTE.md](../../ESSAI-PILOTE.md) (in French).

## Discovering the need

`app/index.html` is a discovery copilot in **chat** form (a single HTML page, no backend, no API key, free,
deployable on any static host): it asks a field service prospect the right questions, theme by theme, and every
question maps to the exact field in the model. At the end: a brief you can copy. It is a scripted sequence, not a
conversational AI engine. The interface is in French.

`nomadia fit` (2 minutes) says early whether the need fits API v1 or calls for the full offer.

## Running a pilot with prospects

The kit lives in [`pilote/`](../../pilote/) (in French): [invitation emails](../../pilote/invitation.md),
[tracking sheet](../../pilote/grille-de-suivi.md), [report template](../../pilote/bilan.md). Prospects follow
[ESSAI-PILOTE.md](../../ESSAI-PILOTE.md) and send their feedback through the
[pilot feedback form](https://github.com/bicher20/FSM-API-Copilote/issues/new?template=retour-pilote.yml).
`nomadia adoption --md report.md` sums up usage (views, clones, feedback, time per step), with no tracking at all.

## Decision maker (CIO, operations)

What matters to you: a risk-free trial, figures on your own data, a decision you can defend.
Start with the [decision-maker file](../../skill/reference/dossier-decideur.md) (in French): trial protocol, exit
criteria, reversibility. Then `nomadia map`: the plan on a map. The figures:
[`kpis-metier.md`](../../skill/reference/kpis-metier.md) and `nomadia compare` (before/after measured, never promised).

## DPO / security

What matters to you: which data leaves your systems, where the key goes. Read
[Security and GDPR](../../skill/reference/securite-rgpd.md) (in French): IDs can be pseudonymised, no names sent,
questions to ask Nomadia.

## Handing the repository over to Nomadia

GitHub organisation, demo address, PyPI, production address: [PASSAGE-CHEZ-NOMADIA.md](../../PASSAGE-CHEZ-NOMADIA.md) (in French).
