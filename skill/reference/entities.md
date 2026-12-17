# Schéma du Scheduler API — référence des champs (API v1, relevé du 03/12/2026)

**Source de vérité de ce skill pour tout nom de champ, type ou valeur par défaut.** Transcrit
des pages publiques https://scheduler-json-api.readme.io (quick-start, api-keys,
post_schedule, post_geocode — spec OpenAPI 3.0.4 incorporée), mises à jour le 03/12/2026.
Ne jamais écrire un champ de mémoire : ouvrir ce fichier.

> ⚠️ **Rupture avec l'ancien schéma (skill ≤ 1.37, relevé le 27/10/2026).** Tout a changé :
> `sla` → `time_window`, `requirements` → `required_skills`/`skills`, `custom_duration` →
> `duration` (obligatoire), `start_date_time` → `start`, etc. Table de correspondance en bas
> de ce fichier ; `scripts/migrate_payload.py` convertit automatiquement un ancien payload.
> L'ancien schéma est archivé hors du skill : `vendor-docs/legacy-2026-10-27/entities-skill-1.37.md`.

> ⚠️ **L'API rejette désormais les champs inconnus** (HTTP 400 `invalid_request`, détail dans
> `details`). Avant, un champ inconnu était silencieusement ignoré (HTTP 200). Un payload
> issu de l'ancien schéma échoue donc au lieu de « passer » — `scripts/validate_payload.py`
> le détecte avant tout appel.

## Sommaire

