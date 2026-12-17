# Démarrage rapide — pour un client qui reçoit ce skill

Ce document couvre tout le trajet entre « je viens de recevoir ce dossier » et « j'ai une vraie
réponse de l'API entre les mains ». Si tu es un agent IA qui découvre ce skill dans une
conversation, suis ces étapes toi-même avec l'utilisateur plutôt que de les réexpliquer de zéro.

## Sommaire

- [0. Ce qu'il faut savoir avant de commencer (API v1, doc du 03/12/2026)](#0-ce-quil-faut-savoir-avant-de-commencer-api-v1-doc-du-03122026)
- [1. Installer le skill](#1-installer-le-skill)
- [2. Configurer sa clé API Nomadia](#2-configurer-sa-clé-api-nomadia)
- [3. Premier test — sans consommer de crédits](#3-premier-test--sans-consommer-de-crédits)
- [4. Premier vrai appel API](#4-premier-vrai-appel-api)
- [5. Et après ?](#5-et-après-)
- [Environnement sans accès réseau externe](#environnement-sans-accès-réseau-externe)
- [Erreur DNS (« Name or service not known » / « could not resolve host »)](#erreur-dns--name-or-service-not-known----could-not-resolve-host-)

## 0. Ce qu'il faut savoir avant de commencer (API v1, doc du 03/12/2026)

- Serveur à utiliser : **l'environnement de TEST** `https://scheduler-api-test.nomadia-app.com/api` (appels sur `/v1/schedule` et `/v1/geocode`).
  L'adresse de production citée par la doc publique (`https://scheduler-api.nomadia-app.com/api`) ne répondait pas au 04/12/2026 (domaine
  inexistant) : ne la viser que sur instruction explicite de Nomadia.
- Portail pour créer ses clés (test) : https://scheduler-api-test.nomadia-app.com/dashboard/cles-api
  (5 clés max par compte, clé affichée **une seule fois**, un nom par usage conseillé).
- **Le schéma a changé** par rapport aux premières versions du skill (≤ 1.37) : si le client a déjà
  des payloads, `scripts/migrate_payload.py` les convertit (voir `SKILL.md`). L'API rejette désormais
  les champs inconnus.
- Crédits : `5 + ressources × jobs planifiés` par appel ; les erreurs ne coûtent rien.

## 1. Installer le skill

Selon l'agent IA utilisé :

**Claude Code :**
```bash
mkdir -p ~/.claude/skills
cp -r skill ~/.claude/skills/nomadia
```
Le skill n'est visible qu'au **prochain démarrage** de l'agent — pas dans la session en cours.

**Cursor / autre agent** : copier le dossier `skill/` à l'endroit où cet agent cherche ses
skills/règles/contexte (voir sa documentation) — `SKILL.md` et les fichiers qu'il référence restent
valables quel que soit l'agent (voir la note « agent-agnostique » en tête de `SKILL.md`).

## 2. Configurer sa clé API Nomadia

En une phrase, à dire au client : **une seule clé, celle de l'environnement de test, et seulement pour les vrais
appels** ; la démo, le simulateur, la validation et l'estimation du coût n'en demandent aucune (tableau : README,
« Clé API : laquelle, où, et quand »).

**Note pour l'agent IA : c'est une question à poser explicitement au client, jamais une supposition.**
Avant le moindre appel réel (`compare_scenarios.py --api-key`, ou tout script qui envoie une
requête), demande :

> As-tu déjà un compte sur le portail Nomadia Scheduler et ta propre clé API ?

- **Si non** : dirige-le vers le portail de test https://scheduler-api-test.nomadia-app.com/dashboard/cles-api pour créer son compte
  (essai) et générer sa clé. Ne jamais lui proposer une clé déjà présente
  ailleurs (y compris la tienne si tu es l'intégrateur et pas le client final).
- **Si `NOMADIA_TEST_API_KEY` est déjà définie dans l'environnement** (shell, `.env`…) : ne jamais supposer
  qu'elle appartient au client courant — confirmer à qui elle appartient avant tout appel réel. Une
  clé qui traîne d'une session précédente (test, démo, autre client) n'est pas la bonne par défaut.
- **Si la clé a été créée sur l'ancien portail de test** : elle peut ne pas être valide sur le portail
  actuel (`401 invalid_api_key`) — en créer une nouvelle.

Une fois la bonne clé confirmée :

1. **Ne jamais l'écrire en dur dans un fichier** qui pourrait être commité ou partagé. La charger en
   variable d'environnement avant chaque session :
   ```bash
   export NOMADIA_TEST_API_KEY="ta_clé_ici"
   ```
2. Si la clé a été partagée une fois en clair (chat, email…), la considérer comme compromise : la
   supprimer (ou la bloquer) sur le portail et en créer une autre. Une clé bloquée compte dans la
   limite de 5.

## 3. Premier test — sans consommer de crédits

```bash
python3 skill/scripts/doctor.py skill/examples/01_minimal.json
```
Aucun appel réseau : validation locale + recommandations basées sur la configuration.

## 4. Premier vrai appel API

```bash
python3 -c "
import os, json, urllib.request, urllib.error

BASE_URL = os.environ.get('NOMADIA_BASE_URL', 'https://scheduler-api-test.nomadia-app.com/api').rstrip('/')
print(f'[INFO] Appel réel vers {BASE_URL} — consomme des crédits (5 + ressources x jobs planifiés).')

key = os.environ['NOMADIA_TEST_API_KEY']
with open('skill/examples/01_minimal.json') as f:
    payload = json.load(f)

req = urllib.request.Request(
    BASE_URL + '/v1/schedule',
    data=json.dumps(payload).encode('utf-8'),
    headers={'Content-Type': 'application/json', 'x-api-key': key},
    method='POST',
)
try:
    with urllib.request.urlopen(req, timeout=90) as resp:
        print('HTTP', resp.status)
        body = resp.read().decode('utf-8')
        with open('nomadia_response.json', 'w') as out:
            out.write(body)
        print('Sauvegardé dans nomadia_response.json')
except urllib.error.HTTPError as e:
    print('HTTP ERROR', e.code)
    print(e.read().decode('utf-8', errors='replace')[:1000])
except urllib.error.URLError as e:
    print('URL ERROR', e.reason)
"
```

Puis analyser le résultat :
```bash
python3 skill/scripts/doctor.py skill/examples/01_minimal.json --response nomadia_response.json
```

**Premier appel :** le schéma v1 du skill est vérifié par de vrais appels sur l'environnement de test
(04/12/2026, puis chaque semaine). Si la réponse ne ressemble pas à
`summary` / `routes` / `unallocated_job_reasons` / `usage` (voir `reference/entities.md`), ou si
l'API renvoie un 400 sur un payload que `doctor.py` valide, **signale-le** (`FEEDBACK.md`) : c'est
exactement l'information qui permet de recaler le skill.

## 5. Et après ?

- Besoin métier réel à modéliser → `SKILL.md` §2 (procédure) et §2bis (objectif → configuration).
- Un exemple proche de ton cas → `examples/README.md`.
- Des payloads de l'ancien schéma à convertir → `scripts/migrate_payload.py`.
- Une erreur ou un résultat inattendu → `troubleshooting.md`.
- Un problème avec le skill lui-même → `FEEDBACK.md` (à la racine du repo, fourni séparément).

## Environnement sans accès réseau externe

Si l'agent IA tourne dans un sandbox cloud qui bloque les appels HTTPS sortants (liste blanche), l'étape 4
échouera avec une erreur réseau même avec une clé valide et un payload correct. Ce n'est pas un problème
du skill : faire l'appel depuis un poste ayant un accès normal.

## Erreur DNS (« Name or service not known » / « could not resolve host »)

1. Vérifier l'hôte ciblé : c'est `scheduler-api-test.nomadia-app.com` (environnement de test). L'adresse de
   production de la doc, `scheduler-api.nomadia-app.com`, n'existait pas au 04/12/2026. Chercher dans le code/`.env` un `NOMADIA_BASE_URL` périmé.
2. Vérifier avec un résolveur public :
   ```bash
   dig @1.1.1.1 scheduler-api-test.nomadia-app.com
   # ou : nslookup scheduler-api-test.nomadia-app.com 1.1.1.1
   ```
3. Si ça ne résout toujours rien, le problème est local (VPN, proxy d'entreprise, filtrage, `/etc/hosts`) :
   essayer depuis un autre réseau (partage de connexion mobile, par exemple).
