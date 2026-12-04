# Exemples (API v1)

Tous les fichiers `*.json` de ce dossier sont des payloads **valides pour l'API v1** : ils passent
`python3 scripts/doctor.py <fichier>` sans erreur. Partir de l'un d'eux plutôt que d'une page blanche.
Ils ne contiennent pas de `_comment` (l'API rejette les champs inconnus) : l'explication est ici.

| Fichier | Démontre |
|---|---|
| `01_minimal.json` | le strict nécessaire (2 jobs, 1 ressource) — base de tout payload |
| `02_competence_requise.json` | `required_skills` (job) + `skills` (ressource) : un job qui exige une habilitation |
| `05_priorite_et_retard.json` | `priority` (`critical`/`low`), `late_start` (`forbidden`/`allowed`), `start_preference: earliest`, surcharge d'un job type prédéfini |
| `06_ressource_engagee.json` | `fixed_resource_id` : technicien déjà engagé/en route (voir `reference/replanification-temps-reel.md`) |
| `07_pause_obligatoire.json` | `shifts[].breaks[]` : pause déjeuner obligatoire |
| `08_indisponibilite_ressource.json` | `resources[].unavailabilities[]` : ressource absente en milieu de shift |
| `09_rendez_vous_client.json` | rendez-vous à créneau serré : `time_window` étroite + `priority` |
| `11_scenario_complexe.json` | scénario combiné (8 jobs, 3 ressources) : compétence, priorité, rendez-vous, ressource engagée, indisponibilité, pauses, job découpable |
| `12_objectif_optimisation.json` | `optimization_goal: maximize_on_time_starts` + `shift_penalty` sur un resource type |
| `13_charge_100_jobs.json` | charge (100 jobs, 10 ressources) générée par `scripts/generate_load_test.py`. **Coût max ≈ 1005 crédits** — ne jamais appeler sans l'avoir accepté |

Numéros 03, 04 et 10 : volontairement absents. Ces trois exemples (stock de pièces, ordre entre jobs, job
multi-ressources) n'ont **pas d'équivalent dans l'API v1**; leur forme « offre complète » est conservée dans
`offre-complete/` à titre de démonstration commerciale — l'API les **rejette** (400, champ inconnu), ne jamais
les envoyer. Voir `reference/offre-complete-nomadia.md`.

Dates : `+01:00` (Paris, hiver) ; l'API attend ISO 8601 avec offset. Adapter le décalage à ton fuseau.

## Partir de tes propres données

```bash
python3 scripts/csv_to_payload.py --template ./projet          # deux CSV modèles
python3 scripts/csv_to_payload.py projet/jobs.csv projet/resources.csv -o payload.json
python3 scripts/doctor.py payload.json
```

## Historique

Jusqu'au skill 1.37, les exemples utilisaient l'ancien schéma (`sla`, `requirements`, `custom_duration`,
`start_date_time`…), remplacé par l'API v1 (doc publique du 03/12/2026). L'ancien exemple 05
(`job.availabilities`) et le test contrôlé 12 (`value_per_hour`, pénalités SLA) n'ont plus d'objet : le
mécanisme n'existe plus. Pour convertir un ancien payload : `scripts/migrate_payload.py`.
