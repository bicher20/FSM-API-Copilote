# Clients par langage

Un client prêt à l'emploi dans le langage de ton projet, **sans dépendance** (sauf `requests` en Python), avec le
**même contrat** partout et **vérifié en CI** contre la sandbox (`scripts/test_snippets.py`) :

- `schedule(payload)` → `POST /v1/schedule` · `geocode(addresses)` → `POST /v1/geocode` ;
- erreurs par `code` stable (`invalid_request`, `invalid_api_key`, `no_credits`…), jamais par le texte ;
- **une seule** nouvelle tentative, et seulement sur 502 / 504 / réseau (une erreur 4xx ne se corrige pas en réessayant) ;
- `scheduleOrFallback(payload, ancienneLogique)` : Nomadia si tout va bien, sinon l'ancienne logique — l'application
  ne casse jamais à cause de l'API ;
- environnement de **test** par défaut ; clé dans `NOMADIA_TEST_API_KEY`, jamais dans le code.

| Langage | Fichier | Lancer la démo | Intégration conseillée |
|---|---|---|---|
| Python | `client.py` | `python client.py payload.json` | Django / FastAPI : dans une tâche (Celery, RQ) ; adaptateur généré disponible |
| JavaScript | `client.js` | `node client.js payload.json` | Express / NestJS : service + file (BullMQ) ; adaptateur généré disponible |
| TypeScript | `typescript/nomadia.ts` | `node --experimental-strip-types typescript/nomadia.ts payload.json` | types `Payload` et `Plan` complets ; côté serveur uniquement |
| Java / Kotlin | `java/NomadiaClient.java` | `java java/NomadiaClient.java payload.json` | Spring Boot : `@Bean` + `@Async` ; brancher Jackson/Gson |
| C# / .NET | `csharp/` | `dotnet run --project csharp -- payload.json` | ASP.NET Core : `AddSingleton` + `BackgroundService` |
| PHP | `php/nomadia.php` | `php php/nomadia.php payload.json` | Laravel : singleton + Job en file ; Symfony : service + Messenger |
| Go | `go/nomadia.go` | `go run go/nomadia.go payload.json` | renommer le package ; `ScheduleOrFallback` générique |
| Ruby | `ruby/nomadia.rb` | `ruby ruby/nomadia.rb payload.json` | Rails : service objet + ActiveJob (Sidekiq) |
| Shell | `shell/nomadia.sh` | `./shell/nomadia.sh payload.json` | cron, CI, exploitation (curl ; jq facultatif) |
| PowerShell 7 | `powershell/nomadia.ps1` | `pwsh powershell/nomadia.ps1 payload.json` | postes et serveurs Windows |

Toutes les démos affichent la même ligne : `OK — jobs planifiés : 2/2 ; crédits : 7`.

**Trouver le bon client automatiquement** : `python scripts/nomadia.py snippet --detect /chemin/du/projet`
(ou `--lang java --out mon-dossier` pour le copier). Un agent IA connecté au serveur MCP utilise l'outil
`nomadia_code_snippet`.

**Autre langage** (Rust, Swift, Dart…) : générer un client depuis `reference/openapi-v1.json`
(par exemple avec openapi-generator), puis reproduire le contrat ci-dessus.

> La planification peut prendre jusqu'à ~45 s sur les gros plans : dans une application web, l'appeler en tâche de
> fond, jamais dans la requête HTTP de l'utilisateur.
