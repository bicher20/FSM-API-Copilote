#!/usr/bin/env python3
"""Tests des clients par langage contre la sandbox locale : même payload, même sortie attendue.

Pour chaque langage dont l'outil est installé : un payload valide doit donner « OK — jobs planifiés : 2/2 »,
un payload avec un champ inconnu « ERREUR — HTTP 400 code=invalid_request », et sans clé « code=no_key ».
Langage absent de la machine : ignoré (SKIP), sauf si NOMADIA_REQUIRE_ALL_CLIENTS=1 (CI dédiée).

    python3 test_snippets.py                    # contre la sandbox locale (gratuit)
    python3 test_snippets.py --live             # contre l'API RÉELLE (environnement de test, NOMADIA_TEST_API_KEY) :
                                                # ~7 crédits par langage ; les erreurs ne coûtent rien
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading

for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
    getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
SNIP = os.path.join(os.path.dirname(HERE), "snippets")
sys.path.insert(0, HERE)
os.environ["SANDBOX_QUIET"] = "1"
import sandbox_server  # noqa: E402

WIN = os.name == "nt"


def _has_requests():
    try:
        import requests  # noqa: F401
        return True
    except ImportError:
        return False


def node_ts():
    """Commande Node capable d'exécuter du TypeScript (strip-types), ou None."""
    node = shutil.which("node")
    if not node:
        return None
    major = int(subprocess.run([node, "-p", "process.versions.node.split('.')[0]"], capture_output=True, text=True,
                               encoding="utf-8").stdout.strip() or 0)
    if major >= 23:
        return [node]
    if major >= 22:
        return [node, "--experimental-strip-types", "--no-warnings"]
    return None


def go_binary(tmp):
    """`go run` remplace le code de sortie du programme : on compile d'abord."""
    go = shutil.which("go")
    if not go:
        return None
    exe = os.path.join(tmp, "nomadia_go" + (".exe" if WIN else ""))
    p = subprocess.run([go, "build", "-o", exe, os.path.join(SNIP, "go", "nomadia.go")], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return [exe] if p.returncode == 0 else None


def clients(tmp):
    """nom -> (outil requis, commande à préfixer devant le fichier payload)."""
    py = [sys.executable, os.path.join(SNIP, "client.py")] if _has_requests() else None
    ts = node_ts()
    return {
        "python": ("python+requests", py),
        "javascript": ("node", [shutil.which("node"), os.path.join(SNIP, "client.js")] if shutil.which("node") else None),
        "typescript": ("node>=22", ts + [os.path.join(SNIP, "typescript", "nomadia.ts")] if ts else None),
        "java": ("java", [shutil.which("java"), os.path.join(SNIP, "java", "NomadiaClient.java")] if shutil.which("java") else None),
        "go": ("go", go_binary(tmp)),
        "php": ("php", [shutil.which("php"), os.path.join(SNIP, "php", "nomadia.php")] if shutil.which("php") else None),
        "ruby": ("ruby", [shutil.which("ruby"), os.path.join(SNIP, "ruby", "nomadia.rb")] if shutil.which("ruby") else None),
        "csharp": ("dotnet", [shutil.which("dotnet"), "run", "--project", os.path.join(SNIP, "csharp"), "--"]
                   if shutil.which("dotnet") else None),
        "shell": ("bash+curl", [shutil.which("bash"), os.path.join(SNIP, "shell", "nomadia.sh")]
                  if shutil.which("bash") and shutil.which("curl") and not WIN else None),
        "powershell": ("pwsh", [shutil.which("pwsh"), "-NoProfile", "-File", os.path.join(SNIP, "powershell", "nomadia.ps1")]
                       if shutil.which("pwsh") else None),
    }


def run(cmd, payload_file, env):
    p = subprocess.run(cmd + [payload_file], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env=env, timeout=600)
    return p.returncode, (p.stdout + p.stderr).strip()


TEST_URL = "https://scheduler-api-test.nomadia-app.com/api"


def main():
    live = "--live" in sys.argv
    srv = None
    if live:
        key = os.environ.get("NOMADIA_TEST_API_KEY")
        if not key:
            print("NOMADIA_TEST_API_KEY absente : test réel des clients non lancé.")
            sys.exit(2)
        base = os.environ.get("NOMADIA_BASE_URL") or TEST_URL
    else:
        key = "sandbox"
        srv = sandbox_server.make_server(0, credits=10 ** 6)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}/api"
    tmp = tempfile.mkdtemp()
    good = os.path.join(tmp, "ok.json")
    bad = os.path.join(tmp, "bad.json")
    with open(os.path.join(os.path.dirname(HERE), "examples", "01_minimal.json"), encoding="utf-8") as f:
        payload = json.load(f)
    with open(good, "w", encoding="utf-8") as f:
        json.dump(payload, f)
    with open(bad, "w", encoding="utf-8") as f:
        json.dump(dict(payload, champ_inconnu=1), f)
    env = {**{k: v for k, v in os.environ.items() if not k.startswith("NOMADIA_")},
           "NOMADIA_BASE_URL": base, "NOMADIA_TEST_API_KEY": key, "PYTHONIOENCODING": "utf-8",
           "DOTNET_CLI_TELEMETRY_OPTOUT": "1", "DOTNET_NOLOGO": "1"}
    env_nokey = {k: v for k, v in env.items() if k != "NOMADIA_TEST_API_KEY"}
    require_all = os.environ.get("NOMADIA_REQUIRE_ALL_CLIENTS") == "1"
    failures, tested, skipped = [], [], []
    for name, (tool, cmd) in clients(tmp).items():
        if not cmd:
            skipped.append(f"{name} ({tool})")
            if require_all:
                failures.append(f"{name} : outil {tool} absent")
            continue
        rc, out = run(cmd, good, env)
        if rc != 0 or "OK — jobs planifiés : 2/2" not in out:
            failures.append(f"{name} payload valide : rc={rc} {out[-400:]}")
            continue
        rc, out = run(cmd, bad, env)
        if rc != 1 or "HTTP 400 code=invalid_request" not in out:
            failures.append(f"{name} champ inconnu : rc={rc} {out[-400:]}")
            continue
        rc, out = run(cmd, good, env_nokey)
        if rc != 2 or "no_key" not in out:
            failures.append(f"{name} sans clé : rc={rc} {out[-400:]}")
            continue
        tested.append(name)
    if srv:
        srv.shutdown()
    shutil.rmtree(tmp, ignore_errors=True)
    for f in failures:
        print("[FAIL]", f)
    where = f"API réelle ({base})" if live else "sandbox locale"
    summary = f"clients vérifiés sur {where} : {', '.join(tested) or 'aucun'}" + (f" ; ignorés (outil absent) : {', '.join(skipped)}" if skipped else "")
    print(summary)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
