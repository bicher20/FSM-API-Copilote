# Dépannage — Scheduler API Nomadia (API v1)

Playbook à suivre quand quelque chose ne marche pas. Diagnostique par symptôme, pas par
intuition : confirme la cause avant de changer du code. Premier réflexe, toujours :
`python3 scripts/doctor.py payload.json` (gratuit).

## Sommaire

- [1. Erreurs HTTP](#1-erreurs-http)
- [2. Un job précis n'est pas planifié](#2-un-job-précis-nest-pas-planifié)
- [3. Rien n'est planifié du tout](#3-rien-nest-planifié-du-tout)
- [4. Le plan n'a « pas de sens »](#4-le-plan-na--pas-de-sens-)
- [5. Un job est planifié hors de sa fenêtre](#5-un-job-est-planifié-hors-de-sa-fenêtre)
- [6. Mécanismes de l'offre complète](#6-mécanismes-de-loffre-complète)
- [7. Un résultat change entre deux appels identiques](#7-un-résultat-change-entre-deux-appels-identiques)
- [8. Réseau / DNS](#8-réseau--dns)
- [9. Checklist pré-vol (ce que doctor.py vérifie)](#9-checklist-pré-vol-ce-que-doctorpy-vérifie)
- [HTTP 403 sans code dans la réponse](#http-403-sans-code-dans-la-réponse)
- [Les durées de la réponse sont des chaînes, pas des nombres](#les-durées-de-la-réponse-sont-des-chaînes-pas-des-nombres)
- [Très gros volumes : 400 too_many_resources, 504 engine_timeout, beaucoup de jobs non planifiés](#très-gros-volumes--400-toomanyresources-504-enginetimeout-beaucoup-de-jobs-non-planifiés)
- [« API KEY REQUIRED » écrit sur la carte](#-api-key-required--écrit-sur-la-carte)
- [Adresse introuvable ou « position incertaine » (nomadia essai, nomadia convert)](#adresse-introuvable-ou--position-incertaine--nomadia-essai-nomadia-convert)
- [Une intervention fixée (fixed_resource_id, fixed_start) donne un planning intenable](#une-intervention-fixée-fixedresourceid-fixedstart-donne-un-planning-intenable)
- [Heures décalées d'une heure (fuseau, heure d'été)](#heures-décalées-dune-heure-fuseau-heure-dété)
- [Signaler un cas au support : l'identifiant de la requête](#signaler-un-cas-au-support--lidentifiant-de-la-requête)

## 1. Erreurs HTTP

Le corps d'erreur est `{code, error, details?, addresses?}`. **Se fier à `code`**, jamais au
texte de `error` (lisible par un humain, susceptible de changer). **Aucun crédit n'est débité
sur une erreur.**

| HTTP | `code` | Cause la plus fréquente | Action |
|---|---|---|---|
| 400 | `invalid_request` | **champ inconnu** (l'API v1 les rejette — y compris `_comment` et tout champ de l'ancien schéma : `sla`, `requirements`, `custom_duration`, `start_date_time`…), champ obligatoire manquant (`duration`, `time_window`…), `id` référencé inexistant, date/durée invalide | lire `details` (il nomme les champs fautifs) ; lancer `validate_payload.py` ; si l'ancien schéma est en cause : `migrate_payload.py` |
| 400 | `too_many_jobs` / `too_many_resources` | plus de 2 000 jobs / 50 ressources | découper par jour, secteur ou lot de ressources |
| 401 | `invalid_api_key` | header absent ou mal nommé (`x-api-key` exact, pas `Authorization`), clé inconnue ou révoquée, clé créée sur un autre portail | vérifier le header ; recréer une clé sur le portail actuel (Settings → API keys) |
| 402 | `trial_no_credits` / `no_credits` | plus de crédits | voir le portail ; comptes Pro : le dépassement est facturé, le solde peut devenir négatif |
| 403 | `trial_expired` | essai terminé | un abonnement est requis — ne pas tenter de contourner |
| 403 | `account_blocked` | compte bloqué | contacter Nomadia |
| 422 | `result_too_large` | plan trop volumineux pour être renvoyé | réduire jobs/ressources par appel |
| 502 | `engine_error` | le moteur n'a pas pu traiter la requête | réessayer une fois ; si persistant, isoler avec un payload minimal puis contacter Nomadia |
| 504 | `engine_timeout` | gros plan (jusqu'à ~45 s attendus) | réessayer une fois, sinon découper |
| — | (aucun corps JSON) | corps > 1 Mo : rejeté avant l'API | découper ; `validate_payload.py` le signale |

Les clients de `snippets/` ne réessaient que 502/504 et les erreurs réseau, jamais 4xx/422.

## 2. Un job précis n'est pas planifié

Regarder `unallocated_job_reasons` pour ce `job_id`. Les codes ci-dessous sont ceux de la doc du
03/12/2026 ; **la doc ne les détaille pas et prévient que de nouveaux codes peuvent s'ajouter** :
la lecture proposée est déduite du nom du code, à confirmer en isolant le cas.
`scripts/recommend_improvements.py --response` affiche cette lecture automatiquement.

| Code | Lecture probable | Piste |
|---|---|---|
| `NoPossibleResources` | aucune ressource n'a **toutes** les `required_skills` du job | comparer `required_skills` ↔ `skills` ; **la casse compte** (`Electrical` ≠ `electrical`) ; compétences du resource type incluses |
| `ResourceNotPermitted` | ressource exclue pour ce job | `fixed_resource_id` vers une autre ressource ? compétences ? |
| `AllPossibleResourcesFull` | ressources compatibles pleines | ajouter une ressource/un shift, allonger les shifts, `split_allowed` |
| `PossibleResourcesHaveMaxJobs` | `max_jobs_per_shift` atteint | relever la limite ou ajouter des ressources |
| `PossibleResourcesNoShiftAtTime` | aucun shift pendant la fenêtre | recouvrement `shifts` ↔ `time_window` ; fuseaux/offsets des dates |
| `NoValidTimeWithinSchedulingWindow` | aucun créneau dans la `time_window` | fenêtre trop étroite vs durée, indisponibilités, pauses ; `late_start: allowed` ? |
| `NoAvailableResourcesMaxTravel` / `…InShift` | limites de trajet dépassées | `max_travel_time_from_start_location`, `max_individual_travel_time`, `max_travel_time_per_shift` ; **coordonnées lat/lng inversées** (erreur classique) |
| `AvailableResourcesLittleTime` | temps libre insuffisant | durée du job vs créneaux restants |
| `PossibleResourcesDistant` | ressources trop éloignées | point de départ des ressources, répartition géographique |
| `LowValue` / `CostsOutweighJobValue` / `ZeroValue` | valeur du job trop faible face au coût | `value_per_hour` du **job type** (plus sur le job) ; coûts `cost_per_hour`/`cost_per_kilometre` ; `priority` plus haute |
| `InvalidFixedJobsInPossibleRoute` | `fixed_start`/`fixed_resource_id` incompatibles | cohérence avec shifts, indisponibilités, `time_window` |
| `JobInvalid` | job invalide | `doctor.py` sur le payload |
| `NotCalculated` / `Unknown` | non évalué / indéterminé | réessayer, isoler avec un payload minimal |

Isoler : reproduire avec `examples/01_minimal.json` en n'ajoutant que les contraintes suspectées.

## 3. Rien n'est planifié du tout

Dans l'ordre :
1. `doctor.py` : `id` croisés, champs inconnus, durées/dates — cause n°1.
2. Les shifts recouvrent les `time_window` des jobs ; offsets horaires cohérents (un shift en
   `+01:00` et une fenêtre en `Z` se décalent d'une heure).
3. Les compétences : `required_skills` possédées par au moins une ressource (casse !).
4. `value_per_hour` d'un job type à 0 → `ZeroValue`.
5. Durée des jobs plus longue que tout shift sans `split_allowed`.
6. Charge totale > temps de shift (`doctor.py` le signale en HIGH).

## 4. Le plan n'a « pas de sens »

- Mauvais `optimization_goal` pour l'objectif métier (voir `SKILL.md` §2bis) : `minimize_travel`
  est le défaut ; pour respecter des rendez-vous, `maximize_on_time_starts` ; pour moins de
  techniciens, `minimize_resources`.
- Points de départ/arrivée des ressources (`start/end_location_id`, y compris hérités du resource type).
- `cost_per_kilometre`/`cost_per_hour` mal calibrés, `shift_penalty` trop haut (tout sur une ressource).
- `late_start: allowed` sur des jobs qui devraient être stricts ; sinon `start_preference: earliest`
  pour les placer tôt dans leur fenêtre.
- `travel_time_multiplier`/`work_time_multiplier` ≠ 1 oubliés sur un resource type.

## 5. Un job est planifié hors de sa fenêtre

Avec l'API v1, un job ne démarre après `latest_start` que si `time_window.late_start` vaut `allowed`
(défaut : `forbidden`). Vérifier ce champ ; `summary.late_starts` compte les démarrages tardifs.

**Le retard autorisé n'a pas de plafond.** Avec `allowed`, un démarrage peut glisser de plusieurs heures, voire
d'un ou plusieurs jours : l'intervention est alors en pratique déplacée à un autre jour, sans alerte. Et le gain en
interventions planifiées est souvent faible. Règles d'intégration :
- garder `forbidden` sur tout rendez-vous promis au client ; n'utiliser `allowed` que pour des tâches réellement
  souples ;
- si `allowed` est utilisé, contrôler les retards dans la réponse et refuser ceux qui dépassent votre tolérance
  (par exemple 30 minutes) avant de publier le planning. `nomadia kpi payload.json reponse.json` liste le nombre de
  démarrages après le créneau, le retard maximal et ceux à plus de 24 h ; `nomadia essai` les affiche aussi.
(Les « pénalités de jeopardy » et le piège `value_per_hour` du skill ≤ 1.37 n'existent plus.)

## 6. Mécanismes de l'offre complète

Job multi-ressources/binôme, stock de pièces, ordre entre jobs, horizon borné, disponibilité
récurrente, priorité de rendez-vous dédiée n'ont **aucun équivalent self-service** — l'API v1
rejette les champs correspondants (400) au lieu de les ignorer. Ne jamais les simuler : montrer
l'exemple de `reference/offre-complete-nomadia.md` et orienter vers Marouane Bicher
(marouane.bicher@nomadia.com, +33 7 80 90 16 25).

## 7. Un résultat change entre deux appels identiques

Normal dans une certaine mesure (solveur heuristique). Si l'écart est important, vérifier qu'aucun
champ n'a changé (y compris un `id` généré différemment à chaque appel côté code appelant).

## 8. Réseau / DNS

- Sandbox cloud avec liste blanche de domaines : l'appel échoue avec une erreur réseau même avec une
  clé valide — faire l'appel depuis un poste ayant un accès normal.
- `Name or service not known` : vérifier avec un résolveur public
  (`nslookup scheduler-api-test.nomadia-app.com 1.1.1.1`). **Le bon hôte est l'environnement de test
  `scheduler-api-test.nomadia-app.com`.** L'adresse de production de la doc publique (`scheduler-api.nomadia-app.com`)
  n'existait pas au 04/12/2026 : un `NOMADIA_BASE_URL` qui la vise donne exactement cette erreur.
- Problème local (VPN, proxy d'entreprise, `/etc/hosts`) : tester depuis un autre réseau.

## 9. Checklist pré-vol (ce que `doctor.py` vérifie)

- [ ] Aucun champ inconnu ni de l'ancien schéma (l'API les rejette) — pas de `_comment`
- [ ] `duration` et `time_window` sur chaque job ; `jobs`, `locations`, `resources` présents
- [ ] Tous les `*_id`, `priority` et `cost_level` référencés existent (ou sont prédéfinis)
- [ ] Dates ISO 8601 **avec offset**, `earliest_start ≤ latest_start`, `start < end`
- [ ] Durées ISO 8601 (`PT30M`, `PT1H30M`)
- [ ] `latitude`, `longitude` dans cet ordre
- [ ] `required_skills` ⊂ compétences des ressources, **même casse**
- [ ] ≤ 2 000 jobs, ≤ 50 ressources, corps ≤ 1 Mo
- [ ] Budget crédits : `5 + ressources × jobs planifiés`

## HTTP 403 sans `code` dans la réponse

Constaté le 07/12/2026 sur l'environnement de test : **une requête sans en-tête `User-Agent` est refusée (403)**,
avant même d'atteindre l'API (le corps ne contient pas de `code`). PHP (`file_get_contents`) et .NET (`HttpClient`)
n'en envoient pas par défaut. Ajouter par exemple `User-Agent: mon-application/1.0` — les clients de
`snippets/` le font déjà. Une clé invalide, elle, donne 401 avec `code=invalid_api_key`.

## Les durées de la réponse sont des chaînes, pas des nombres

`summary.work_time`, `summary.travel_time`, `routes[].summary.break_time`… sont au format ISO 8601 (`"PT1H30M"`),
comme les durées du payload. `distance_in_metres` et les crédits (`usage.*`) sont des nombres décimaux, `visit_id`
un entier. Un client typé (Go, C#, Java, TypeScript) doit les déclarer ainsi.


## Très gros volumes : 400 `too_many_resources`, 504 `engine_timeout`, beaucoup de jobs non planifiés
Constaté sur l'environnement de test (décembre 2026) :
- **50 ressources au plus par requête** : au-delà, 400 `too_many_resources` (`validate_payload.py` le signale avant l'envoi).
- **Temps de calcul : 45 secondes au plus.** L'API répond en synchrone (pas de mode asynchrone pour l'instant) et
  coupe le calcul à 45 s. 40 ressources × 1 200 jobs passe, 50 × 1 000 a dépassé cette limite (504
  `engine_timeout`). Côté intégration, prévoir un délai d'attente client d'au moins 60 s, et ne pas bloquer une
  interface utilisateur pendant l'appel (file de travail, puis notification). Pour aller au-delà, **découper par dépôt ou par zone** (une requête par agence) : chaque plan
  reste cohérent et les appels peuvent partir en parallèle.
- **Capacité réelle** : en ville dense, compter ~15 min entre deux adresses voisines et ~1 h pour sortir d'un hub de
  périphérie. Une camionnette fait alors ~22 arrêts par jour ; 40 camionnettes pour 1 200 colis en laissent ~450 de
  côté (`AvailableResourcesLittleTime`, `AllPossibleResourcesFull`). Ce n'est pas une erreur : c'est le
  dimensionnement de la flotte qui est en cause. `estimate_cost.py` et `explain_plan.py` aident à le montrer.

## « API KEY REQUIRED » écrit sur la carte
Ce n'est pas l'API Nomadia : c'est le fond de carte d'une ancienne version du visualiseur (CARTO, qui exige
désormais une clé). Le visualiseur actuel utilise OpenStreetMap, sans clé. Recharger la page sans le cache
(Ctrl + Maj + R, Cmd + Maj + R sur Mac) ; pour une carte HTML générée avant la 2.8, la régénérer avec `nomadia map`.

## Adresse introuvable ou « position incertaine » (`nomadia essai`, `nomadia convert`)

Le géocodage (`POST /v1/geocode`, environnement de test) liste chaque adresse refusée avec son fichier, sa
ligne et son id, et **n'écrit aucun payload** (il placerait des clients au mauvais endroit).
- **introuvable** : vérifier numéro, rue, code postal (5 chiffres), ville ; format conseillé
  « 26 avenue André Morizet, 92100 Boulogne-Billancourt ». Hors de France : `--pays BE` (code ISO).
- **position incertaine (score < 70)** : l'API n'a trouvé qu'une approximation ; corriger l'adresse, ou remplir
  latitude/longitude de la ligne (prioritaires sur l'adresse), ou, en connaissance de cause, `--score-min 50`.
- « localisée seulement au niveau CITY » : non bloquant, mais la visite est placée au centre de la ville.
- **Compléments d'adresse** (bâtiment, appartement, étage, résidence, boîte postale, CEDEX) : ils peuvent faire
  ramener l'adresse au centre de la ville. `nomadia essai` et `nomadia convert` les retirent avant le géocodage
  (« Bât. B, Appt 12, 14 rue de la Paix » → « 14 rue de la Paix ») ; le CSV n'est pas modifié. Dans votre propre
  intégration, envoyez au géocodage la ligne de voie seule et gardez le complément pour le technicien.
- Relancer ne repaie rien : les adresses trouvées sont dans `.geocache.json` (à côté de jobs.csv ; à ne pas
  versionner : il contient des adresses de clients). Supprimer ce fichier force un nouveau géocodage.
- Pas de clé : `--demo` montre le parcours avec des positions **fictives** (simulateur local, lieux `FICTIF-n`).
- **Hors de France, le géocodage est moins précis** (scores nettement plus bas constatés en Europe de l'Est) : pour
  ces pays, fournir latitude/longitude quand on les a, et vérifier la carte avant d'envoyer le plan.

## Une intervention fixée (`fixed_resource_id`, `fixed_start`) donne un planning intenable
Les fixations manuelles passent **avant toutes les règles** : l'API les applique telles quelles, **sans alerte**,
même si deux interventions fixées se chevauchent sur la même ressource, si la ressource n'a pas la compétence
demandée, ou si l'heure fixée tombe hors de ses horaires. `nomadia doctor` (et `validate_payload.py`) signale
désormais ces trois cas avant l'appel. Règle d'intégration : ne fixer que ce qui est vraiment imposé (rendez-vous
pris, intervention commencée), et laisser l'optimiseur décider du reste.

## Heures décalées d'une heure (fuseau, heure d'été)
Chaque date envoyée porte son décalage (`2026-12-14T08:00:00+01:00`) et c'est lui qui compte. **Les dates de la
réponse sont toutes en UTC** (`2026-12-14T07:00:00Z` pour 8 h à Paris en hiver) : les convertir en heure locale avant
de les afficher, sinon tout paraît décalé d'une ou deux heures. Pièges fréquents : des heures locales envoyées en `Z` (UTC), ou `+01:00` gardé en été (en France, c'est
`+02:00` de fin mars à fin octobre). Calculer le décalage **pour chaque date** avec une bibliothèque de fuseaux
(`zoneinfo` en Python, `Intl`/`Temporal` en JavaScript, `java.time` en Java, `TimeZoneInfo` en C#). `nomadia doctor`
avertit quand un même payload mélange plusieurs décalages.

## Signaler un cas au support : l'identifiant de la requête
Quand l'API renvoie un identifiant de requête (en-tête `x-request-id` ou équivalent), `nomadia run` et les
contrôles l'affichent. Le joindre au signalement permet à Nomadia de rejouer exactement ce calcul. Ne jamais joindre
la clé API.
