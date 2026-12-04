# Mode intégration — brancher l'API dans l'application d'un client, sans rien casser

Quand l'utiliser : le client a une application existante (qui planifie déjà, à sa façon) et veut tester
l'API Nomadia **sans risquer son fonctionnement**. Principe : on **ajoute** une couche à côté du code
existant, éteinte par défaut ; on ne réécrit jamais l'existant.

## Règles d'or (non négociables)

1. **Compte test uniquement.** Le client passe par un compte d'essai, jamais par la production. L'adaptateur
   lit `NOMADIA_TEST_API_KEY` par défaut ; la clé de prod n'est lue qu'avec `NOMADIA_ENV=prod` **et**
   `NOMADIA_CONFIRM_PROD=yes`. Ne jamais demander, coller ou écrire une clé dans le code, git ou un chat.
2. **Ne modifier aucun fichier existant, sauf UN point d'appel** (et seulement après accord du client).
   Travailler sur une **branche** ; jamais de commit direct sur la branche principale du client.
3. **Pas de devinette.** Une unité de durée, un fuseau, un champ ambigu : on demande. `generate_adapter.py`
   refuse de générer tant que le mapping contient « A CONFIRMER ».
4. **Garantir ce qui est garanti, rien de plus** : tests, mode ombre, repli. Jamais « zéro risque ».
5. **Hors périmètre v1 = on le dit.** Binômes, stock de pièces, ordre entre jobs, horizon borné,
   disponibilités récurrentes : l'API v1 les rejette. Les lister dans le rapport au client ; ne pas les
   contourner (`reference/offre-complete-nomadia.md`).

## Procédure

1. **Scanner** (lecture seule) : `python scripts/scan_codebase.py /depot/client --json rapport.json --mapping nomadia_mapping.json`
   → langages, moteurs déjà utilisés, points d'insertion probables, modèles candidats, brouillon de mapping,
   liste « à confirmer ». Lire ensuite le code des fichiers signalés : le scanner est heuristique.
0. **Adéquation et devis** : `nomadia.py fit` (API v1 ou offre complète ?) puis `nomadia.py estimate /depot/client --md estimation.md`
   (fourchette d'effort heuristique, signaux de besoins hors v1).
2. **Confirmer le mapping avec le client** (champ par champ ce qui est ambigu : durée et son unité, fuseau,
   priorité et ses valeurs, compétences, coordonnées GPS). Compléter `nomadia_mapping.json`. Si les adresses
   n'ont pas de GPS : géocoder d'abord (`POST /v1/geocode`, 1 crédit par lot de 10). Proposer
   `"pseudonymize_ids": true` (ids opaques vers l'API, vrais ids restitués localement — `securite-rgpd.md`).
3. **Générer** : `python scripts/generate_adapter.py --mapping nomadia_mapping.json --out /depot/client/nomadia_integration [--lang node] [--sample sample_data.json]`
4. **Tester sur la sandbox locale** (sans clé, sans crédit) : `python -m unittest nomadia_integration.test_integration -v`
   (Node : `node --test nomadia_integration.test.js`). 8 tests : off inchangé, shadow sans effet sur l'appli,
   pannes simulées, repli, prod refusée sans confirmation, clé de prod jamais lue en test, données
   inexploitables écartées et listées.
5. **Adapter `adapters.py`** (2 fonctions) : `legacy_to_neutral` (comparaison) et `neutral_to_client` (mode `on`).
6. **Poser le point d'appel** (la seule modification de l'existant) :
   `schedule(jobs, resources, legacy=lambda: ancien_planificateur(jobs, resources))`.
7. **Compte test réel** : `NOMADIA_TEST_API_KEY` + `NOMADIA_MODE=shadow`, quelques jours. Lire
   `nomadia_shadow.jsonl`, ou mieux : `nomadia.py report nomadia_shadow.jsonl --md rapport.md` (rapport d'une page
   pour le client, critères de passage en `on` ; les appels sandbox sont exclus).
8. **Décider avec le client** : passer en `on` (repli conservé) seulement si le journal est propre. Si le
   client veut la production : c'est une décision explicite du client, hors de ce skill.

## Les trois modes

| `NOMADIA_MODE` | Effet | Risque |
|---|---|---|
| `off` (défaut) | ancienne logique seule, aucun appel réseau | aucun |
| `shadow` | ancienne logique renvoyée ; API appelée en arrière-plan, comparée, journalisée | aucun (échecs ignorés) |
| `on` | plan Nomadia renvoyé ; repli sur l'ancienne logique à la moindre erreur (réseau, délai, API, payload invalide, crédits) | faible, repli testé |

## La sandbox locale — ce qu'elle est, ce qu'elle n'est pas

`scripts/sandbox_server.py` simule `POST /v1/schedule` et `/v1/geocode` : authentification `x-api-key`,
validation stricte du payload, codes d'erreur, crédits simulés, format de réponse v1, pannes injectables
(`x-sandbox-fail`). **Ce n'est pas le moteur Nomadia** : l'algorithme est un glouton très simple. Elle valide
la **forme** des échanges, pas la **qualité** des plans : ne jamais en tirer un chiffre de gain, ne jamais
comparer ses plans à ceux du client pour argumenter. Le vrai test de qualité = compte test réel de Nomadia.

## Limites à dire au client

- Le scanner et le mapping sont des aides, pas une garantie : sur du code inconnu, les tests et le mode ombre
  sont le vrai filet.
- Le schéma v1 est identique à l'OpenAPI officiel de la doc (vérifié le 04/12/2026) ; il n'est pas vérifié par un appel réel tant qu'un
  premier appel n'a pas été fait avec une clé de test.
- « Compte test » = clé d'un compte d'essai (la doc publique ne mentionne pas de serveur de test séparé).
  Les crédits d'essai sont limités et expirent ; le journal les affiche.
