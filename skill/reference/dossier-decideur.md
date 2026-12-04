# Dossier décideur — essayer Nomadia sans porter de risque

Pour le DSI, le directeur des opérations ou l'acheteur qui doit **décider et défendre** la décision.

## Ce que l'essai coûte et ce qu'il risque

| | |
|---|---|
| **Risque pour l'existant** | nul en mode `shadow` : l'application continue de fonctionner comme avant ; l'API est appelée à côté et ses échecs sont ignorés |
| **Retour arrière** | une variable d'environnement (`NOMADIA_MODE=off`), sans redéploiement |
| **Coût de l'essai** | plafonné par le compte test (crédits d'essai) ; chaque appel affiche les crédits consommés ; les erreurs ne coûtent rien |
| **Effort** | fourchette chiffrée par l'intégrateur (`nomadia.py estimate`), typiquement quelques jours-homme + 1 à 2 semaines d'observation |
| **Données** | identifiants pseudonymisables, aucun nom ni téléphone envoyé (voir `securite-rgpd.md`) |

## Protocole d'essai proposé (à adapter)

1. **Périmètre** : une agence, des données réelles, 1 à 2 semaines, compte **test**.
2. **Avant de commencer, écrire les critères de sortie** — par exemple :
   - succès technique ≥ 99 % des appels, latence p95 ≤ 30 s ;
   - indicateurs métier choisis par VOUS : km parcourus, interventions non planifiées, retards ;
   - « si les critères ne sont pas atteints, on arrête, sans suite ».
3. **Mesurer** : `nomadia.py report nomadia_shadow.jsonl --md rapport.md` (rapport d'une page).
4. **Décider** sur les chiffres de VOS données. Pas sur une démo, pas sur une promesse.

## Ce que l'essai ne prouve pas

- La **sandbox locale** est un simulateur : ses chiffres ne valent rien pour décider. Seul le compte test réel compte.
- Le taux « même technicien que l'ancienne logique » mesure un **écart**, pas une qualité.
- Les besoins hors API v1 (binômes, stock, ordre entre interventions) ne seront pas couverts : `nomadia.py fit`
  le dit en 2 minutes ; dans ce cas, c'est l'offre complète qu'il faut évaluer.

## Pour défendre la décision en interne

Joindre : le rapport d'essai, l'estimation d'effort, `securite-rgpd.md`, et les critères de sortie signés avant
l'essai. Contact Nomadia : Marouane Bicher — marouane.bicher@nomadia.com — +33 7 80 90 16 25.
