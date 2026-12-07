#!/usr/bin/env python3
"""
Installe le skill Nomadia pour ton agent IA — une commande, Windows / macOS / Linux, sans dépendance.

    python install.py                 # Claude Code : ~/.claude/skills/nomadia
    python install.py --target DIR    # autre agent : copie skill/ dans DIR/nomadia
    python install.py --check         # vérifie que tout fonctionne (tests + exemples), sans rien installer

Relance l'agent après l'installation : un skill n'est visible qu'au démarrage suivant.
"""
import argparse
import shutil
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKILL = ROOT / "skill"


def check():
    ok = True
    for test in ("test_validate_payload.py", "test_interview_state.py", "test_match_data_model.py", "test_tools.py", "test_integration_mode.py", "test_openapi.py", "test_esn_tools.py", "test_doc_watch.py", "test_mcp_server.py", "test_plan_map.py", "test_languages.py", "test_snippets.py", "test_adoption_report.py"):
        p = subprocess.run([sys.executable, "-I", str(SKILL / "scripts" / test)], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        tail = (p.stdout.strip().splitlines() or ["(aucune sortie)"])[-1]
        print(f"{'OK  ' if p.returncode == 0 else 'ÉCHEC'} {test} — {tail}")
        if p.returncode != 0:  # détail de l'échec : les dernières lignes utiles
            detail = (p.stdout + "\n" + p.stderr).strip().splitlines()[-25:]
            print("\n".join("      " + line for line in detail))
        ok &= p.returncode == 0
    p = subprocess.run([sys.executable, "-I", str(SKILL / "scripts" / "doctor.py"), str(SKILL / "examples" / "01_minimal.json")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(f"{'OK  ' if p.returncode == 0 else 'ÉCHEC'} doctor.py sur l'exemple minimal")
    return ok and p.returncode == 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target", help="dossier de skills de l'agent (défaut : ~/.claude/skills)")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()

    if a.check:
        sys.exit(0 if check() else 1)
    if not SKILL.is_dir():
        print("[ERROR] dossier skill/ introuvable : lance install.py depuis la racine du repo.")
        sys.exit(1)

    dest = (Path(a.target).expanduser() if a.target else Path.home() / ".claude" / "skills") / "nomadia"
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(SKILL, dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".interview_state"))
    print(f"✅ Skill installé dans {dest}")
    print("→ Relance ton agent (Claude Code, Cursor…), puis dis-lui par exemple :")
    print('   « Utilise le skill nomadia : j\'ai un fichier d\'interventions, planifie mes tournées. »')
    print(f"→ Sans agent : python {dest / 'scripts' / 'csv_to_payload.py'} --template ./mon-projet")
    print("→ Clé API (environnement de test) : https://scheduler-api-test.nomadia-app.com/dashboard/cles-api")


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    main()
