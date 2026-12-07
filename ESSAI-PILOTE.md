# Essai pilote — un plan de tournées sur vos données en 15 minutes

Merci de tester ! Le but : savoir vite si l'API Scheduler de Nomadia résout **votre** problème de planification,
et nous dire honnêtement ce qui coince.

- **Une seule commande** : `nomadia essai`. Elle part de vos fichiers CSV avec des adresses et va jusqu'à une
  carte du plan.
- **Toujours l'environnement de TEST** de Nomadia. Aucun risque, aucun engagement, aucune donnée de production.
- **Aucun pistage.** L'outil n'envoie rien chez nous. Vous seul décidez de ce que vous nous renvoyez (étape finale).

## Avant de lancer le chrono (5 minutes, une seule fois)

| Il vous faut | Comment |
|---|---|
| Python 3.10 ou plus | `python --version` (sous Windows : `py --version`) |
| Le copilote | `pip install "git+https://github.com/bicher20/FSM-API-Copilote"` (aucune dépendance) |
| Une clé de **TEST** (seulement pour le vrai plan) | créez votre compte puis une clé sur https://scheduler-api-test.nomadia-app.com/dashboard/cles-api. Elle n'est affichée qu'une fois : copiez-la tout de suite. |
| Pas encore de clé ? | aucun souci : `--demo` fait tout le parcours avec un simulateur local, sans clé ni réseau |

Rangez la clé dans une variable d'environnement, jamais dans un fichier ni dans un message :

```bash
export NOMADIA_TEST_API_KEY="…"          # macOS / Linux
$env:NOMADIA_TEST_API_KEY="…"            # Windows PowerShell
```

Vérifiez l'installation : `nomadia --help` doit afficher la liste des commandes, dont `essai`.

## Le parcours chronométré : 15 minutes

Notez l'heure de départ. `nomadia essai` affiche aussi le **temps écoulé à chaque étape** : gardez cette sortie,
elle sert pour votre retour.

### Minute 0 à 5 — préparer le dossier

Créez un dossier, par exemple `mon-essai/`, avec vos fichiers CSV : vos interventions et vos techniciens, avec
leurs **adresses postales** (pas besoin de coordonnées GPS). Quelques dizaines de lignes suffisent.

Conseil : retirez les noms de clients. Un identifiant suffit (`C001`, `C002`…). Voir
`skill/reference/securite-rgpd.md`.

### Minute 5 à 8 — premier plan simulé, sans clé

```bash
nomadia essai mon-essai --demo
```

Ce que vous devez voir, dans l'ordre :

| Étape | Ce qui s'affiche | Si ça bloque |
|---|---|---|
| 1. Lecture et géocodage | le nombre d'interventions et de techniciens lus ; les adresses transformées en positions (simulées en `--demo`) | colonnes non reconnues : relisez le message, il nomme la colonne. Adresse introuvable : corrigez-la ou ajoutez la ville et le code postal |
| 2. Conversion | la requête prête pour l'API (fichier JSON dans le dossier) | date ou durée illisible : le message nomme la ligne et la colonne ; comparez avec l'exemple de `nomadia essai --help` |
| 3. Vérification | « OK », ou une liste d'erreurs et de conseils. Gratuit, local | [Dépannage §3 et §9](skill/troubleshooting.md) |
| 4. Coût | le nombre de crédits que coûterait le vrai calcul | rien à faire en `--demo` |
| 5. Calcul du plan | le résumé : interventions planifiées / non planifiées | [Dépannage §2](skill/troubleshooting.md) (non planifiées) et [§3](skill/troubleshooting.md) (rien de planifié) |
| 6. Carte | le chemin de `plan.html`. Ouvrez-le : une tournée par technicien | carte vide ou « API KEY REQUIRED » : [Dépannage, dernière section](skill/troubleshooting.md) |

Repère : **premier plan simulé à la minute 8**. Le simulateur n'est pas le moteur Nomadia : il sert à vérifier
vos données, pas à juger la qualité du plan.

### Minute 8 à 12 — le vrai plan, avec votre clé de test

```bash
nomadia essai mon-essai --yes
```

Mêmes 6 étapes, mais cette fois :

- l'étape 1 **géocode pour de vrai** (1 crédit par lot de 10 adresses) ;
- l'étape 4 affiche le coût **avant** l'appel ; `--yes` confirme que vous l'acceptez ;
- l'étape 5 appelle **le moteur réel** de Nomadia sur l'environnement de test (jusqu'à ~45 s pour un gros plan).

| Message | Signification | Que faire |
|---|---|---|
| `401 invalid_api_key` | clé absente, mal copiée, ou créée sur un autre portail | recréez une clé sur le portail de test ([Dépannage §1](skill/troubleshooting.md)) |
| `402 trial_no_credits` | plus de crédits d'essai | écrivez-nous, on recharge |
| `400 invalid_request` | un champ refusé ; `details` le nomme | [Dépannage §1](skill/troubleshooting.md) |
| `502` / `504` | moteur indisponible ou plan trop gros | relancez une fois, sinon réduisez le fichier |
| `Name or service not known` | réseau, proxy ou VPN | [Dépannage §8](skill/troubleshooting.md) |

Aucun crédit n'est débité sur une erreur.

### Minute 12 à 15 — lire le plan

Ouvrez `plan.html`. Regardez :

1. **Les interventions non planifiées** et leur raison (compétence manquante, créneau trop court, trop loin…).
2. **Le temps de trajet** par technicien : est-il crédible pour votre terrain ?
3. **Ce qui manque** pour que ce plan soit utilisable chez vous demain matin.

Le plan vous semble faux ? [Dépannage §4](skill/troubleshooting.md) avant de conclure. Toujours bloqué : écrivez-nous
(voir plus bas), on répond sous 2 jours ouvrés.

## Pour aller plus loin (hors chrono)

- Brancher l'appel dans votre code : `nomadia snippet --detect .` (client prêt dans votre langage).
- Avec un agent IA (Claude, Cursor, VS Code) : « utilise le skill Nomadia pour planifier mes interventions ».
- Le guide pas à pas : [skill/ONBOARDING.md](skill/ONBOARDING.md).

## Renvoyer votre retour (5 minutes)

Remplissez le [formulaire de retour pilote](https://github.com/bicher20/FSM-API-Copilote/issues/new?template=retour-pilote.yml).
Pas de compte GitHub, ou vous préférez la discrétion ? Envoyez les mêmes réponses par mail.

Ce qu'on vous demande :

- **Les temps** : premier plan simulé, premier plan réel, et le temps par étape affiché par `nomadia essai`.
- **L'étape où vous avez bloqué**, même brièvement (un message incompréhensible compte double).
- **Votre langage** de développement et votre outil actuel (Excel, logiciel FSM, développement maison…).
- **Votre décision** : continuer, attendre, ou ce n'est pas pour vous — et pourquoi.

**Ne collez JAMAIS de clé API ni de données clients** (noms, adresses, téléphones) dans le formulaire.
Une clé qui a circulé en clair doit être supprimée sur le portail et remplacée.

## Ce qu'on s'engage à faire

- Répondre à chaque retour sous 2 jours ouvrés.
- Corriger en priorité ce qui vous a bloqué, et vous le dire.
- Ne jamais utiliser vos données en dehors de cet essai.

Contact : Marouane Bicher, ingénieur solutions Nomadia — marouane.bicher@nomadia.com — +33 7 80 90 16 25.
