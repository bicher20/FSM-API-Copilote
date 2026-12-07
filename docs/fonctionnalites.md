# Ce que tu obtiens, ce que l'API sait faire

[← Retour au README](../README.md) · 🇬🇧 [English](en/fonctionnalites.md)

## Engagements du copilote

Compte **test** par défaut (la clé de prod n'est jamais lue sans confirmation explicite) · rien d'existant modifié
chez le client sauf un point d'appel · aucun chiffre de gain inventé (la sandbox est un simulateur) · « ce n'est
pas pour vous » dit tôt quand le besoin sort de l'API v1.

## Ce que tu obtiens

| | |
|---|---|
| **Un copilote, pas un cours** | cadre le besoin, regarde ton code avant de te poser une question, écrit et vérifie le payload |
| **Zéro mauvaise surprise** | `doctor.py` attrape *avant* l'appel ce que l'API rejetterait (champs inconnus, ids orphelins, casse des compétences, charge > capacité…) — gratuit |
| **Un coût maîtrisé** | `run.py` montre le coût maximum et n'appelle qu'avec `--yes` ; les erreurs de l'API ne coûtent rien |
| **Du CSV au plan** | `csv_to_payload.py` convertit un export Excel (interventions + techniciens) en payload |
| **Une migration sans douleur** | `migrate_payload.py` convertit l'ancien schéma et liste honnêtement ce qui n'a pas d'équivalent |
| **Brancher l'appli du client sans risque** | mode intégration : scan du dépôt, adaptateur généré (off / shadow / on + repli), compte test par défaut, tests sur sandbox locale — [`integration-mode.md`](../skill/reference/integration-mode.md) |
| **Une sandbox locale** | `sandbox_server.py` simule l'API (sans clé ni crédit) pour tester les échanges ; simulateur, pas le moteur Nomadia |
| **SDK et Postman** | `openapi-v1.json` + collection Postman, identiques à l'OpenAPI officiel (veille hebdo) et au validateur (tests) |
| **Chiffrer et prouver (ESN)** | `estimate` (fourchette d'effort + signaux hors v1), `report` (rapport d'essai d'une page), `split` (lots ≤ 50 ressources / 2 000 jobs, perte d'optimisation annoncée) — voir [esn.md](esn.md) |
| **Jamais surpris par la doc** | GitHub Action hebdo `doc-watch.yml` : ouvre une issue si la doc publique s'écarte du schéma du skill |
| **Le plan sur une carte** | `nomadia.py map` : page HTML autonome en français ou en anglais (`--lang en`), tournées en couleur, retards et non planifiés |
| **Un plan expliqué** | taux d'allocation, jobs non planifiés *avec la cause probable*, ratio trajet/travail, retards, solde de crédits |
| **Des chiffres pour convaincre** | [`kpis-metier.md`](../skill/reference/kpis-metier.md), `compare_scenarios.py` (avant/après mesuré, jamais promis) |
| **Un entretien de découverte guidé** | QCM conversationnel avec état persistant et PRD final (`interview_state.py`) |
| **Des clients prêts** | `skill/snippets/client.py` et `client.js` : retry sur les seules pannes transitoires, codes d'erreur de la v1 ; et 8 autres langages : [langages.md](langages.md) |

## Ce que l'API sait faire (v1 self-service)

<p align="center"><img src="../skill/assets/data-model.svg" alt="Modèle de données API v1" width="100%"></p>

Fenêtres horaires et priorités · compétences obligatoires · pauses et indisponibilités · ressource déjà engagée ·
heures supplémentaires et coûts · objectifs d'optimisation (`minimize_travel`, `minimize_resources`,
`maximize_on_time_starts`, `balance_workload`) · jusqu'à 2 000 jobs et 50 ressources par appel · géocodage.

Binôme, stock de pièces, ordre entre jobs, horizon borné, disponibilité récurrente : **offre complète Nomadia**
([`offre-complete-nomadia.md`](../skill/reference/offre-complete-nomadia.md)) — voir le contact du
[README](../README.md#contact). `nomadia fit` tranche en 2 minutes : API v1 ou offre complète ?

Le détail de chaque champ : [`skill/reference/entities.md`](../skill/reference/entities.md).

## Exemples par secteur

[`skill/examples/secteurs/`](../skill/examples/secteurs/README.md) : maintenance CVC (Lyon), soins infirmiers à domicile
(Marseille), livraison d'électroménager (Île-de-France), chantiers sur deux jours (Bordeaux). Tous validés et envoyés
à l'API réelle par le test réel. Chaque exemple se rejoue dans la [démo en ligne](https://bicher20.github.io/FSM-API-Copilote/).
