# Installer et utiliser les commandes

[← Retour au README](../README.md) · 🇬🇧 [English](en/commandes.md)

Toutes les commandes visent l'environnement de **test** `https://scheduler-api-test.nomadia-app.com/api` par
défaut. Pour la clé : [Clé API : laquelle, où, et quand](../README.md#clé-api--laquelle-où-et-quand-il-en-faut-une).

## Installer

**Sans cloner** (Python 3.10+, aucune dépendance) :

```bash
pip install "git+https://github.com/bicher20/FSM-API-Copilote"     # commandes `nomadia` et `nomadia-mcp`
nomadia demo                                                        # premier plan en 10 s, sans clé
```
(ou sans rien installer : `uvx --from git+https://github.com/bicher20/FSM-API-Copilote nomadia demo`, ou le bouton
[Codespaces](https://codespaces.new/bicher20/FSM-API-Copilote))

**En clonant le dépôt** (pour installer le skill dans ton agent IA) :

```bash
git clone https://github.com/bicher20/FSM-API-Copilote && cd FSM-API-Copilote
python install.py            # installe le skill (Claude Code : ~/.claude/skills/nomadia) — python 3, rien d'autre
python install.py --check    # facultatif : vérifie que tout fonctionne
```

Depuis le dépôt cloné, la commande `nomadia` s'appelle `python skill/scripts/nomadia.py`.

## Avec un agent IA

Après `python install.py`, relance ton agent et dis-lui simplement :

> « Utilise le skill nomadia : voici mon fichier d'interventions et la liste de mes techniciens, planifie mes tournées. »

Il inspecte ton projet, ne te pose que les questions utiles, écrit le payload, le valide, estime le coût et
fait l'appel — puis te traduit le résultat en chiffres business.

Agent-agnostique : tout fonctionne avec n'importe quel agent ayant accès à des fichiers et à un shell
(Python 3 suffit, aucune dépendance à installer). Pour que l'agent appelle l'API directement : [serveur MCP](mcp.md).

## Le parcours le plus court : `nomadia essai`

Tu as un fichier de clients avec des **adresses postales** (pas besoin de GPS) :

```bash
nomadia essai mon-essai          # 1. crée mon-essai/jobs.csv et resources.csv : colle tes clients et tes techniciens
nomadia essai mon-essai --demo   # 2. tout le parcours en local, sans clé (positions et plan simulés)
nomadia essai mon-essai --yes    # 3. avec NOMADIA_TEST_API_KEY : adresses géocodées, vrai plan → mon-essai/plan.html
```
Ton plan sur une carte en 15 minutes. Coût affiché avant chaque appel, adresses introuvables listées ligne par ligne,
adresses déjà géocodées jamais repayées. Depuis le dépôt cloné : `python skill/scripts/nomadia.py essai mon-essai`.
Pas à pas chronométré : [ESSAI-PILOTE.md](../ESSAI-PILOTE.md).

## Le parcours détaillé, étape par étape

<p align="center"><img src="../skill/assets/workflow.svg" alt="Du CSV au plan en 5 étapes" width="100%"></p>

```bash
python skill/scripts/nomadia.py demo                  # un premier plan en 10 s, sans clé ni réseau (simulateur)
python skill/scripts/nomadia.py init mon-projet       # jobs.csv + resources.csv modèles + .env.example
# … remplis les CSV (adresses postales ou coordonnées GPS, durées, fenêtres, compétences) …
python skill/scripts/nomadia.py convert mon-projet/jobs.csv mon-projet/resources.csv -o payload.json   # géocode les adresses (clé de test, ou --demo)
python skill/scripts/nomadia.py doctor payload.json   # valide + recommandations, gratuit
python skill/scripts/nomadia.py run payload.json      # dry run : coût maximum, rien n'est envoyé
export NOMADIA_TEST_API_KEY="…"                       # clé de ton compte TEST (PowerShell : $env:NOMADIA_TEST_API_KEY="…")
python skill/scripts/nomadia.py run payload.json --yes   # appel réel + analyse du plan
python skill/scripts/nomadia.py map payload.json --demo --lang en -o plan.html   # le plan sur une carte, interface en anglais
```

## Toutes les commandes

`nomadia COMMANDE --help` affiche l'aide de chaque commande. Les anciens scripts de `skill/scripts/` restent
utilisables seuls.

| Commande | Ce qu'elle fait |
|---|---|
| `essai DOSSIER` | tes CSV (adresses) → géocodage → plan → carte, en une commande (`--demo` sans clé) |
| `demo` | premier plan sans clé ni réseau (sandbox en mémoire) |
| `init DOSSIER` | dossier de départ : CSV modèles + `.env.example` |
| `convert` | `jobs.csv resources.csv -o payload.json` (géocode les adresses ; `--template DOSSIER`) |
| `doctor` | valide un payload puis recommande des améliorations (gratuit) |
| `validate` · `recommend` | validation seule · recommandations seules (payload ou réponse) |
| `run` | dry run puis appel réel (`--yes`), enregistre et analyse la réponse |
| `map` | carte HTML du plan : payload + réponse (ou `--demo`) ; `--lang en` pour l'anglais |
| `migrate` | ancien schéma → API v1 |
| `sandbox` | sandbox locale sur 127.0.0.1:8787 : simulateur de l'API (pas le moteur Nomadia) |
| `scan` · `adapter` | mode intégration : scanner un dépôt client (lecture seule) · générer l'adaptateur (off/shadow/on) |
| `mcp` | serveur MCP pour agents IA (stdio) ; `--self-test` pour vérifier — voir [mcp.md](mcp.md) |
| `snippet` | client dans TON langage : `--lang java\|csharp\|php\|go\|ruby\|typescript\|…` ou `--detect /depot` — voir [langages.md](langages.md) |
| `fit` | test d'adéquation en 2 min : API v1 ou offre complète ? |
| `estimate` | ESN : fourchette d'effort d'intégration à partir du dépôt client — voir [esn.md](esn.md) |
| `report` | rapport d'une page sur le journal du mode shadow (`--md`) |
| `split` | découper un payload > 50 ressources / 2 000 jobs en lots (`essai` le fait seul) |
| `kpi` | indicateurs clés d'un ou plusieurs plans (planifiés, durée, trajet, km, shifts, moyennes) ; compare avec un autre moteur fourni en CSV |
| `compare` · `loadtest` · `match` | comparer deux configurations · générer un payload de charge · rapprocher des champs client du vocabulaire Nomadia |
| `live` | test réel sur l'environnement de test (clé `NOMADIA_TEST_API_KEY`) |
| `watch` | comparer toute la doc publique (OpenAPI et chaque page) au skill : diff exact, fichiers à revoir (réseau requis) |
| `update` | le skill est-il à jour ? la doc publique a-t-elle changé depuis cette version ? (`--quiet` : muet si tout va bien) |
| `openapi` | régénérer l'OpenAPI et la collection Postman |
| `adoption` | pilote : rapport d'usage (vues, clones, retours pilote) via `gh`, sans pistage — voir [avant-vente.md](avant-vente.md) |

## Payloads écrits avant la version 2.8

**Version 2.8 — API v1.** Le skill suit la doc publique du Scheduler API du 03/12/2026. Si tu as des
payloads écrits avant (`sla`, `requirements`, `custom_duration`…), ils doivent être convertis :
`python skill/scripts/migrate_payload.py ancien.json -o nouveau.json` (ou `nomadia migrate`).
[Détails](../skill/CHANGELOG.md).

## Pour aller plus loin

- Guide pas à pas pour un client qui reçoit le skill : [skill/ONBOARDING.md](../skill/ONBOARDING.md).
- Diagnostic par symptôme : [skill/troubleshooting.md](../skill/troubleshooting.md).
- Ce que fait chaque outil : [fonctionnalites.md](fonctionnalites.md).
