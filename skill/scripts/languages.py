#!/usr/bin/env python3
"""
Registre des langages de programmation : quel client donner, comment le lancer, comment l'intégrer dans
l'écosystème du développeur. Utilisé par `nomadia.py snippet`, scan_codebase, estimate_integration et le
serveur MCP — pour que le skill réponde dans le langage du client, jamais dans un autre.

Chaque client (skill/snippets/) a le même contrat : schedule, geocode, erreurs par `code`, une seule nouvelle
tentative sur 502/504, `scheduleOrFallback` (repli sur l'ancienne logique), environnement de TEST par défaut,
clé dans NOMADIA_TEST_API_KEY. Tous sont vérifiés en CI contre la sandbox (test_snippets.py).
"""
import os

SNIP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "snippets")

LANGS = {
    "python": {
        "label": "Python", "files": ["client.py"], "run": "python client.py payload.json",
        "deps": "requests (pip install requests)", "adapter": "python",
        "ecosystem": "Django / FastAPI / Flask : appeler le client dans un service ou une tâche (Celery, RQ) — la "
                     "planification peut prendre jusqu'à ~45 s, ne pas la faire dans la requête HTTP de l'utilisateur.",
    },
    "javascript": {
        "label": "JavaScript (Node.js)", "files": ["client.js"], "run": "node client.js payload.json",
        "deps": "aucune (fetch natif, Node 18+)", "adapter": "node",
        "ecosystem": "Express / NestJS : un service injecté ; lancer la planification dans une file (BullMQ) plutôt que "
                     "dans la requête HTTP.",
    },
    "typescript": {
        "label": "TypeScript", "files": ["typescript/nomadia.ts"],
        "run": "node --experimental-strip-types typescript/nomadia.ts payload.json   (Node ≥ 23 : node typescript/nomadia.ts …)",
        "deps": "aucune (types du payload et de la réponse inclus)", "adapter": "node",
        "ecosystem": "NestJS / Next.js (route serveur uniquement : la clé ne doit jamais aller dans le navigateur) / Deno / "
                     "Bun. Les interfaces Payload et Plan donnent l'autocomplétion sur tout le schéma.",
    },
    "java": {
        "label": "Java", "files": ["java/NomadiaClient.java"], "run": "java java/NomadiaClient.java payload.json",
        "deps": "aucune (java.net.http, Java 11+) ; JSON brut : brancher Jackson ou Gson", "adapter": None,
        "ecosystem": "Spring Boot : déclarer NomadiaClient en @Bean, appeler depuis un @Service avec @Async ; la clé "
                     "dans application.yml via ${NOMADIA_TEST_API_KEY}. Kotlin : le même client s'utilise tel quel.",
    },
    "csharp": {
        "label": "C# / .NET", "files": ["csharp/NomadiaClient.cs", "csharp/Nomadia.csproj"],
        "run": "dotnet run --project csharp -- payload.json",
        "deps": "aucune (HttpClient + System.Text.Json, .NET 8+)", "adapter": None,
        "ecosystem": "ASP.NET Core : services.AddSingleton<NomadiaClient>() ; planifier dans un BackgroundService ou "
                     "Hangfire ; la clé via la configuration (variables d'environnement, Key Vault).",
    },
    "php": {
        "label": "PHP", "files": ["php/nomadia.php"], "run": "php php/nomadia.php payload.json",
        "deps": "aucune (PHP 7.4+, flux HTTP natifs)", "adapter": None,
        "ecosystem": "Laravel : NomadiaClient en singleton dans un ServiceProvider, appel dans un Job en file d'attente ; "
                     "Symfony : service + Messenger. Clé dans .env (jamais versionné).",
    },
    "go": {
        "label": "Go", "files": ["go/nomadia.go"], "run": "go run go/nomadia.go payload.json",
        "deps": "aucune (bibliothèque standard)", "adapter": None,
        "ecosystem": "Renommer le package (main -> nomadia) pour l'importer ; appeler Schedule depuis une goroutine avec "
                     "un context à délai ; ScheduleOrFallback est générique.",
    },
    "ruby": {
        "label": "Ruby", "files": ["ruby/nomadia.rb"], "run": "ruby ruby/nomadia.rb payload.json",
        "deps": "aucune (net/http + json)", "adapter": None,
        "ecosystem": "Rails : app/services/nomadia/client.rb, appel dans un ActiveJob (Sidekiq) ; clé via credentials "
                     "ou ENV.",
    },
    "shell": {
        "label": "Shell (bash + curl)", "files": ["shell/nomadia.sh"], "run": "./shell/nomadia.sh payload.json",
        "deps": "curl (jq facultatif)", "adapter": None,
        "ecosystem": "Scripts d'exploitation, cron, CI ; la réponse complète est écrite dans payload.response.json.",
    },
    "powershell": {
        "label": "PowerShell 7", "files": ["powershell/nomadia.ps1"], "run": "pwsh powershell/nomadia.ps1 payload.json",
        "deps": "aucune", "adapter": None,
        "ecosystem": "Postes et serveurs Windows, tâches planifiées ; la réponse complète est écrite dans "
                     "payload.response.json.",
    },
}

ALIASES = {"py": "python", "js": "javascript", "node": "javascript", "nodejs": "javascript", "ts": "typescript",
           "kotlin": "java", "kt": "java", "scala": "java", "c#": "csharp", "cs": "csharp", "dotnet": "csharp",
           ".net": "csharp", "vb": "csharp", "golang": "go", "rb": "ruby", "bash": "shell", "sh": "shell",
           "curl": "shell", "ps1": "powershell", "pwsh": "powershell", "sql": None}


def normalize(name):
    """Nom libre (ou langage détecté par scan_codebase) -> clé de LANGS, ou None."""
    if not name:
        return None
    n = str(name).strip().lower()
    if n in LANGS:
        return n
    return ALIASES.get(n)


def snippet_paths(lang):
    return [os.path.join(SNIP, f) for f in LANGS[lang]["files"]]


def describe(lang):
    d = LANGS[lang]
    gen = (f"oui (`nomadia.py adapter --lang {d['adapter']}` : modes off/shadow/on générés)" if d["adapter"]
           else "non — partir du client ci-dessus et de son `scheduleOrFallback`")
    return (f"{d['label']}\n  fichiers   : {', '.join('skill/snippets/' + f for f in d['files'])}\n"
            f"  lancer     : {d['run']}   (depuis skill/snippets/)\n  dépendances: {d['deps']}\n"
            f"  adaptateur généré : {gen}\n  intégration : {d['ecosystem']}")


def recommend_for_report(report):
    """À partir d'un rapport scan_codebase : langage principal -> clé de LANGS (ou None)."""
    langs = report.get("languages") or {}
    for name, _n in sorted(langs.items(), key=lambda x: -x[1]):
        k = normalize(name)
        if k:
            return k
    return None