- [Serveur et endpoints](#serveur-et-endpoints)
- [Requête : InputDataset](#requête--inputdataset)
- [Réponse : OutputDataset](#réponse--outputdataset)
- [Erreurs (ErrorResponse : code, error, addresses, details)](#erreurs-errorresponse--code-error-addresses-details)
- [Crédits](#crédits)
- [Géocodage](#géocodage)
- [Correspondance ancien schéma (≤ 1.37) → API v1](#correspondance-ancien-schéma--137--api-v1)

## Serveur et endpoints


- Serveur à utiliser : **environnement de TEST** `https://scheduler-api-test.nomadia-app.com/api`. La doc publique ne cite que
  `https://scheduler-api.nomadia-app.com/api` (production), qui n'existait pas dans le DNS au 04/12/2026.
- `POST /v1/schedule` (quick-start : « Base URL `https://scheduler-api.nomadia-app.com/api/v1/` »).
- `POST /geocode` : la page geocode écrit `https://scheduler-api.nomadia-app.com/api/geocode`
  (sans `/v1`) alors que le quick-start parle de `/api/v1/` pour les deux endpoints.
  **Résolu le 04/12** : l'OpenAPI officiel publié dans la doc donne `POST /api/v1/geocode` (les clients gardent `/api/geocode` en repli).
- Auth : header `x-api-key`. Portail de test (clés) : https://scheduler-api-test.nomadia-app.com/dashboard/cles-api.
- Dates `date-time` ISO 8601 ; durées ISO 8601 (`PT30M`).
- Limites : 2 000 jobs et 50 ressources par requête ; corps max 1 Mo (rejeté avant l'API,
  sans corps JSON d'erreur) ; géocodage 100 adresses/appel ; réponse « quelques secondes,
  jusqu'à ~45 s » pour les plus gros. Limites de débit : non indiquées.
- Clés : 5 par compte (une clé bloquée compte), affichée une seule fois à la création.

## Requête : `InputDataset`

Champs inconnus **rejetés** (« Unknown fields are rejected » — HTTP 400 `invalid_request`).
Requis : `jobs`, `locations`, `resources`.

| Champ | Type |
|---|---|
| `jobs` | `Job[]` (max 2 000) |
| `resources` | `Resource[]` (max 50) |
| `locations` | `Location[]` |
| `resource_types` | `ResourceType[]`, optionnel |
| `job_types` | `JobType[]`, optionnel |
| `optimization_goal` | enum, défaut `minimize_travel` : `minimize_travel`, `minimize_resources`, `maximize_on_time_starts`, `balance_workload` |

### Job (`JSONJob`) — requis : `id`, `duration`, `location_id`, `time_window`
`id`, `location_id`, `duration` (durée) ; `time_window` (TimeWindow) ;
`priority` (string, défaut `normal`) : `low`, `normal`, `high`, `critical` ou l'id d'un
`job_types[]` custom ; `fixed_resource_id` ; `required_skills` (string[], sensible à la casse) ;
`split_allowed` (hérité du job type si absent) ; `fixed_start` (date-time).

### TimeWindow — requis : `earliest_start`, `latest_start`
`late_start` (défaut `forbidden`, ou `allowed`) ; `start_preference` (défaut `none`, ou `earliest`).

### JobType — requis : `id` (prédéfinis : `low`, `normal`, `high`, `critical`)
`required_skills`, `value_per_hour` (number), `split_allowed`. Un `job_types[]` de même id
qu'un prédéfini le surcharge champ par champ.

### Resource — requis : `id` (max 50)
`cost_level` (défaut `standard` : `low`, `standard`, `high` ou id d'un `resource_types[]`
custom ; « cheaper resources are used first ») ; `max_overtime` (durée ; `PT0S` pour les
prédéfinis) ; `shifts` ; `unavailabilities` ; `skills` (string[], sensible à la casse) ;
`start_location_id` / `end_location_id` (hérités du resource type si absents).

### ResourceType — requis : `id` (prédéfinis : `low`, `standard`, `high`)
`start_location_id`, `end_location_id`, `skills`, `cost_per_kilometre`, `cost_per_hour`,
`max_travel_time_from_start_location`, `max_individual_travel_time`,
`max_travel_time_per_shift`, `travel_time_multiplier` (défaut 1), `work_time_multiplier`
(défaut 1), `min_jobs_per_shift`, `max_jobs_per_shift`, `pre_shift_travel_period` (PT0S),
`post_shift_travel_period` (PT0S), `overtime_period` (PT0S), `overtime_cost_multiplier`
(défaut **1.5**), `shift_penalty` (défaut 0).

### Location — requis : `id`, `latitude`, `longitude`
`additional_travel_time` (durée). (Plus de `locality`.)

### Shift — requis : `start`, `end`
`breaks`, `start_location_id`, `end_location_id`.

### Break — aucun champ requis
`earliest_start`, `latest_start`, `duration`, `fixed_start`.

### ResourceUnavailability — requis : `start`, `end`
`location_id` (doit figurer dans `locations`). (Plus d'`id`.)

Règle de compétences : un job ne va qu'à une ressource possédant **toutes** les
`required_skills` du job et du job type ; les compétences d'une ressource = les siennes +
celles de son resource type ; casse sensible (`Electrical` ≠ `electrical`) ; un job dont une
compétence n'existe chez aucune ressource n'est pas planifié.

## Réponse : `OutputDataset`

- `summary` : `jobs_submitted`, `jobs_allocated`, `jobs_unallocated`, `resources_used`,
  `work_time`, `travel_time`, `distance_in_metres`, `on_time_starts`, `late_starts`.
- `routes[]` (une par ressource de la requête, même ordre) : `resource_id`, `summary`
  (`jobs`, `start`, `end`, `work_time`, `travel_time`, `break_time`, `distance_in_metres`,
  `late_starts`), `steps[]` (`type` = `travel` | `visit` | `break`, `start`, `end` ; visit :
  `job_id`, `visit_id`, `location_id` ; travel : `start_location_id`, `end_location_id`,
  `distance_in_metres`).
- `unallocated_job_reasons[]` : `job_id`, `unallocated_reason`.
- `usage` : `credits_consumed`, `credits_out_of_plan`, `credit_balance`, `plan`,
  `credits_expire_on`.

Codes `unallocated_reason` (liste ouverte — « New codes may be added ») : `NotCalculated`,
`Unknown`, `ZeroValue`, `NoValidTimeWithinSchedulingWindow`, `NoPossibleResources`,
`AllPossibleResourcesFull`, `NoAvailableResourcesMaxTravel`,
`NoAvailableResourcesMaxTravelInShift`, `AvailableResourcesLittleTime`,
`PossibleResourcesDistant`, `PossibleResourcesHaveMaxJobs`, `PossibleResourcesNoShiftAtTime`,
`LowValue`, `CostsOutweighJobValue`, `JobInvalid`, `InvalidFixedJobsInPossibleRoute`,
`ResourceNotPermitted`.

## Erreurs (`ErrorResponse` : `code`, `error`, `addresses`, `details`)

Aucun crédit débité sur erreur. Ne pas parser `error` (texte humain) : se fier à `code`.

| HTTP | `code` |
|---|---|
| 400 | `invalid_request`, `too_many_jobs`, `too_many_resources` |
| 401 | `invalid_api_key` |
| 402 | `trial_no_credits`, `no_credits` |
| 403 | `account_blocked`, `trial_expired` |
| 422 | `result_too_large` |
| 502 | `engine_error` ; `geocoding_unavailable` (endpoint geocode) |
| 504 | `engine_timeout` |

## Crédits

- Schedule : 5 + (ressources × jobs planifiés) ; un appel qui ne planifie rien coûte 5.
- Geocode : 1 crédit par lot de 10 adresses envoyées (1–10 = 1, 100 = 10).
- Comptes Pro : `credits_out_of_plan` facturé en dépassement, `credit_balance` peut devenir
  négatif. Comptes Partner : crédits renouvelables mensuellement. Essai : `plan` = `trial`,
  `credits_expire_on` = dernier jour d'essai.

## Géocodage

Requête `{ "addresses": [ ... ] }` (1 à 100). Chaque adresse (tous champs optionnels, au moins
un parmi `address_line`, `city`, `post_code`) : `id`, `address_line`, `address_line_ext`,
`city`, `district`, `post_code`, `region`, `country_code` (ISO 3166-1, 2 ou 3 lettres).
Réponse `{ "results": [ ... ] }` dans le même ordre : `id`, `found`, `latitude`, `longitude`
(WGS84), `score` (0-100), `quality` (ex. `ADDRESS_POINT`, `STREET NUMBER INTERPOLATION`,
`STREET`, `CITY+POSTCODE`, `CITY`), `address_line`, `post_code`, `city`, `region`,
`country_code` (3 lettres). Si `found` = false, le reste est vide.

## Correspondance ancien schéma (≤ 1.37) → API v1

| Ancien | Nouveau | Remarque |
|---|---|---|
| `sla.earliest_start_date_time` / `latest_start_date_time` | `time_window.earliest_start` / `latest_start` | `time_window` est **obligatoire** |
| `sla.penalty_per_hour` | `time_window.start_preference: "earliest"` | plus de pénalités chiffrées |
| `sla.base_jeopardy_penalty`, `penalty_per_hour_jeopardy` | `time_window.late_start` (`forbidden`/`allowed`) + `priority` | plus de pénalité de « jeopardy » |
| `appointment_sla` | supprimé | modéliser par un `time_window` serré (+ `priority: "high"`/`"critical"`) |
| `custom_duration` / `duration_in_half_days` | `duration` | obligatoire sur chaque job (plus d'héritage du job type) |
| `job_type_id` | `priority` | `priority` = id d'un job type (prédéfinis `low`/`normal`/`high`/`critical` ou custom) |
| `resource_type_id` | `cost_level` | `cost_level` = id d'un resource type (prédéfinis `low`/`standard`/`high` ou custom) |
| `requirements` (job, job type) | `required_skills` | sensible à la casse |
| `requirements` (resource, resource type) | `skills` | sensible à la casse |
| `fixed_date_time` | `fixed_start` | |
| `shifts[].start_date_time` / `end_date_time` | `shifts[].start` / `end` | |
| `breaks[].earliest_start_date_time` / `latest_start_date_time` / `fixed_date_time` | `earliest_start` / `latest_start` / `fixed_start` | |
| `unavailabilities[].start_date_time` / `end_date_time` / `id` | `start` / `end` (plus d'`id`) | |
| `maximum_jobs_per_shift` / `minimum_jobs_per_shift` | `max_jobs_per_shift` / `min_jobs_per_shift` | |
| `maximum_travel_time_from_start_location`, `maximum_individual_travel_time`, `maximum_travel_time_per_shift` | `max_travel_time_from_start_location`, `max_individual_travel_time`, `max_travel_time_per_shift` | |
| `overtime_cost_multiplier` (défaut 5) | idem, **défaut 1.5** | |
| `locality` (Location) | supprimé | |
| `job.availabilities` / `job.unavailabilities` | supprimé | |
| `value_per_hour` sur le job | uniquement sur `job_types[]` | |
| réponse `allocations`, `travels`, `break_allocations` | `routes[].steps[]` (`travel`/`visit`/`break`) + `summary` + `usage` | |
| `POST scheduler-api-test.../api/schedule` | `POST scheduler-api-test.nomadia-app.com/api/v1/schedule` | même hôte de test ; chemin `/v1/` |
