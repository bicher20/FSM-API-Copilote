#!/usr/bin/env python3
"""
Rapport d'une page à partir du journal du mode shadow (nomadia_shadow.jsonl produit par l'adaptateur).

Pour l'intégrateur : un document à montrer à son client. Pour le décideur : des faits mesurés sur SES
données (compte test), et des critères de passage en mode `on` écrits d'avance.

Les seuils sont des PROPOSITIONS à valider avec le client (--min-ok, --max-p95) ; le rapport ne dit jamais
« c'est rentable » : la sandbox ne compte pas (lignes plan=sandbox exclues), seul le compte test réel compte.

Usage :
    python3 shadow_report.py nomadia_shadow.jsonl                     # résumé console
    python3 shadow_report.py nomadia_shadow.jsonl --md rapport.md     # + rapport Markdown
    options : --min-ok 0.99  --max-p95 30  --include-sandbox
Code de sortie : 0 = critères atteints, 1 = critères non atteints, 2 = journal vide.
"""
import argparse
import json
import statistics
import sys
from collections import Counter


def load(path, include_sandbox=False):
    recs = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not include_sandbox and r.get("plan") == "sandbox":
                continue
            recs.append(r)
    return recs


def pct(values, q):
    if not values:
        return None
    v = sorted(values)
    return v[min(len(v) - 1, int(round(q * (len(v) - 1))))]


def analyse(recs, min_ok=0.99, max_p95=30.0):
    shadow = [r for r in recs if r.get("mode") == "shadow"]
    on = [r for r in recs if r.get("mode") == "on"]
    ok = [r for r in shadow if r.get("ok")]
    lat = [r["latency_s"] for r in shadow if isinstance(r.get("latency_s"), (int, float))]
    alloc = [r["kpis"]["jobs_allocated"] / r["kpis"]["jobs_submitted"] for r in ok
             if r.get("kpis", {}).get("jobs_submitted")]
    same = [r["same_resource_rate"] for r in ok if isinstance(r.get("same_resource_rate"), (int, float))]
    s = {
        "period": (min((r.get("ts", "") for r in recs), default=""), max((r.get("ts", "") for r in recs), default="")),
        "env": sorted({r.get("env", "?") for r in recs}),
        "shadow_calls": len(shadow), "ok_rate": (len(ok) / len(shadow)) if shadow else None,
        "p50": pct(lat, 0.5), "p95": pct(lat, 0.95),
        "credits": sum(r.get("credits") or 0 for r in recs),
        "alloc_rate": statistics.mean(alloc) if alloc else None,
        "same_resource_rate": statistics.mean(same) if same else None,
        "errors": Counter(r.get("code") or r.get("error", "?")[:60] for r in recs if not r.get("ok")),
        "warnings": sorted({r["warning"] for r in recs if r.get("warning")}),
        "skipped": sum(len(r.get("skipped_inputs") or []) for r in ok),
        "on_calls": len(on), "fallbacks": sum(1 for r in on if r.get("fallback")),
    }
    blockers = []
    if not shadow:
        blockers.append("aucun appel en mode shadow")
    if s["ok_rate"] is not None and s["ok_rate"] < min_ok:
        blockers.append(f"taux de succès {s['ok_rate']:.1%} < {min_ok:.0%}")
    if s["p95"] is not None and s["p95"] > max_p95:
        blockers.append(f"latence p95 {s['p95']:.1f} s > {max_p95:g} s")
    if "prod" in s["env"]:
        blockers.append("des appels proviennent de l'environnement prod : l'essai doit rester sur le compte test")
    if s["warnings"]:
        blockers.append("avertissements à lever : " + " | ".join(s["warnings"])[:300])
    if s["skipped"]:
        blockers.append(f"{s['skipped']} donnée(s) écartée(s) au mapping (GPS, dates, durées) : corriger la source")
    s["blockers"] = blockers
    return s


def fmt(v, kind):
    if v is None:
        return "—"
    return {"pct": f"{v:.1%}", "s": f"{v:.1f} s"}.get(kind, str(v))


def render(s, md=False):
    rows = [("Période", f"{s['period'][0][:16]} → {s['period'][1][:16]}"), ("Environnement", ", ".join(s["env"])),
            ("Appels shadow", s["shadow_calls"]), ("Taux de succès", fmt(s["ok_rate"], "pct")),
            ("Latence p50 / p95", f"{fmt(s['p50'], 's')} / {fmt(s['p95'], 's')}"),
            ("Jobs planifiés par Nomadia (moyenne)", fmt(s["alloc_rate"], "pct")),
            ("Même technicien que l'ancienne logique", fmt(s["same_resource_rate"], "pct")),
            ("Crédits consommés", s["credits"]), ("Données écartées au mapping", s["skipped"]),
            ("Mode on : appels / replis", f"{s['on_calls']} / {s['fallbacks']}")]
    out = []
    if md:
        out += ["# Essai Nomadia en mode shadow — rapport", "", "| Indicateur | Valeur |", "|---|---|"]
        out += [f"| {k} | {v} |" for k, v in rows]
    else:
        out += [f"  {k:<42} {v}" for k, v in rows]
    if s["errors"]:
        out += ["", "Erreurs :" if not md else "**Erreurs**"]
        out += [f"  - {k} × {n}" if not md else f"- `{k}` × {n}" for k, n in s["errors"].most_common()]
    out.append("")
    if s["blockers"]:
        out.append("Critères de passage en mode `on` NON atteints :" if not md else "## Critères de passage en mode `on` : non atteints")
        out += [f"  - {b}" if not md else f"- {b}" for b in s["blockers"]]
    else:
        out.append("Critères de passage en mode `on` atteints (seuils à confirmer avec le client)." if not md else
                   "## Critères de passage en mode `on` : atteints (seuils à confirmer avec le client)")
    out += ["", "Note : « même technicien » mesure l'écart avec l'ancienne logique, pas la qualité. La qualité se juge "
                "sur les KPIs métier du client (trajet, retards, jobs non planifiés) sur ses propres données."]
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description="Rapport d'une page sur le journal shadow.")
    ap.add_argument("log")
    ap.add_argument("--md")
    ap.add_argument("--min-ok", type=float, default=0.99)
    ap.add_argument("--max-p95", type=float, default=30.0)
    ap.add_argument("--include-sandbox", action="store_true")
    a = ap.parse_args()
    recs = load(a.log, a.include_sandbox)
    if not recs:
        print("Journal vide (ou uniquement des appels sandbox : --include-sandbox pour les voir).")
        return 2
    s = analyse(recs, a.min_ok, a.max_p95)
    print(render(s))
    if a.md:
        with open(a.md, "w", encoding="utf-8") as f:
            f.write(render(s, md=True) + "\n")
        print(f"\nRapport Markdown : {a.md}")
    return 1 if s["blockers"] else 0


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    sys.exit(main())
