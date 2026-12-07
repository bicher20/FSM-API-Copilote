#!/usr/bin/env python3
"""
Rapport d'adoption du pilote, sans aucun pistage : seulement ce que GitHub montre déjà au propriétaire du dépôt.

Sources (via le CLI `gh`, s'il est installé et connecté) :
  - vues et clones sur 14 jours  (/traffic/views, /traffic/clones — accès admin ou push requis) ;
  - étoiles et forks ;
  - issues « retour pilote » ouvertes et fermées (étiquette retour-pilote ou titre « Retour pilote : »),
    avec les indicateurs lus dans leur corps (formulaire .github/ISSUE_TEMPLATE/retour-pilote.yml).
    Les 100 issues les plus récentes sont lues.

Rien n'est envoyé nulle part : le script ne fait que des lectures (GET) et écrit un rapport Markdown local.
Les chaînes qui ressemblent à une clé API sont masquées dans le rapport, par précaution.

Usage :
    python3 adoption_report.py                         # rapport dans la console
    python3 adoption_report.py --md rapport.md         # + fichier Markdown
    python3 adoption_report.py --repo owner/depot
Code de sortie : 0 = rapport produit, 2 = `gh` introuvable (rien n'a pu être mesuré).
"""
import argparse
import json
import re
import shutil
import statistics
import subprocess
import sys

DEFAULT_REPO = "bicher20/FSM-API-Copilote"
LABEL = "retour-pilote"

# Libellés exacts du formulaire retour-pilote.yml -> clé interne. Un test vérifie qu'ils restent alignés.
FIELDS = {
    "Code prospect": "prospect",
    "Vous êtes": "role",
    "Jusqu'où êtes-vous allé ?": "mode",
    "Temps jusqu'au premier plan simulé (minutes)": "temps_simule",
    "Temps jusqu'au premier plan réel (minutes)": "temps_reel",
    "Temps par étape affiché par nomadia essai": "temps_etapes",
    "Étape de blocage": "etape_blocage",
    "Le blocage en détail": "blocage",
    "Crédits consommés": "credits",
    "Langage utilisé dans votre projet": "langage",
    "Votre outil de planification actuel": "outil",
    "Satisfaction": "satisfaction",
    "Votre décision aujourd'hui": "decision",
    "En une ou deux phrases, votre avis franc": "verbatim",
    "Confidentialité": "confidentialite",
}
ETAPES = {1: "lecture et géocodage", 2: "conversion", 3: "vérification", 4: "coût", 5: "calcul du plan", 6: "carte"}


# --- Appels gh (lecture seule) -----------------------------------------------------------------------------

def run_gh(args):
    """Lance `gh` et renvoie (code, stdout, stderr). Remplaçable dans les tests."""
    p = subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout, p.stderr


def gh_json(path, runner=run_gh):
    """GET sur l'API GitHub. Renvoie (données, None) ou (None, raison lisible)."""
    try:
        rc, out, err = runner(["api", "-X", "GET", path])
    except FileNotFoundError:
        return None, "gh introuvable"
    if rc != 0:
        msg = (err or out or "").strip()
        if re.search(r"HTTP 40[34]|push access|Resource not accessible|Must have admin", msg, re.I):
            return None, "droits insuffisants (accès admin ou push au dépôt requis)"
        if re.search(r"auth login|not logged|authentication|HTTP 401", msg, re.I):
            return None, "gh n'est pas connecté (gh auth login)"
        return None, "erreur gh : " + (msg.splitlines()[0][:160] if msg else f"code {rc}")
    try:
        return json.loads(out), None
    except json.JSONDecodeError:
        return None, "réponse illisible de gh"


def is_pilot(issue):
    """Étiquette retour-pilote, ou titre du formulaire (GitHub ignore l'étiquette si elle n'existe pas sur le dépôt)."""
    labels = {(lab.get("name") if isinstance(lab, dict) else lab) for lab in issue.get("labels") or []}
    return LABEL in labels or (issue.get("title") or "").lower().startswith("retour pilote")


def collect(repo, runner=run_gh):
    data = {"repo": repo, "errors": {}}
    for key, path in (("info", f"repos/{repo}"), ("views", f"repos/{repo}/traffic/views"),
                      ("clones", f"repos/{repo}/traffic/clones"),
                      ("issues", f"repos/{repo}/issues?state=all&per_page=100")):
        val, err = gh_json(path, runner)
        data[key] = val
        if err:
            data["errors"][key] = err
    if isinstance(data["issues"], list):
        data["issues_raw_count"] = len(data["issues"])
        data["issues"] = [i for i in data["issues"] if "pull_request" not in i and is_pilot(i)]
    return data


# --- Lecture du corps des issues -----------------------------------------------------------------------------

