# FSM-API-Copilote — le Scheduler API de Nomadia, prêt à l'emploi

[![Tests](https://github.com/bicher20/FSM-API-Copilote/actions/workflows/tests.yml/badge.svg)](https://github.com/bicher20/FSM-API-Copilote/actions/workflows/tests.yml)
[![Test réel](https://github.com/bicher20/FSM-API-Copilote/actions/workflows/live-check.yml/badge.svg)](https://github.com/bicher20/FSM-API-Copilote/actions/workflows/live-check.yml)
[![Veille doc](https://github.com/bicher20/FSM-API-Copilote/actions/workflows/doc-watch.yml/badge.svg)](https://github.com/bicher20/FSM-API-Copilote/actions/workflows/doc-watch.yml)
[![Licence Apache 2.0](https://img.shields.io/badge/licence-Apache%202.0-blue.svg)](LICENSE)
[![Ouvrir dans Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/bicher20/FSM-API-Copilote)

<p align="center"><img src="skill/assets/banner.svg" alt="FSM-API-Copilote" width="100%"></p>

**Donne tes interventions et tes techniciens, obtiens des tournées optimisées.** Ce dépôt est le copilote
d'intégration du **Scheduler API de Nomadia** (tournées, field service, livraison), pour les développeurs et les
équipes qui veulent passer d'un export Excel à un plan : des commandes `nomadia` et un skill pour agent IA.

> 🇬🇧 English: [README.en.md](README.en.md)

🗺️ **Démo en ligne, sans compte** : [23 plans réels dans une vingtaine de métiers, à rejouer heure par heure](https://bicher20.github.io/FSM-API-Copilote/) ([in English](https://bicher20.github.io/FSM-API-Copilote/en/)).

[![Plan réel calculé par l'API : maintenance chauffage et clim à Lyon](skill/assets/demo-plan-lyon.jpg)](https://bicher20.github.io/FSM-API-Copilote/maintenance_cvc_lyon.html)
<sub>Plan réel renvoyé par l'API (environnement de test) pour 6 techniciens et 25 interventions à Lyon — cliquer pour la carte interactive.</sub>

## Ton plan en 15 minutes

Il te faut Python 3.10+ et un fichier de clients avec des **adresses postales** (pas besoin de GPS).

```bash
pip install "git+https://github.com/bicher20/FSM-API-Copilote"   # aucune dépendance
nomadia essai mon-essai          # crée mon-essai/jobs.csv et resources.csv : colle tes clients et tes techniciens
nomadia essai mon-essai --demo   # tout le parcours en local, sans clé (positions et plan simulés)
export NOMADIA_TEST_API_KEY="…"  # ta clé de test, voir plus bas
nomadia essai mon-essai --yes    # adresses géocodées, vrai plan calculé par Nomadia
```

Tu obtiens `mon-essai/plan.html` : une carte avec une tournée par technicien, les interventions non planifiées et
leur cause probable, les retards. Le coût s'affiche avant chaque appel, les adresses introuvables sont listées
ligne par ligne, une adresse déjà géocodée n'est jamais repayée.

Pas à pas chronométré, et que faire si ça bloque : [ESSAI-PILOTE.md](ESSAI-PILOTE.md). Rien à installer :
bouton Codespaces ci-dessus. Toutes les commandes, l'installation dans ton agent IA : [docs/commandes.md](docs/commandes.md).

## Clé API : laquelle, où, et quand il en faut une

**Une seule clé sert : la clé de l'environnement de TEST de Nomadia**, rangée dans la variable
`NOMADIA_TEST_API_KEY`. Pas de clé de production pour l'instant ; aucune autre clé (carte, Google…) n'est demandée.

| Ce que tu fais | Clé ? |
|---|---|
| Regarder la [démo en ligne](https://bicher20.github.io/FSM-API-Copilote/) | **aucune**, ni compte |
| `nomadia demo`, `nomadia map … --demo`, la sandbox locale | **aucune** (simulateur local, rien ne sort de ta machine) |
| Vérifier une requête (`doctor`), estimer le coût (`run` sans `--yes`), convertir un CSV, générer un client | **aucune** (gratuit, local) |
| Calculer un vrai plan (`run --yes`), géocoder, comparer deux scénarios réels, outils payants du serveur MCP | **la clé de test** |

- **Où la créer** : https://scheduler-api-test.nomadia-app.com/dashboard/cles-api (crée ton compte si besoin, puis
  une clé). Elle n'est **affichée qu'une fois** : copie-la tout de suite. 5 clés au plus par compte.
- **Où la mettre** : dans une variable d'environnement, jamais dans un fichier commité ni dans un message.
  `export NOMADIA_TEST_API_KEY="…"` (macOS, Linux) ou `$env:NOMADIA_TEST_API_KEY="…"` (Windows PowerShell).
- **Elle a circulé en clair** (mail, chat, capture) : supprime-la sur le portail et crées-en une autre.
- **Messages fréquents** : `401 invalid_api_key` = clé absente, mal copiée ou créée sur un autre portail ;
  `402 trial_no_credits` = plus de crédits d'essai. « API KEY REQUIRED » écrit sur une carte = ancienne version
  de la page gardée par le navigateur (fond de carte, pas Nomadia) : recharger avec Ctrl + Maj + R.

## Selon ton profil

- **Éditeur de logiciel** (FSM, ERP, CRM, GMAO…) qui veut proposer l'optimisation à ses clients : architecture
  recommandée (file de travail, 45 s de calcul, clés par client, cache du géocodage) → [docs/editeurs.md](docs/editeurs.md)
- **Développeur, dans ton langage** (Java, C#, PHP, Go, Ruby, TypeScript… 10 langages) : `nomadia snippet --detect .`
  te donne un client prêt, testé en CI. OpenAPI et Postman aussi → [docs/langages.md](docs/langages.md)
- **Ton agent IA fait le travail** (Claude, Cursor, VS Code) : le serveur MCP lui donne 8 outils `nomadia_*`, avec
  essai à blanc tant que tu n'as pas confirmé → [docs/mcp.md](docs/mcp.md)
- **Avant-vente, décideur, DPO** : démo, kit pilote, dossier décideur, sécurité et RGPD → [docs/avant-vente.md](docs/avant-vente.md)
- **ESN, intégrateur** : chiffrer (`fit`, `estimate`), brancher sans rien casser (mode intégration, shadow, repli),
  livrer au client → [docs/esn.md](docs/esn.md)
- **Le reste** : ce que fait chaque outil, ce que l'API sait faire, exemples par secteur →
  [docs/fonctionnalites.md](docs/fonctionnalites.md) ; contenu du dépôt, statut, contributions → [docs/depot.md](docs/depot.md)

## Limites de l'offre self-service

- **Environnement de test seulement** pour l'instant : pas de clé de production. Le copilote ne lit jamais une clé
  de prod sans ta confirmation explicite.
- **2 000 jobs et 50 ressources par appel.** Au-delà, `nomadia split` découpe en lots, mais l'optimisation ne
  traverse pas les lots.
- **Hors API v1** : binôme, stock de pièces, ordre entre jobs, horizon borné, disponibilité récurrente. C'est
  l'[offre complète Nomadia](skill/reference/offre-complete-nomadia.md) ; `nomadia fit` te le dit en 2 minutes.
- **Le mode `--demo` et la sandbox sont des simulateurs** : ils vérifient tes données, pas la qualité du plan.
  Aucun gain n'est chiffré avant un vrai calcul.

## Licence

[Apache 2.0](LICENSE) — utilisable librement, y compris commercialement, en citant la source ([NOTICE](NOTICE)).

## Contact

**Marouane Bicher** — ingénieur solutions, expert Nomadia · +33 7 80 90 16 25 · contact aussi sur la
[démo en ligne](https://bicher20.github.io/FSM-API-Copilote/) · ou décris ton besoin dans le
[formulaire GitHub](https://github.com/bicher20/FSM-API-Copilote/issues/new?template=besoin.yml).
