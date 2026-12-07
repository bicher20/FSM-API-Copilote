# FSM-API-Copilote — le Scheduler API de Nomadia, prêt à l'emploi

[![Tests](https://github.com/bicher20/FSM-API-Copilote/actions/workflows/tests.yml/badge.svg)](https://github.com/bicher20/FSM-API-Copilote/actions/workflows/tests.yml)
[![Test réel](https://github.com/bicher20/FSM-API-Copilote/actions/workflows/live-check.yml/badge.svg)](https://github.com/bicher20/FSM-API-Copilote/actions/workflows/live-check.yml)
[![Veille doc](https://github.com/bicher20/FSM-API-Copilote/actions/workflows/doc-watch.yml/badge.svg)](https://github.com/bicher20/FSM-API-Copilote/actions/workflows/doc-watch.yml)
[![Licence Apache 2.0](https://img.shields.io/badge/licence-Apache%202.0-blue.svg)](LICENSE)
[![Ouvrir dans Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/bicher20/FSM-API-Copilote)

<p align="center"><img src="skill/assets/banner.svg" alt="FSM-API-Copilote" width="100%"></p>

**Donne tes interventions et tes techniciens, obtiens des tournées optimisées.** Ce repo est le copilote
d'intégration du **Scheduler API de Nomadia** (planning de tournées, field service, livraison) : un skill
pour agent IA (Claude Code, Cursor, Copilot…) **et** des outils en ligne de commande, pour passer de
« j'ai un export Excel » à « j'ai un plan » en quelques minutes.

> 🇬🇧 English: [README.en.md](README.en.md)

> **Version 2.8 — API v1.** Le skill suit la doc publique du Scheduler API du 03/12/2026. Si tu as des
> payloads écrits avant (`sla`, `requirements`, `custom_duration`…), ils doivent être convertis :
> `python skill/scripts/migrate_payload.py ancien.json -o nouveau.json`. [Détails](skill/CHANGELOG.md).

> 🧪 **Ton plan en 15 minutes, avec tes adresses** : `nomadia essai mon-essai` ([pas à pas](ESSAI-PILOTE.md)) · 🗺️ **Démo en ligne** : [23 plans réels dans une vingtaine de métiers, jusqu'à 800 livraisons, à rejouer heure par heure](https://bicher20.github.io/FSM-API-Copilote/) ([in English](https://bicher20.github.io/FSM-API-Copilote/en/))

[![Plan réel calculé par l'API : maintenance chauffage et clim à Lyon](skill/assets/demo-plan-lyon.jpg)](https://bicher20.github.io/FSM-API-Copilote/maintenance_cvc_lyon.html)
<sub>Plan réel renvoyé par l'API (environnement de test) pour 6 techniciens et 25 interventions à Lyon — cliquer pour la carte interactive.</sub>

## Par où commencer, selon ton rôle

| Tu es… | Ce qui t'importe | Commence par |
|---|---|---|
| **Développeur** | un premier résultat en 10 minutes, sans clé | `python skill/scripts/nomadia.py demo` (ou le bouton Codespaces : rien à installer), puis [Démarrer en 3 minutes](#démarrer-en-3-minutes) |
| **Utilisateur d'un agent IA** (Claude, Cursor, VS Code) | que l'agent appelle l'API lui-même, sans risque | [serveur MCP](#serveur-mcp--lapi-dans-ton-agent-ia) : 7 outils `nomadia_*`, essai à blanc tant que tu n'as pas confirmé |
| **Intégrateur / ESN** | chiffrer vite, ne rien casser chez le client, réutiliser | `nomadia.py fit` → `nomadia.py estimate /depot-client` → [mode intégration](skill/reference/integration-mode.md) (adaptateur généré, shadow, repli) → `nomadia.py report` |
| **Décideur (DSI, ops)** | un essai sans risque, des chiffres sur tes données, une décision défendable | [Dossier décideur](skill/reference/dossier-decideur.md) : protocole d'essai, critères de sortie, réversibilité ; `nomadia.py map` : le plan sur une carte |
| **DPO / sécurité** | quelles données sortent, où va la clé | [Sécurité et RGPD](skill/reference/securite-rgpd.md) : ids pseudonymisables, aucun nom envoyé, questions à poser à Nomadia |
| **Développeur Java, C#, PHP, Go, Ruby, TypeScript…** | du code dans SON langage, pas du Python | `nomadia.py snippet --detect .` → [client prêt dans 10 langages](skill/snippets/README.md), vérifiés en CI ; sinon [OpenAPI](skill/reference/openapi-v1.json) + [Postman](skill/reference/nomadia.postman_collection.json) |

**Engagements du copilote** : compte **test** par défaut (la clé de prod n'est jamais lue sans confirmation
explicite) · rien d'existant modifié chez le client sauf un point d'appel · aucun chiffre de gain inventé (la
sandbox est un simulateur) · « ce n'est pas pour vous » dit tôt quand le besoin sort de l'API v1.

## Clé API : laquelle, où, et quand il en faut une

**Une seule clé sert : la clé de l'environnement de TEST de Nomadia**, rangée dans la variable
`NOMADIA_TEST_API_KEY`. Pas de clé de production pour l'instant ; aucune autre clé (carte, Google…) n'est demandée.

| Ce que tu fais | Clé ? |
|---|---|
| Regarder la [démo en ligne](https://bicher20.github.io/FSM-API-Copilote/) | **aucune**, ni compte |
| `nomadia demo`, `nomadia map … --demo`, la sandbox locale | **aucune** (simulateur local, rien ne sort de ta machine) |
| Vérifier une requête (`doctor`), estimer le coût (`run` sans `--yes`), convertir un CSV, générer un client | **aucune** (gratuit, local) |
| Calculer un vrai plan (`run --yes`), géocoder, comparer deux scénarios réels, outils payants du serveur MCP | **la clé de test** |

**Où la créer :** https://scheduler-api-test.nomadia-app.com/dashboard/cles-api (crée ton compte si besoin,
puis crée une clé). Elle n'est **affichée qu'une fois** : copie-la tout de suite. 5 clés au plus par compte.

**Où la mettre :** dans une variable d'environnement, jamais dans un fichier commité ni dans un message.
```bash
export NOMADIA_TEST_API_KEY="…"          # macOS / Linux
$env:NOMADIA_TEST_API_KEY="…"            # Windows PowerShell
```
**Si elle a circulé en clair** (mail, chat, capture), supprime-la sur le portail et crée-en une autre.
**Messages fréquents :** `401 invalid_api_key` = clé absente, mal copiée ou créée sur un autre portail ;
`402 trial_no_credits` = plus de crédits d'essai. « API KEY REQUIRED » écrit sur une carte = ancienne version
de la page gardée par le navigateur (fond de carte, pas Nomadia) : recharger avec Ctrl + Maj + R.

## Démarrer en 3 minutes

**Le parcours le plus court** — tu as un fichier de clients avec des **adresses postales** (pas besoin de GPS) :

```bash
nomadia essai mon-essai          # 1. crée mon-essai/jobs.csv et resources.csv : colle tes clients et tes techniciens
nomadia essai mon-essai --demo   # 2. tout le parcours en local, sans clé (positions et plan simulés)
nomadia essai mon-essai --yes    # 3. avec NOMADIA_TEST_API_KEY : adresses géocodées, vrai plan → mon-essai/plan.html
```
Ton plan sur une carte en 15 minutes. Coût affiché avant chaque appel, adresses introuvables listées ligne par ligne,
adresses déjà géocodées jamais repayées. Depuis le dépôt cloné : `python skill/scripts/nomadia.py essai mon-essai`.
Les commandes détaillées ci-dessous restent disponibles.

<p align="center"><img src="skill/assets/workflow.svg" alt="Du CSV au plan en 5 étapes" width="100%"></p>

```bash
git clone https://github.com/bicher20/FSM-API-Copilote && cd FSM-API-Copilote
python install.py            # installe le skill (Claude Code : ~/.claude/skills/nomadia) — python 3, rien d'autre
python install.py --check    # facultatif : vérifie que tout fonctionne
```

Puis, **avec un agent IA**, relance-le et dis-lui simplement :

> « Utilise le skill nomadia : voici mon fichier d'interventions et la liste de mes techniciens, planifie mes tournées. »

Il inspecte ton projet, ne te pose que les questions utiles, écrit le payload, le valide, estime le coût et
fait l'appel — puis te traduit le résultat en chiffres business.

**Installer sans cloner** (Python 3.10+, aucune dépendance) :

```bash
pip install "git+https://github.com/bicher20/FSM-API-Copilote"     # commandes `nomadia` et `nomadia-mcp`
nomadia demo                                                        # premier plan en 10 s, sans clé
```
(ou sans rien installer : `uvx --from git+https://github.com/bicher20/FSM-API-Copilote nomadia demo`)

**Depuis le dépôt cloné**, la même commande s'appelle `python skill/scripts/nomadia.py` :

```bash
python skill/scripts/nomadia.py demo                  # un premier plan en 10 s, sans clé ni réseau (simulateur)
python skill/scripts/nomadia.py init mon-projet       # jobs.csv + resources.csv modèles + .env.example
# … remplis les CSV (adresses postales ou coordonnées GPS, durées, fenêtres, compétences) …
python skill/scripts/nomadia.py convert mon-projet/jobs.csv mon-projet/resources.csv -o payload.json   # géocode les adresses (clé de test, ou --demo)
python skill/scripts/nomadia.py doctor payload.json   # valide + recommandations, gratuit
python skill/scripts/nomadia.py run payload.json      # dry run : coût maximum, rien n'est envoyé
export NOMADIA_TEST_API_KEY="…"                       # clé de ton compte TEST (PowerShell : $env:NOMADIA_TEST_API_KEY="…")
python skill/scripts/nomadia.py run payload.json --yes   # appel réel + analyse du plan
```

**Autre langage que Python ?** Une spécification OpenAPI et une collection Postman (identiques à
l'OpenAPI officiel de la doc, vérifié chaque semaine) sont dans `skill/reference/` : `openapi-v1.json`, `nomadia.postman_collection.json`.

Ta clé : voir [Clé API : laquelle, où, et quand](#clé-api--laquelle-où-et-quand-il-en-faut-une). Toutes les commandes visent
l'environnement de test `https://scheduler-api-test.nomadia-app.com/api` par défaut.

## Ce que tu obtiens

| | |
|---|---|
| **Un copilote, pas un cours** | cadre le besoin, regarde ton code avant de te poser une question, écrit et vérifie le payload |
| **Zéro mauvaise surprise** | `doctor.py` attrape *avant* l'appel ce que l'API rejetterait (champs inconnus, ids orphelins, casse des compétences, charge > capacité…) — gratuit |
| **Un coût maîtrisé** | `run.py` montre le coût maximum et n'appelle qu'avec `--yes` ; les erreurs de l'API ne coûtent rien |
| **Du CSV au plan** | `csv_to_payload.py` convertit un export Excel (interventions + techniciens) en payload |
| **Une migration sans douleur** | `migrate_payload.py` convertit l'ancien schéma et liste honnêtement ce qui n'a pas d'équivalent |
| **Brancher l'appli du client sans risque** | mode intégration : scan du dépôt, adaptateur généré (off / shadow / on + repli), compte test par défaut, tests sur sandbox locale — `reference/integration-mode.md` |
| **Une sandbox locale** | `sandbox_server.py` simule l'API (sans clé ni crédit) pour tester les échanges ; simulateur, pas le moteur Nomadia |
| **SDK et Postman** | `openapi-v1.json` + collection Postman, identiques à l'OpenAPI officiel (veille hebdo) et au validateur (tests) |
| **Chiffrer et prouver (ESN)** | `estimate` (fourchette d'effort + signaux hors v1), `report` (rapport d'essai d'une page), `split` (lots ≤ 50 ressources / 2 000 jobs, perte d'optimisation annoncée) |
| **Jamais surpris par la doc** | GitHub Action hebdo `doc-watch.yml` : ouvre une issue si la doc publique s'écarte du schéma du skill |
| **Le plan sur une carte** | `nomadia.py map` : page HTML autonome, tournées en couleur, retards et non planifiés |
| **Un plan expliqué** | taux d'allocation, jobs non planifiés *avec la cause probable*, ratio trajet/travail, retards, solde de crédits |
| **Des chiffres pour convaincre** | `reference/kpis-metier.md`, `compare_scenarios.py` (avant/après mesuré, jamais promis) |
| **Un entretien de découverte guidé** | QCM conversationnel avec état persistant et PRD final (`interview_state.py`) |
| **Des clients prêts** | `skill/snippets/client.py` et `client.js` : retry sur les seules pannes transitoires, codes d'erreur de la v1 |

## Ce que l'API sait faire (v1 self-service)

<p align="center"><img src="skill/assets/data-model.svg" alt="Modèle de données API v1" width="100%"></p>

Fenêtres horaires et priorités · compétences obligatoires · pauses et indisponibilités · ressource déjà engagée ·
heures supplémentaires et coûts · objectifs d'optimisation (`minimize_travel`, `minimize_resources`,
`maximize_on_time_starts`, `balance_workload`) · jusqu'à 2 000 jobs et 50 ressources par appel · géocodage.
Binôme, stock de pièces, ordre entre jobs, horizon borné, disponibilité récurrente : **offre complète Nomadia**
(`skill/reference/offre-complete-nomadia.md`) — contact ci-dessous.

## Ton langage

| Python | JavaScript | TypeScript | Java / Kotlin | C# / .NET | PHP | Go | Ruby | Shell | PowerShell |
|---|---|---|---|---|---|---|---|---|---|
| ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |

Un client sans dépendance par langage, **même contrat** (erreurs par code, retry 502/504 seulement, repli
`scheduleOrFallback`, environnement de test), chacun **testé à chaque commit** contre la sandbox. Le skill détecte
le langage de ton projet (`nomadia.py snippet --detect .`) et adapte ses conseils à ton écosystème (Spring,
ASP.NET, Laravel, Rails, Django, NestJS…). Détails : [`skill/snippets/README.md`](skill/snippets/README.md).

## Serveur MCP — l'API dans ton agent IA

Les agents compatibles MCP (Claude Desktop, Claude Code, Cursor, VS Code…) appellent directement :
`nomadia_validate` (gratuit) · `nomadia_schedule` · `nomadia_geocode` · `nomadia_explain_plan` ·
`nomadia_csv_to_payload` · `nomadia_fit_check` · `nomadia_code_snippet` (le client dans ton langage) · `nomadia_schema`.

- **Claude Code** : le fichier `.mcp.json` du dépôt le déclare déjà (lance Claude Code à la racine du dépôt).
- **Autres clients** (Claude Desktop, Cursor, VS Code…), **sans cloner le dépôt** — `uv` installé :
  ```json
  {"mcpServers": {"nomadia": {"command": "uvx",
    "args": ["--from", "git+https://github.com/bicher20/FSM-API-Copilote", "nomadia-mcp"],
    "env": {"NOMADIA_TEST_API_KEY": "ta clé de test"}}}}
  ```
  Après `pip install "git+https://github.com/bicher20/FSM-API-Copilote"`, mettre simplement `"command": "nomadia-mcp"`.
Garde-fous : environnement de **test**, clé jamais passée en argument ni renvoyée, et tout outil payant fait un
**essai à blanc** (coût maximum) tant que l'agent n'a pas `confirm=true` — après ton accord.

## Exemples par secteur

[`skill/examples/secteurs/`](skill/examples/secteurs/README.md) : maintenance CVC (Lyon), soins infirmiers à domicile
(Marseille), livraison d'électroménager (Île-de-France), chantiers sur deux jours (Bordeaux). Tous validés et envoyés
à l'API réelle par le test réel.

## Contenu du repo

```
install.py                 installateur multi-plateforme (+ --check)
skill/                     ← le skill : tout ce qui est installé chez le client
  SKILL.md                 procédure du copilote + faits clés de l'API v1
  ONBOARDING.md            premier contact : installation → clé → premier appel → dépannage réseau
  llms.txt                 index pour un agent IA qui découvre le skill
  troubleshooting.md       diagnostic par symptôme (erreurs HTTP, job non planifié, plan étrange)
  reference/               schéma des champs, KPIs, offre complète, découverte du besoin, entretien
  scripts/                 doctor · run · scan_codebase · generate_adapter · sandbox_server · csv_to_payload · migrate_payload · validate · recommend ·
                           compare_scenarios · generate_load_test · match_data_model · interview_state + tests
  snippets/                clients Python et JavaScript
  templates/               modèles de l'adaptateur d'intégration (Python, Node)
  assets/                  schémas SVG (banner, parcours en 5 étapes, modèle de données)
  examples/                payloads valides (+ offre-complete/ : formes hors API, jamais à envoyer)
app/index.html             copilote de découverte commerciale en chat (une page, aucune dépendance)
vendor-docs/               relevé daté de la doc publique (schema-2026-12-03.md) + archive de l'ancien schéma
internal/                  (non versionné, voir .gitignore) matériel commercial réservé à Nomadia : garder dans un dépôt privé
scripts/package_for_client.py   package versionné pour un client (zip)
```

Agent-agnostique : tout fonctionne avec n'importe quel agent ayant accès à des fichiers et à un shell
(Python 3 suffit, aucune dépendance à installer).

## Pour l'avant-vente

**Pilote avec des prospects** : le kit est dans [`pilote/`](pilote/) (mails d'invitation, grille de suivi, modèle de
bilan). Les prospects renvoient leur retour par le [formulaire « retour pilote »](https://github.com/bicher20/FSM-API-Copilote/issues/new?template=retour-pilote.yml)
et `nomadia adoption --md rapport.md` résume l'usage (vues, clones, retours, temps par étape), sans aucun pistage.
**Faire porter le dépôt par Nomadia** : [PASSAGE-CHEZ-NOMADIA.md](PASSAGE-CHEZ-NOMADIA.md).

`app/index.html` est un copilote de découverte en **chat** (une seule page HTML, sans backend ni clé API, gratuit,
déployable sur n'importe quel hébergeur statique) : il pose les bonnes questions à un prospect field service,
par thème, et chaque question est reliée au champ exact du modèle. À la fin : un brief copiable. C'est un
enchaînement scripté, pas un moteur conversationnel IA.

## Distribuer le skill à un client

Un client peut recevoir ce repo tel quel : tout ce qui n'est pas dans `skill/` (dont `internal/`) n'est jamais
installé chez lui. Règles : **une clé API par client, jamais partagée** (aucune clé en dur dans ce repo) ; **donner
la version exacte** (`version:` dans `skill/SKILL.md`, entrée du `CHANGELOG.md`) ; le client utilise son propre agent.

```bash
python scripts/package_for_client.py --client "Nom du client"   # → dist/<client>-v<version>.zip
```

## Statut et contributions

- Le schéma du skill est **identique à l'OpenAPI officiel** publié dans la doc readme.io (vérifié le 04/12/2026 ;
  la GitHub Action `doc-watch.yml` le revérifie chaque lundi et ouvre une issue en cas d'écart). **Vérifié aussi par de
  vrais appels** sur l'environnement de test (04/12/2026 : planification, rejet des champs inconnus, géocodage, crédits),
  revérifiés chaque lundi par `live-check.yml`. Un écart ? [FEEDBACK.md](FEEDBACK.md).
- Contribuer : [CONTRIBUTING.md](CONTRIBUTING.md). CI : `python install.py --check` (Linux, Windows, macOS ; Python 3.10 et 3.13).
- Licence : [Apache 2.0](LICENSE) — utilisable librement, y compris commercialement, en citant la source ([NOTICE](NOTICE)).
- Versions : un tag `vX.Y` publie une release avec le skill prêt à installer.

## Contact

**Marouane Bicher** — ingénieur solutions, expert Nomadia · marouane.bicher@nomadia.com · +33 7 80 90 16 25