KEY_RE = re.compile(r"\b(?=[A-Za-z0-9_\-]*\d)(?=[A-Za-z0-9_\-]*[A-Za-z])[A-Za-z0-9_\-]{24,}\b")


def mask(text):
    """Masque ce qui ressemble à une clé (longue chaîne lettres + chiffres). Par précaution, pas par garantie."""
    return KEY_RE.sub("[masqué]", text or "")


def parse_body(body):
    """Corps d'une issue de formulaire GitHub -> {clé interne: texte ou None}."""
    out = {}
    for block in re.split(r"^### ", body or "", flags=re.M)[1:]:
        label, _, value = block.partition("\n")
        value = value.strip()
        key = FIELDS.get(label.strip())
        if key:
            out[key] = None if value in ("", "_No response_", "None") else value
    return out


def number(text):
    m = re.search(r"\d+(?:[.,]\d+)?", text or "")
    return float(m.group().replace(",", ".")) if m else None


def minutes(text):
    """« 25 », « 25 min », « 1 h 10 », « 1h30 », « 90 s » -> minutes."""
    if not text:
        return None
    t = text.lower().replace(",", ".")
    h = re.search(r"(\d+(?:\.\d+)?)\s*h(?:eure)?s?\s*(\d+)?", t)
    if h:
        return float(h.group(1)) * 60 + float(h.group(2) or 0)
    s = re.search(r"(\d+(?:\.\d+)?)\s*s(?:ec|econdes?)?\b", t)
    if s:
        return round(float(s.group(1)) / 60, 2)
    return number(t)


def step_times(text):
    """Lignes « 1 lecture et géocodage : 12 s » -> {1: 12.0} (secondes)."""
    res = {}
    for line in (text or "").splitlines():
        m = re.match(r"\s*(?:étape\s*)?([1-6])\b[^:\n]*[:=]\s*(\d+(?:[.,]\d+)?)\s*(ms|s|sec|secondes?|min|minutes?)?", line, re.I)
        if m:
            v = float(m.group(2).replace(",", "."))
            unit = (m.group(3) or "s").lower()
            res[int(m.group(1))] = v / 1000 if unit == "ms" else v * 60 if unit.startswith("min") else v
    return res


def indicators(issue):
    f = parse_body(issue.get("body"))
    blk = f.get("etape_blocage") or ""
    m = re.match(r"\s*(\d)\.", blk)
    sat = re.match(r"\s*([1-5])", f.get("satisfaction") or "")
    return {
        "number": issue.get("number"), "state": issue.get("state"), "created": (issue.get("created_at") or "")[:10],
        "prospect": mask(f.get("prospect") or "") or "?", "role": f.get("role"), "mode": f.get("mode"),
        "temps_simule": minutes(f.get("temps_simule")), "temps_reel": minutes(f.get("temps_reel")),
        "etapes": step_times(f.get("temps_etapes")),
        "etape_blocage": int(m.group(1)) if m else (None if not blk or blk.startswith("Aucun") else blk),
        "blocage_texte": mask(f.get("blocage") or ""), "credits": number(f.get("credits")),
        "langage": f.get("langage"), "outil": mask(f.get("outil") or ""),
        "satisfaction": int(sat.group(1)) if sat else None, "decision": f.get("decision"),
        "verbatim": mask(f.get("verbatim") or ""),
    }


# --- Rapport -----------------------------------------------------------------------------------------------

def med(values):
    v = [x for x in values if isinstance(x, (int, float))]
    return statistics.median(v) if v else None


def fmt(v, unit=""):
    if v is None:
        return "—"
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return f"{v}{unit}"


def cell(text, n=120):
    t = " ".join((text or "").split()).replace("|", "/")
    return (t[:n] + "…") if len(t) > n else (t or "—")


def traffic_section(name, payload, key, err):
    if err:
        return [f"- {name} : indisponible — {err}"]
    days = [d for d in (payload or {}).get(key, []) if d.get("count")]
    lines = [f"- {name} (14 jours) : **{payload.get('count', 0)}** dont **{payload.get('uniques', 0)}** uniques"]
    if days:
        lines.append("  " + ", ".join(f"{d['timestamp'][:10]} : {d['count']} ({d.get('uniques', 0)} u.)" for d in days))
    return lines


