# Avant-vente, décideurs et DPO

[← Retour au README](../README.md) · 🇬🇧 [English](en/avant-vente.md)

## Montrer

- **La [démo en ligne](https://bicher20.github.io/FSM-API-Copilote/)** ([in English](https://bicher20.github.io/FSM-API-Copilote/en/)) :
  23 plans réels dans une vingtaine de métiers, jusqu'à 800 livraisons, à rejouer heure par heure. Aucune clé, aucun compte.
- **Le plan du prospect sur une carte** : `nomadia map` (page HTML autonome, tournées en couleur, retards et non
  planifiés ; `--demo` = simulateur, à dire au prospect).
- **Un essai sur ses propres adresses** en 15 minutes : [ESSAI-PILOTE.md](../ESSAI-PILOTE.md).

## Découvrir le besoin

`app/index.html` est un copilote de découverte en **chat** (une seule page HTML, sans backend ni clé API, gratuit,
déployable sur n'importe quel hébergeur statique) : il pose les bonnes questions à un prospect field service,
par thème, et chaque question est reliée au champ exact du modèle. À la fin : un brief copiable. C'est un
enchaînement scripté, pas un moteur conversationnel IA.

`nomadia fit` (2 minutes) dit tôt si le besoin tient dans l'API v1 ou relève de l'offre complète.

## Pilote avec des prospects

Le kit est dans [`pilote/`](../pilote/) : [mails d'invitation](../pilote/invitation.md),
[grille de suivi](../pilote/grille-de-suivi.md), [modèle de bilan](../pilote/bilan.md). Les prospects suivent
[ESSAI-PILOTE.md](../ESSAI-PILOTE.md) et renvoient leur retour par le
[formulaire « retour pilote »](https://github.com/bicher20/FSM-API-Copilote/issues/new?template=retour-pilote.yml).
`nomadia adoption --md rapport.md` résume l'usage (vues, clones, retours, temps par étape), sans aucun pistage.

## Décideur (DSI, ops)

Ce qui t'importe : un essai sans risque, des chiffres sur tes données, une décision défendable.
Commence par le [dossier décideur](../skill/reference/dossier-decideur.md) : protocole d'essai, critères de sortie,
réversibilité. Puis `nomadia map` : le plan sur une carte. Les chiffres : [`kpis-metier.md`](../skill/reference/kpis-metier.md)
et `nomadia compare` (avant/après mesuré, jamais promis).

## DPO / sécurité

Ce qui t'importe : quelles données sortent, où va la clé. Lis [Sécurité et RGPD](../skill/reference/securite-rgpd.md) :
ids pseudonymisables, aucun nom envoyé, questions à poser à Nomadia.

## Faire porter le dépôt par Nomadia

Organisation GitHub, adresse de la démo, PyPI, adresse de production : [PASSAGE-CHEZ-NOMADIA.md](../PASSAGE-CHEZ-NOMADIA.md).
