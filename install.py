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
import time
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKILL = ROOT / "skill"


# Un fichier de test prend quelques secondes ; 4 minutes laissent de la marge aux machines lentes (macOS en CI)
TEST_TIMEOUT_S = 240


def check():
    ok = True
    # Tous les fichiers de test, découverts automatiquement : un nouveau test ne peut pas être oublié
    for test in sorted(p.name for p in (SKILL / "scripts").glob("test_*.py")):
        t0 = time.monotonic()
        try:  # une limite par fichier : un test bloqué devient un échec qui le nomme, pas une CI annulée sans trace
            p = subprocess.run([sys.executable, "-I", str(SKILL / "scripts" / test)], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                               env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=TEST_TIMEOUT_S)
        except subprocess.TimeoutExpired as e:
            out = (e.stdout or b"").decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
            err = (e.stderr or b"").decode("utf-8", "replace") if isinstance(e.stderr, bytes) else (e.stderr or "")
            p = subprocess.CompletedProcess(e.cmd, 124, out, err + f"\nBLOQUÉ : plus de {TEST_TIMEOUT_S} s")
        tail = (p.stdout.strip().splitlines() or ["(aucune sortie)"])[-1] if p.returncode != 124 else f"BLOQUÉ (> {TEST_TIMEOUT_S} s)"
        print(f"{'OK  ' if p.returncode == 0 else 'ÉCHEC'} {test} — {tail} [{time.monotonic() - t0:.0f} s]", flush=True)
        if p.returncode != 0:  # détail de l'échec : les dernières lignes utiles
            detail = (p.stdout + "\n" + p.stderr).strip().splitlines()[-25:]
            print("\n".join("      " + line for line in detail))
        ok &= p.returncode == 0
    p = subprocess.run([sys.executable, "-I", str(SKILL / "scripts" / "doctor.py"), str(SKILL / "examples" / "01_minimal.json")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(f"{'OK  ' if p.returncode == 0 else 'ÉCHEC'} doctor.py sur l'exemple minimal")
    ok &= p.returncode == 0
    import tempfile  # parcours complet `nomadia essai --demo` : local, sans clé ni réseau
    with tempfile.TemporaryDirectory() as tmp:
        env = {k: v for k, v in os.environ.items() if not k.startswith("NOMADIA_")}
        env["PYTHONIOENCODING"] = "utf-8"
        cmd = [sys.executable, "-I", str(SKILL / "scripts" / "nomadia.py"), "essai", str(Path(tmp) / "essai")]
        subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
        p = subprocess.run(cmd + ["--demo"], capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
        good = p.returncode == 0 and (Path(tmp) / "essai" / "plan.html").exists()
        print(f"{'OK  ' if good else 'ÉCHEC'} nomadia essai --demo (CSV d'adresses -> carte, simulateur local)")
        if not good:
            print("\n".join("      " + line for line in (p.stdout + "\n" + p.stderr).strip().splitlines()[-15:]))
    return ok and good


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
    print(f"→ Sans agent : python {dest / 'scripts' / 'nomadia.py'} essai ./mon-essai   (ton fichier d'adresses -> ton plan sur une carte)")
    print("→ Clé API (environnement de test) : https://scheduler-api-test.nomadia-app.com/dashboard/cles-api")


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    main()
