#!/usr/bin/env python3
"""
nomadia — point d'entrée unique du skill (Python 3, stdlib uniquement).

    python scripts/nomadia.py essai mon-essai       # TON fichier d'adresses -> ton plan sur une carte (parcours complet)
    python scripts/nomadia.py demo                  # un premier plan en 10 secondes : sans clé, sans réseau
    python scripts/nomadia.py init mon-projet       # dossier de départ : jobs.csv, resources.csv, .env.example
    python scripts/nomadia.py convert jobs.csv resources.csv -o payload.json   # CSV -> payload
    python scripts/nomadia.py doctor payload.json   # valide + recommande (gratuit)
    python scripts/nomadia.py run payload.json      # dry run ; --yes pour l'appel réel (compte TEST)
    python scripts/nomadia.py sandbox               # sandbox locale (simulateur) sur 127.0.0.1:8787
    python scripts/nomadia.py scan /depot/client    # mode intégration : scanner un dépôt client
    python scripts/nomadia.py adapter ...           # mode intégration : générer l'adaptateur
    python scripts/nomadia.py map p.json p.response.json -o plan.html   # carte du plan
    python scripts/nomadia.py mcp --self-test       # serveur MCP pour Claude, Cursor, VS Code…
    python scripts/nomadia.py snippet --detect .    # le client dans le langage de ton projet (Java, C#, PHP, Go…)
    python scripts/nomadia.py fit                   # API v1 ou offre complète ? (2 minutes)
    python scripts/nomadia.py estimate /depot       # ESN : fourchette d'effort pour un devis
    python scripts/nomadia.py report journal.jsonl  # rapport d'essai shadow d'une page
    autres : validate · recommend · migrate · split · compare · loadtest · match · openapi · watch

`nomadia.py COMMANDE --help` affiche l'aide de la commande. Les anciens scripts restent utilisables seuls.
"""
import os
import subprocess
import sys
import threading
import json
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
COMMANDS = {  # commande -> (script, description)
    "essai": ("essai.py", "DOSSIER : tes CSV (adresses) -> géocodage -> plan -> carte, en une commande (--demo sans clé)"),
    "convert": ("csv_to_payload.py", "jobs.csv resources.csv -o payload.json (géocode les adresses ; --template DOSSIER)"),
    "doctor": ("doctor.py", "valide un payload puis recommande des améliorations (gratuit)"),
    "validate": ("validate_payload.py", "validation seule du payload (gratuit)"),
    "recommend": ("recommend_improvements.py", "recommandations seules (payload ou réponse)"),
    "run": ("run.py", "dry run puis appel réel (--yes), enregistre et analyse la réponse"),
    "migrate": ("migrate_payload.py", "ancien schéma -> API v1"),
    "sandbox": ("sandbox_server.py", "sandbox locale : simulateur de l'API (pas le moteur Nomadia)"),
    "scan": ("scan_codebase.py", "mode intégration : scanner un dépôt client (lecture seule)"),
    "adapter": ("generate_adapter.py", "mode intégration : générer l'adaptateur (off/shadow/on)"),
    "map": ("plan_map.py", "carte HTML du plan : payload + réponse (ou --demo)"),
    "mcp": ("mcp_server.py", "serveur MCP pour agents IA (stdio) ; --self-test pour vérifier"),
    "live": ("live_check.py", "test réel sur l'environnement de test (clé NOMADIA_TEST_API_KEY)"),
    "kpi": ("kpi.py", "indicateurs clés d'un ou plusieurs plans (planifiés, durée, trajet, km, shifts, moyennes) pour comparer"),
    "adoption": ("adoption_report.py", "pilote : rapport d'usage (vues, clones, retours pilote) via gh, sans pistage"),
    "fit": ("fit_check.py", "test d'adéquation en 2 min : API v1 ou offre complète ?"),
    "estimate": ("estimate_integration.py", "ESN : fourchette d'effort d'intégration à partir du dépôt client"),
    "report": ("shadow_report.py", "rapport d'une page sur le journal du mode shadow (--md)"),
    "split": ("split_batches.py", "découper un payload > 50 ressources / 2 000 jobs en lots"),
    "update": ("check_updates.py", "le skill est-il à jour ? la doc publique a-t-elle changé depuis cette version ?"),
    "watch": ("doc_watch.py", "comparer l'OpenAPI officiel de la doc au skill (réseau requis)"),
    "compare": ("compare_scenarios.py", "comparer deux configurations"),
    "loadtest": ("generate_load_test.py", "générer un payload de charge"),
    "match": ("match_data_model.py", "rapprocher des champs client du vocabulaire Nomadia"),
    "openapi": ("build_openapi.py", "régénérer l'OpenAPI et la collection Postman"),
}


def usage():
    print(__doc__)
    print("Commandes :")
    for k, (_, d) in COMMANDS.items():
        print(f"  {k:<10} {d}")
    print("  demo       premier plan sans clé ni réseau (sandbox en mémoire)")
    print("  init       dossier de départ (CSV modèles + .env.example)")
    print("  snippet    client dans TON langage : --lang java|csharp|php|go|ruby|typescript|… ou --detect /depot")


