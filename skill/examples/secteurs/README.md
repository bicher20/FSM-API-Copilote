# Exemples par secteur

Des payloads réalistes, prêts à envoyer, pour qu'un prospect se reconnaisse dans son métier. Tous passent le
validateur ; `live_check.py --examples` les envoie aussi à l'API réelle (environnement de test).

| Fichier | Métier | Ce qu'il montre |
|---|---|---|
| `maintenance_cvc_lyon.json` | Maintenance chauffage / clim / électricité | 6 techniciens aux compétences différentes (`Gaz`, `Froid`, `Electricite`), urgences `critical` (fuite de gaz), créneaux clients de 2 h, pause déjeuner, un job attribué d'office, `max_jobs_per_shift` |
| `soins_domicile_marseille.json` | Soins infirmiers à domicile | Tournées du matin depuis le domicile de chaque infirmière, insuline à faire **avant 7 h 45 sans retard possible**, pansements complexes réservés aux infirmières habilitées |
| `livraison_idf.json` | Livraison et installation d'électroménager | 6 camions depuis Rungis, créneaux de 2 h, objectif `minimize_resources` (utiliser le moins de camions possible), pénalité par camion utilisé, temps de trajet majoré de 30 % (circulation) |
| `btp_bordeaux_2jours.json` | Chantiers plomberie / électricité | Horizon de **deux jours**, chantiers longs **découpables** (`split_allowed`), indisponibilité d'un compagnon le 2ᵉ matin, objectif `balance_workload` |

Essayer :

```bash
python skill/scripts/nomadia.py doctor skill/examples/secteurs/maintenance_cvc_lyon.json
python skill/scripts/nomadia.py run skill/examples/secteurs/maintenance_cvc_lyon.json --yes   # compte test
python skill/scripts/nomadia.py map skill/examples/secteurs/maintenance_cvc_lyon.json \
       skill/examples/secteurs/maintenance_cvc_lyon.response.json -o plan.html
```

Les coordonnées sont fictives (tirées autour de la ville) ; les dates sont celles de la semaine du 7 décembre 2026.
