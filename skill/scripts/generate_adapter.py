#!/usr/bin/env python3
"""
Générateur d'adaptateur Nomadia — étape 2 du MODE INTÉGRATION (stdlib uniquement).

Crée UN NOUVEAU dossier `nomadia_integration/` dans le dépôt du client (Python) ou un fichier
`nomadia_integration.js` (Node). Ne modifie, ne supprime, n'écrase RIEN d'existant : si la cible existe
déjà, le script s'arrête (sauf --force, qui ne remplace que les fichiers qu'il a lui-même générés).

Contenu généré (Python) : mapper (données client -> payload v1, piloté par mapping.json), client HTTP,
point d'entrée schedule() avec modes off / shadow / on et REPLI automatique, hooks adapters.py à adapter,
validateur gratuit, sandbox locale, suite de tests, README. Compte TEST par défaut : la clé de production
n'est jamais lue sans confirmation explicite.

Usage :
    python3 generate_adapter.py --mapping nomadia_mapping.json --out /depot/client/nomadia_integration
    python3 generate_adapter.py --mapping m.json --out /depot/client/nomadia_integration --lang node
    options : --sample sample_data.json   données réelles au format client {"jobs":[...],"resources":[...]}
              --allow-draft               accepte un mapping encore marqué "A CONFIRMER" (déconseillé)
              --force                     régénère dans un dossier déjà généré
"""
import argparse
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TPL = os.path.join(os.path.dirname(HERE), "templates")
MARK = ".nomadia-generated"
REQUIRED = {"job": ("id", "duration", "duration_unit", "earliest_start", "latest_start", "latitude", "longitude"),
            "resource": ("id", "shift_start", "shift_end")}


def unresolved(m):
    out = []
    for k, v in m.items():
        if k.startswith("_"):
            continue
        if isinstance(v, dict):
            out += [f"{k}.{kk}" for kk, vv in v.items() if isinstance(vv, str) and "CONFIRMER" in vv]
        elif isinstance(v, str) and "CONFIRMER" in v:
            out.append(k)
    return out


def check_mapping(m, allow_draft):
    errs = []
    for ent, keys in REQUIRED.items():
        if ent not in m:
            errs.append(f"mapping : section '{ent}' absente")
            continue
        errs += [f"mapping : {ent}.{k} manquant" for k in keys if not m[ent].get(k)]
    todo = unresolved(m)
    if todo and not allow_draft:
        errs.append("champs encore à confirmer avec le client : " + ", ".join(todo))
    return errs


def gen_python(out, m, sample, force):
    if os.path.exists(out):
        if not os.path.exists(os.path.join(out, MARK)):
            sys.exit(f"[ERROR] {out} existe déjà et n'a pas été généré par cet outil : je ne touche à rien.")
        if not force:
            sys.exit(f"[ERROR] {out} déjà généré — ajoute --force pour régénérer (tes modifs de adapters.py seraient perdues).")
    os.makedirs(os.path.join(out, "sandbox"), exist_ok=True)
    src = os.path.join(TPL, "integration-python")
    for fn in ("__init__.py", "mapper.py", "client.py", "integration.py", "adapters.py", "README.md", "test_integration.py"):
        if fn == "adapters.py" and os.path.exists(os.path.join(out, fn)) and force:
            continue  # ne jamais écraser les adaptations faites à la main
        shutil.copy(os.path.join(src, fn), os.path.join(out, fn))
    shutil.copy(os.path.join(HERE, "validate_payload.py"), os.path.join(out, "_validate.py"))
    shutil.copy(os.path.join(HERE, "validate_payload.py"), os.path.join(out, "sandbox", "validate_payload.py"))
    shutil.copy(os.path.join(HERE, "sandbox_server.py"), os.path.join(out, "sandbox", "sandbox_server.py"))
    with open(os.path.join(out, "mapping.json"), "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=2)
    if sample:
        shutil.copy(sample, os.path.join(out, "sample_data.json"))
    with open(os.path.join(out, MARK), "w", encoding="utf-8") as f:
        f.write("généré par generate_adapter.py\n")


def gen_node(out, m, sample, force):
    if os.path.exists(out) and not force:
        sys.exit(f"[ERROR] {out} existe déjà — ajoute --force pour le régénérer.")
    d = os.path.dirname(os.path.abspath(out)) or "."
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(TPL, "integration-node", "nomadia_integration.js"), encoding="utf-8") as f:
        code = f.read()
    code = code.replace("/*__MAPPING__*/null", json.dumps(m, ensure_ascii=False, indent=2))
    with open(out, "w", encoding="utf-8") as f:
        f.write(code)
    base = os.path.splitext(out)[0]
    shutil.copy(os.path.join(TPL, "integration-node", "nomadia_integration.test.js"), base + ".test.js")
    shutil.copy(os.path.join(HERE, "sandbox_server.py"), os.path.join(d, "nomadia_sandbox_server.py"))
    shutil.copy(os.path.join(HERE, "validate_payload.py"), os.path.join(d, "validate_payload.py"))


def main():
    ap = argparse.ArgumentParser(description="Génère l'adaptateur Nomadia dans le dépôt du client.")
    ap.add_argument("--mapping", required=True)
    ap.add_argument("--out", required=True, help="dossier (python) ou fichier .js (node) à créer")
    ap.add_argument("--lang", choices=("python", "node"), default="python")
    ap.add_argument("--sample")
    ap.add_argument("--allow-draft", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    with open(a.mapping, encoding="utf-8") as f:
        m = json.load(f)
    errs = check_mapping(m, a.allow_draft)
    if errs:
        print("[ERROR] mapping incomplet — rien n'a été généré :")
        for e in errs:
            print("  -", e)
        sys.exit(1)
    (gen_python if a.lang == "python" else gen_node)(a.out, m, a.sample, a.force)
    pkg = os.path.basename(a.out.rstrip("/\\"))
    print(f"Adaptateur généré : {a.out}   (rien d'existant n'a été modifié)\n")
    if a.lang == "python":
        print(f"1. Tests (sandbox locale, sans clé) :  python -m unittest {pkg}.test_integration -v   (depuis le dossier parent)")
        print(f"2. Adapter {pkg}/adapters.py (2 fonctions), puis remplacer l'appel de planification par :")
        print(f"     from {pkg} import schedule\n     resultat = schedule(jobs, resources, legacy=lambda: ancien_planificateur(jobs, resources))")
    else:
        print(f"1. Tests : node --test {os.path.splitext(a.out)[0]}.test.js")
        print("2. Remplacer l'appel : const r = await schedule(jobs, resources, { legacy: () => ancienPlanificateur(jobs, resources) })")
    print("3. NOMADIA_MODE=shadow + NOMADIA_TEST_API_KEY (compte TEST) ; jamais la clé de production.")


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    main()
