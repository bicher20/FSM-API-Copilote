# Essai pilote — 45 minutes pour juger l'API Scheduler de Nomadia

Merci de tester ! Le but : savoir en moins d'une heure si l'API résout **votre** problème de planification, et nous
dire honnêtement ce qui coince. Tout se passe sur l'**environnement de test** de Nomadia : aucun risque, aucun
engagement.

**Il vous faut** : Python 3.10+ (ou rien, avec Codespaces), et une **clé de test** que Nomadia vous fournit
(demande : marouane.bicher@nomadia.com — +33 7 80 90 16 25).

## Le parcours

| Étape | Temps | Commande / action | Ce qu'on regarde |
|---|---|---|---|
| 1. Le besoin rentre-t-il ? | 2 min | `nomadia fit` | verdict : API v1, adaptations, ou offre complète |
| 2. Installer | 2 min | `pip install "git+https://github.com/bicher20/FSM-API-Copilote"` | aucune dépendance |
| 3. Voir un plan | 1 min | `nomadia demo` puis la [démo en ligne](https://bicher20.github.io/FSM-API-Copilote/) | 4 métiers planifiés par l'API réelle |
| 4. Vos données | 15 min | `nomadia init essai` → remplir les 2 CSV → `nomadia convert essai/jobs.csv essai/resources.csv -o essai/payload.json` → `nomadia doctor essai/payload.json` | validation gratuite, recommandations |
| 5. Vrai appel | 5 min | `NOMADIA_TEST_API_KEY=… nomadia run essai/payload.json --yes` puis `nomadia map essai/payload.json essai/payload.response.json -o plan.html` | plan, jobs non planifiés et pourquoi, carte |
| 6. Dans votre code | 15 min | `nomadia snippet --detect .` (client dans votre langage) ou, pour un agent IA, le serveur MCP (README) | temps pour brancher l'appel |
| 7. Votre avis | 5 min | [formulaire de retour](https://github.com/bicher20/FSM-API-Copilote/issues/new?template=retour-pilote.yml) | ce qui a marché, ce qui a bloqué |

Avec un agent IA (Claude, Cursor, VS Code) : dites-lui simplement « utilise le skill Nomadia pour planifier mes
interventions », il suit ce parcours avec vous.

## Ce qu'on vous demande en retour

- **Le temps** jusqu'au premier plan sur vos données.
- **Le premier blocage** rencontré, même petit (une erreur incompréhensible compte double).
- **Votre langage** et votre outil actuel (Excel, logiciel FSM, développement maison…).
- **Votre décision** : continuer, attendre, ou ce n'est pas pour vous — et pourquoi.

## Ce qu'on s'engage à faire

- Répondre à chaque retour sous 2 jours ouvrés.
- Corriger en priorité ce qui vous a bloqué, et vous le dire.
- Ne jamais utiliser vos données en dehors de cet essai. Pour les identifiants : option `pseudonymize_ids`
  (voir `skill/reference/securite-rgpd.md`).
