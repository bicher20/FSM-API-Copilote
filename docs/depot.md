# Le dépôt : contenu, statut, contributions

[← Retour au README](../README.md) · 🇬🇧 [English](en/depot.md)

## Contenu du repo

```
install.py                 installateur multi-plateforme (+ --check)
skill/                     ← le skill : tout ce qui est installé chez le client
  SKILL.md                 procédure du copilote + faits clés de l'API v1
  ONBOARDING.md            premier contact : installation → clé → premier appel → dépannage réseau
  llms.txt                 index pour un agent IA qui découvre le skill
  troubleshooting.md       diagnostic par symptôme (erreurs HTTP, job non planifié, plan étrange)
  reference/               schéma des champs, KPIs, offre complète, découverte du besoin, entretien
  scripts/                 nomadia (point d'entrée) · doctor · run · scan_codebase · generate_adapter · sandbox_server ·
                           csv_to_payload · migrate_payload · validate · recommend · compare_scenarios ·
                           generate_load_test · match_data_model · interview_state · mcp_server … + tests
  viewer/                  visualiseur de plan (carte, planning, analyse) et page d'accueil de la démo, en français et en anglais
  snippets/                clients prêts dans 10 langages (Python, JavaScript, TypeScript, Java, C#, PHP, Go, Ruby…)
  templates/               modèles de l'adaptateur d'intégration (Python, Node)
  assets/                  schémas SVG (banner, parcours en 5 étapes, modèle de données)
  examples/                payloads valides (+ offre-complete/ : formes hors API, jamais à envoyer)
app/index.html             copilote de découverte commerciale en chat (une page, aucune dépendance)
docs/                      pages détaillées liées depuis le README (docs/en/ : en anglais)
pilote/                    kit du pilote avec des prospects (invitation, grille de suivi, bilan)
vendor-docs/               relevé daté de la doc publique (schema-2026-12-03.md) + archive de l'ancien schéma
internal/                  (non versionné, voir .gitignore) matériel commercial réservé à Nomadia : garder dans un dépôt privé
scripts/package_for_client.py   package versionné pour un client (zip)
```

Le guide de chaque fichier du skill (« quand ouvrir quoi ») : [skill/SKILL.md](../skill/SKILL.md), section 5.

## Statut

- Le schéma du skill est **identique à l'OpenAPI officiel** publié dans la doc readme.io (vérifié le 04/12/2026 ;
  la GitHub Action `doc-watch.yml` le revérifie chaque lundi et ouvre une issue en cas d'écart).
- **Vérifié aussi par de vrais appels** sur l'environnement de test (04/12/2026 : planification, rejet des champs
  inconnus, géocodage, crédits), revérifiés chaque lundi par `live-check.yml`.
- Un écart ? [FEEDBACK.md](../FEEDBACK.md).
- Versions : un tag `vX.Y` publie une release avec le skill prêt à installer. Historique : [CHANGELOG](../skill/CHANGELOG.md).

## Contribuer

[CONTRIBUTING.md](../CONTRIBUTING.md). CI : `python install.py --check` (Linux, Windows, macOS ; Python 3.10 et 3.13).

Licence : [Apache 2.0](../LICENSE) — utilisable librement, y compris commercialement, en citant la source ([NOTICE](../NOTICE)).
