# Éditeurs de logiciels : intégrer l'optimisation de tournées dans ton produit

[← README](../README.md) · [English](en/editeurs.md)

Tu édites un logiciel (FSM, ERP, CRM, GMAO, logiciel métier) et tu veux proposer à tes clients une planification
optimisée des interventions, sans construire un moteur. L'API Scheduler fait le calcul ; ton produit garde
l'interface, les données et la relation client. Cette page dit comment l'intégrer proprement, à partir de ce qu'on
a mesuré sur l'API réelle.

## En 15 minutes, voir le résultat sur tes données

```bash
pip install "git+https://github.com/bicher20/FSM-API-Copilote"
nomadia essai mon-essai --demo     # sans clé : parcours complet sur le simulateur
nomadia essai mon-essai --yes      # avec la clé de test : vrai géocodage, vrai plan, carte
```

Puis `nomadia match` rapproche ton modèle de données (techniciens, interventions, sites) des champs de l'API, et
`nomadia snippet --detect .` te donne un client dans le langage de ton produit (10 langages, testés chaque semaine
contre l'API).

## Architecture recommandée

| Règle | Pourquoi |
|---|---|
| **Appeler l'API depuis ton serveur, jamais depuis le navigateur ou l'appli mobile** | la clé ne doit jamais sortir de ton infrastructure |
| **Une clé par environnement** (recette, production) et, si tu factures l'usage, **par client** | suivre la consommation de chaque client, révoquer sans tout couper |
| **Lancer le calcul dans une file de travail**, puis notifier l'utilisateur | l'API répond en synchrone et coupe le calcul à **45 s** ; une interface ne doit pas rester figée |
| **Découper les gros plans par agence ou par zone** (`nomadia split`), appels en parallèle | 50 ressources au plus par requête, et 45 s de calcul |
| **Mettre en cache le géocodage** des adresses clients | 1 crédit par lot de 10 adresses ; une adresse ne change pas à chaque planification |
| **Garder le décalage horaire de chaque date** (`+01:00` l'hiver, `+02:00` l'été en France) | l'API ne convertit pas les fuseaux |
| **Ne fixer (`fixed_resource_id`, `fixed_start`) que ce qui est imposé** | les fixations passent avant toutes les règles, sans alerte en cas de conflit |
| **Journaliser l'identifiant de chaque requête** (en-tête `x-request-id` quand l'API le renvoie) | le support Nomadia peut rejouer un calcul qui pose question |
| **Valider avant d'envoyer** (`nomadia doctor`, gratuit) | une requête refusée ne coûte rien, mais fait perdre un aller-retour à l'utilisateur |

## Ce que l'API fait, et ce qu'elle ne fait pas (offre self-service)

- **Oui** : tournées sur un ou plusieurs jours, compétences, créneaux promis, priorités et urgences, pauses,
  indisponibilités, plusieurs dépôts, techniciens qui partent de chez eux, objectif au choix (moins de trajets,
  moins de ressources, ponctualité, charge équilibrée), géocodage.
- **Pas dans cette offre** : enlèvements et livraisons appariés, capacités de chargement, replanification en continu,
  calcul asynchrone de très gros volumes. `nomadia fit` dit en 2 minutes si un besoin relève de l'offre complète
  (moteur Enterprise), vers laquelle on peut basculer sans changer d'interlocuteur.
- **À savoir** : le moteur respecte strictement les contraintes et calcule avec des temps de trajet prudents. Les
  plans tiennent sur le terrain ; en contrepartie, sur de gros volumes, il peut laisser de côté des interventions
  qu'un plan plus serré aurait casées. L'API dit pourquoi pour chacune : c'est l'information à montrer à ton
  utilisateur (plus de techniciens, créneaux plus larges, autre répartition).

## Exemples à montrer à tes clients

La [démo en ligne](https://bicher20.github.io/FSM-API-Copilote/) rejoue 23 plans réels dans une vingtaine de
métiers. Chaque plan donne le fichier JSON envoyé à l'API : c'est un bon point de départ pour ton propre
convertisseur.

## Contact

Marouane Bicher, Nomadia, +33 7 80 90 16 25 (adresse mail sur la [démo en ligne](https://bicher20.github.io/FSM-API-Copilote/)).
