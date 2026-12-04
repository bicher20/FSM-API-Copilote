#!/usr/bin/env python3
"""
Estimation d'effort d'intégration, à partir du scan d'un dépôt client (pour un devis d'ESN / intégrateur).

C'est une FOURCHETTE HEURISTIQUE, pas un engagement : chaque ligne dit d'où vient le chiffre, pour que
l'intégrateur l'ajuste à son contexte (équipe, tests du client, recette). Elle sépare l'effort (jours-homme)
de la durée calendaire (période en mode shadow).

Usage :
    python3 estimate_integration.py /depot/client                 # scanne puis estime
    python3 estimate_integration.py --report rapport.json         # à partir de scan_codebase.py --json
    options : --md estimation.md   (écrit un encart Markdown à coller dans une proposition)
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import languages  # noqa: E402
import scan_codebase  # noqa: E402

GENERATED = {"python", "javascript", "typescript"}
OUT_OF_SCOPE = {  # mots-clés qui signalent un besoin de l'offre complète
    "binôme / équipe": r"binome|bin[oô]me|equipe_min|team_size|nb_techniciens|crew",
    "pièces / stock": r"stock(?!age)|pi[eè]ces?_?d[ée]tach|stock_?pi[eè]ce|spare_?part|inventor",
    "ordre entre interventions": r"depend(ance|ency)|predecess|precede|sequence_order|ordre_passage",
    "disponibilités récurrentes": r"recurr|r[ée]current|rrule",
}


def detect_out_of_scope(root):
    found = {}
    for p in scan_codebase.walk(root):
        txt = scan_codebase.read(p).lower()
        for label, rx in OUT_OF_SCOPE.items():
            if label not in found and re.search(rx, txt):
                found[label] = os.path.relpath(p, root)
    return found


def estimate(report, out_of_scope=None):
    lines = []  # (libellé, jours, justification)
    lines.append(("Mise en place : compte test, sandbox, tests générés", 1.0, "forfait"))
    todo = [t for t in report.get("to_confirm", []) if "aucun modèle" not in t]
    lines.append(("Mapping des données avec le client", max(0.5, 0.25 * len(todo)),
                  f"{len(todo)} point(s) à confirmer × 0,25 j (min 0,5 j)"))
    if not any("aucun modèle" not in t for t in report.get("to_confirm", [])) and not report.get("models"):
        lines.append(("Localiser les données (aucun modèle trouvé)", 1.0, "le scanner n'a rien trouvé"))
    lang = report.get("main_language")
    client = languages.normalize(lang)
    if lang not in GENERATED and client:
        lines.append((f"Adaptateur à partir du client {languages.LANGS[client]['label']} vérifié", 1.25,
                      f"skill/snippets/{languages.LANGS[client]['files'][0]} : schedule, erreurs, repli déjà écrits"))
    elif lang not in GENERATED:
        lines.append((f"Adaptateur écrit à la main ({lang or 'langage inconnu'})", 2.0,
                      "pas de client prêt dans ce langage : partir de reference/openapi-v1.json"))
    else:
        lines.append(("Adapter les 2 fonctions de adapters.py", 0.75, "conversion ancien résultat / plan Nomadia"))
    mp = report.get("mapping_draft", {})
    if "CONFIRMER" in str(mp.get("job", {}).get("latitude", "")):
        lines.append(("Géocodage des adresses", 1.0, "aucun champ GPS évident côté interventions"))
    if report.get("external_engines"):
        lines.append(("Moteur déjà en place à remplacer/comparer", 1.0, ", ".join(report["external_engines"])))
    hot = len(report.get("scheduling_hotspots", []))
    if hot > 3:
        lines.append(("Plusieurs points d'appel possibles", 1.0, f"{hot} fichiers candidats : choisir le bon"))
    lines.append(("Recette, revue du journal shadow, passage en mode on", 1.0, "forfait"))
    total = sum(d for _, d, _ in lines)
    return {"lines": lines, "low": round(total * 0.8, 1), "high": round(total * 1.5, 1),
            "calendar": "5 à 10 jours ouvrés en mode shadow sur le compte test avant décision",
            "out_of_scope": out_of_scope or {}}


def render(est, md=False):
    out = []
    if md:
        out += ["### Estimation d'intégration Nomadia (fourchette heuristique)", "",
                "| Poste | Jours | Base |", "|---|---|---|"]
        out += [f"| {l} | {d:g} | {w} |" for l, d, w in est["lines"]]
        out += ["", f"**Effort : {est['low']:g} à {est['high']:g} jours-homme.** Durée calendaire : {est['calendar']}."]
    else:
        for l, d, w in est["lines"]:
            out.append(f"  {d:>4g} j  {l}  ({w})")
        out.append(f"\nEffort : {est['low']:g} à {est['high']:g} jours-homme (somme × 0,8 à × 1,5)")
        out.append(f"Durée calendaire : {est['calendar']}")
    if est["out_of_scope"]:
        out.append("")
        out.append("⛔ Signaux de besoins hors API v1 (à vérifier avant tout devis) :" if not md else
                   "**⛔ Signaux de besoins hors API v1, à vérifier avant tout devis :**")
        out += [f"  - {k} (ex. {v})" if not md else f"- {k} (ex. `{v}`)" for k, v in est["out_of_scope"].items()]
    out.append("" if not md else "")
    out.append("Heuristique : à ajuster à l'équipe et au niveau de recette du client. Non contractuel.")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description="Estimation d'effort d'intégration (heuristique).")
    ap.add_argument("repo", nargs="?")
    ap.add_argument("--report")
    ap.add_argument("--md")
    a = ap.parse_args()
    if a.report:
        with open(a.report, encoding="utf-8") as f:
            rep = json.load(f)
        oos = detect_out_of_scope(rep["root"]) if os.path.isdir(rep.get("root", "")) else {}
    elif a.repo and os.path.isdir(a.repo):
        rep = scan_codebase.scan(a.repo)
        rep["mapping_draft"], rep["to_confirm"] = scan_codebase.draft_mapping(rep)
        oos = detect_out_of_scope(a.repo)
    else:
        ap.error("donner un dossier de dépôt ou --report")
    est = estimate(rep, oos)
    print(render(est))
    if a.md:
        with open(a.md, "w", encoding="utf-8") as f:
            f.write(render(est, md=True) + "\n")
        print(f"\nEncart Markdown : {a.md}")


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    main()