def demo():
    sys.path.insert(0, HERE)
    os.environ["SANDBOX_QUIET"] = "1"
    import sandbox_server
    srv = sandbox_server.make_server(0, credits=100)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}/api/v1/schedule"
    with open(os.path.join(SKILL, "examples", "11_scenario_complexe.json"), encoding="utf-8") as f:
        payload = json.load(f)
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"x-api-key": "demo", "Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        d = json.loads(r.read())
    srv.shutdown()
    s = d["summary"]
    print("DÉMO — sandbox locale (SIMULATEUR : ce n'est pas le moteur Nomadia, plan non représentatif)\n")
    print(f"  jobs planifiés : {s['jobs_allocated']}/{s['jobs_submitted']}   ressources utilisées : {s['resources_used']}")
    import validate_payload as vp
    secs = lambda v: v if isinstance(v, (int, float)) else (vp.iso_duration_to_seconds(v) or 0)  # noqa: E731
    print(f"  travail : {secs(s['work_time']) // 60:.0f} min   trajet : {secs(s['travel_time']) // 60:.0f} min   "
          f"distance : {s['distance_in_metres'] / 1000:.1f} km")
    for r in d["routes"]:
        if r["summary"]["jobs"]:
            visits = [x["job_id"] for x in r["steps"] if x["type"] == "visit"]
            print(f"  {r['resource_id']:<10} → {' → '.join(visits)}")
    for u in d["unallocated_job_reasons"]:
        print(f"  non planifié : {u['job_id']} ({u['unallocated_reason']})")
    print(f"\n  crédits simulés consommés : {d['usage']['credits_consumed']}")
    print("\nSuite : `nomadia.py essai mon-essai` : ton fichier d'adresses → ton plan sur une carte.")
    print("Premier vrai appel : clé de ton compte TEST (jamais la production) dans NOMADIA_TEST_API_KEY.")


def snippet(args):
    import shutil
    sys.path.insert(0, HERE)
    import languages as L
    lang, out = None, None
    it = iter(args)
    for a in it:
        if a == "--lang":
            lang = L.normalize(next(it, None))
        elif a == "--detect":
            import scan_codebase
            d = next(it, ".")
            lang = L.recommend_for_report(scan_codebase.scan(d))
            print(f"Langage détecté dans {d} : {lang or 'aucun langage pris en charge'}\n")
        elif a == "--out":
            out = next(it, None)
        elif a in ("-h", "--help"):
            lang = None
            break
    if not lang:
        print("Clients disponibles (même contrat, vérifiés en CI contre la sandbox) :\n")
        for k in L.LANGS:
            print("  " + L.describe(k).replace("\n", "\n  ") + "\n")
        print("Usage : nomadia.py snippet --lang java [--out DOSSIER]   |   nomadia.py snippet --detect /depot/client")
        asked_help = bool({"-h", "--help"} & set(args))
        return 0 if (not args or asked_help) else 1
    print(L.describe(lang))
    if out:
        os.makedirs(out, exist_ok=True)
        for p in L.snippet_paths(lang):
            shutil.copy(p, os.path.join(out, os.path.basename(p)))
        print(f"\nCopié dans {out} : {', '.join(os.path.basename(p) for p in L.snippet_paths(lang))}")
    print("\nClé : NOMADIA_TEST_API_KEY (portail de test : https://scheduler-api-test.nomadia-app.com/dashboard/cles-api).")
    return 0


def init(target):
    os.makedirs(target, exist_ok=True)
    subprocess.run([sys.executable, os.path.join(HERE, "csv_to_payload.py"), "--template", target], check=True)
    env = os.path.join(target, ".env.example")
    if not os.path.exists(env):
        with open(env, "w", encoding="utf-8") as f:
            f.write("# Copie en .env (jamais versionné). Clé du compte TEST uniquement.\nNOMADIA_TEST_API_KEY=\n"
                    "# Sandbox locale (sans clé) : NOMADIA_BASE_URL=http://127.0.0.1:8787/api\n")
    print(f"\nProjet créé : {target}\n  0. Le plus court : nomadia.py essai {target}   (tout le parcours, carte comprise)\n"
          f"  1. Remplis jobs.csv et resources.csv avec tes données (adresses postales ou latitude/longitude)\n"
          f"  2. nomadia.py convert {target}/jobs.csv {target}/resources.csv -o {target}/payload.json\n  3. nomadia.py doctor {target}/payload.json\n"
          f"  4. nomadia.py run {target}/payload.json     (dry run ; --yes pour l'appel réel)")


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help", "help"):
        usage()
        return 0
    cmd, rest = sys.argv[1], sys.argv[2:]
    if cmd in ("demo", "init") and {"-h", "--help"} & set(rest):
        print({"demo": "nomadia demo : plan de démonstration sur la sandbox locale (simulateur, sans clé ni réseau).",
               "init": "nomadia init [DOSSIER] : crée un dossier de départ (modèles CSV, .env.example, étapes suivantes)."}[cmd])
        return 0
    if cmd == "demo":
        demo()
        return 0
    if cmd == "snippet":
        return snippet(rest)
    if cmd == "init":
        init(rest[0] if rest else "mon-projet-nomadia")
        return 0
    if cmd not in COMMANDS:
        print(f"[ERROR] commande inconnue : {cmd}\n")
        usage()
        return 2
    # Via _cli.py : un chemin faux ou un JSON cassé donne un message clair, pas une trace Python
    return subprocess.call([sys.executable, os.path.join(HERE, "_cli.py"), os.path.join(HERE, COMMANDS[cmd][0]), *rest])


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    sys.exit(main())
