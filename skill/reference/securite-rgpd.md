# Sécurité et RGPD — ce que le DPO va demander

Deux colonnes, sans mélange : ce que **ce skill** garantit (vérifiable dans le code), et ce que **seul Nomadia**
peut confirmer (à demander, jamais à inventer).

## Ce qui part vers l'API, et ce qui n'y part pas

| Donnée | Envoyée ? | Commentaire |
|---|---|---|
| Identifiants d'interventions et de techniciens | oui, **ou pseudonymisés** | option `"pseudonymize_ids": true` du mapping : l'API ne voit que `J1`, `R1`… ; les vrais ids sont restitués localement |
| Coordonnées GPS des interventions et dépôts | oui | indispensables au calcul. Une adresse de domicile est une **donnée personnelle** |
| Dates, durées, compétences, priorités | oui | pas de donnée nominative en soi |
| Noms, téléphones, e-mails, commentaires | **non** | le schéma v1 n'a aucun champ pour cela ; l'API rejette les champs inconnus |
| Adresses postales | seulement au **géocodage** | `POST /v1/geocode`, si le client n'a pas déjà les GPS |

## Ce que ce skill garantit (vérifiable dans le code)

- **Clé d'API** : lue dans une variable d'environnement, jamais écrite dans un fichier, un log ou git.
  `NOMADIA_TEST_API_KEY` par défaut ; la clé de production n'est jamais lue sans `NOMADIA_ENV=prod` **et**
  `NOMADIA_CONFIRM_PROD=yes`.
- **Pas de stockage côté skill** : les scripts tournent chez le client ; rien n'est envoyé ailleurs qu'à l'API
  Nomadia (ou à la sandbox locale).
- **Journal shadow** (`nomadia_shadow.jsonl`) : KPIs, latence, codes d'erreur, ids des données écartées. Il
  reste chez le client ; avec la pseudonymisation, la comparaison et les ids écartés restent en ids réels
  **locaux** (le journal est à protéger comme les données métier).
- **Réversibilité** : `NOMADIA_MODE=off` ramène l'application à son comportement d'origine, sans redéploiement.
- **Pas de dépendance** : Python et Node standard, aucune librairie tierce à auditer.

## À demander à Nomadia (ne jamais répondre à sa place)

- Hébergement des données (pays, prestataire), durée de conservation des requêtes et des plans.
- Contrat de sous-traitance (DPA, article 28 RGPD), liste des sous-traitants ultérieurs.
- Chiffrement en transit (HTTPS — visible) et au repos ; journalisation des accès.
- Procédure en cas de violation de données ; contact DPO de Nomadia.

Contact : Marouane Bicher — marouane.bicher@nomadia.com — +33 7 80 90 16 25.

## Recommandations au client

1. Activer `pseudonymize_ids` dès le premier essai.
2. Essai sur le **compte test**, avec un échantillon de données réelles mais limité (une agence, une semaine).
3. Le journal shadow et `sample_data.json` sont des données métier : ne pas les committer, droits d'accès restreints.