def render(data):
    e = data["errors"]
    info = data.get("info") or {}
    out = [f"# Rapport d'adoption — {data['repo']}", "",
           "Sources : statistiques GitHub visibles par le propriétaire du dépôt et formulaires « retour pilote ». "
           "Aucun pistage, rien n'est envoyé nulle part.", "", "## Audience", ""]
    out += traffic_section("Vues", data.get("views"), "views", e.get("views"))
    out += traffic_section("Clones", data.get("clones"), "clones", e.get("clones"))
    if e.get("info"):
        out.append(f"- Étoiles et forks : indisponibles — {e['info']}")
    else:
        out.append(f"- Étoiles : **{info.get('stargazers_count', 0)}** — forks : **{info.get('forks_count', 0)}**")

    out += ["", "## Retours pilote", ""]
    if e.get("issues"):
        out.append(f"Issues indisponibles — {e['issues']}")
        return "\n".join(out) + "\n"
    issues = data.get("issues") or []
    truncated = data.get("issues_raw_count", 0) >= 100
    rows = [indicators(i) for i in issues]
    n_open = sum(1 for r in rows if r["state"] == "open")
    out.append(f"**{len(rows)}** retours : {n_open} ouverts, {len(rows) - n_open} fermés.")
    if truncated:
        out.append("Attention : 100 issues lues au plus ; les plus anciennes ne sont pas comptées.")
    if not rows:
        return "\n".join(out) + "\n"

    out += ["", "### Indicateurs (médianes)", "",
            "| Indicateur | Médiane | Seuil de succès |", "|---|---|---|",
            f"| Temps jusqu'au premier plan simulé | {fmt(med(r['temps_simule'] for r in rows), ' min')} | ≤ 15 min |",
            f"| Temps jusqu'au premier plan réel | {fmt(med(r['temps_reel'] for r in rows), ' min')} | ≤ 30 min |",
            f"| Satisfaction (1 à 5) | {fmt(med(r['satisfaction'] for r in rows))} | ≥ 4 |",
            f"| Crédits consommés | {fmt(med(r['credits'] for r in rows))} | — |"]
    reel = sum(1 for r in rows if r["mode"] and "réel" in r["mode"])
    out.append(f"\nPlan réel obtenu : **{reel}** sur {len(rows)}.")

    out += ["", "### Temps par étape de `nomadia essai` (secondes, médiane)", "", "| Étape | Médiane | Réponses |", "|---|---|---|"]
    for k, name in ETAPES.items():
        vals = [r["etapes"][k] for r in rows if k in r["etapes"]]
        out.append(f"| {k}. {name} | {fmt(med(vals), ' s')} | {len(vals)} |")

    out += ["", "### Étapes de blocage", ""]
    counts = {}
    for r in rows:
        counts[r["etape_blocage"]] = counts.get(r["etape_blocage"], 0) + 1
    for k in sorted(counts, key=lambda x: (x is None, str(x))):
        label = "aucun blocage" if k is None else ("0. avant le parcours" if k == 0 else
                                                    f"{k}. {ETAPES[k]}" if isinstance(k, int) else str(k))
        out.append(f"- {label} : {counts[k]}")

    out += ["", "### Décisions", ""]
    dec = {}
    for r in rows:
        dec[r["decision"] or "non renseignée"] = dec.get(r["decision"] or "non renseignée", 0) + 1
    out += [f"- {k} : {v}" for k, v in sorted(dec.items(), key=lambda kv: -kv[1])]

    out += ["", "### Détail par retour", "",
            "| # | État | Date | Prospect | Profil | Langage | Simulé | Réel | Blocage | Crédits | Satisf. | Décision |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        b = "aucun" if r["etape_blocage"] is None else r["etape_blocage"]
        out.append(f"| {r['number']} | {r['state']} | {r['created']} | {cell(r['prospect'], 20)} | {cell(r['role'], 30)} | "
                   f"{cell(r['langage'], 30)} | {fmt(r['temps_simule'], ' min')} | {fmt(r['temps_reel'], ' min')} | "
                   f"{cell(str(b), 40)} | {fmt(r['credits'])} | {fmt(r['satisfaction'])} | {cell(r['decision'], 40)} |")

    verb = [r for r in rows if r["verbatim"] or r["blocage_texte"]]
    if verb:
        out += ["", "### Verbatims et blocages", ""]
        for r in verb:
            if r["verbatim"]:
                out.append(f"- #{r['number']} ({cell(r['prospect'], 20)}) : « {cell(r['verbatim'], 400)} »")
            if r["blocage_texte"]:
                out.append(f"- #{r['number']} blocage : {cell(r['blocage_texte'], 400)}")
    return "\n".join(out) + "\n"


def main(argv=None, runner=run_gh):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=DEFAULT_REPO, help=f"dépôt owner/nom (défaut : {DEFAULT_REPO})")
    ap.add_argument("--md", help="écrit aussi le rapport dans ce fichier Markdown")
    a = ap.parse_args(argv)
    if runner is run_gh and not shutil.which("gh"):
        print("[ERREUR] le CLI gh est introuvable : installe-le (https://cli.github.com) puis `gh auth login`.")
        return 2
    report = render(collect(a.repo, runner))
    print(report)
    if a.md:
        with open(a.md, "w", encoding="utf-8") as f:
            f.write(report)
        print(f"Rapport écrit dans {a.md}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
