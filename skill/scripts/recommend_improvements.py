#!/usr/bin/env python3
"""
Recommandations d'amélioration — CLI, orienté ROI (API v1).

Analyse un payload Scheduler API et, si fourni, la réponse de l'API, puis sort des
recommandations priorisées (HIGH/MEDIUM/LOW), chacune avec le constat, l'action concrète et
l'impact business (voir reference/kpis-metier.md). Objectif : que le copilote propose
des améliorations de lui-même, sans attendre que l'utilisateur identifie le problème.

Usage :
    python3 scripts/recommend_improvements.py payload.json
    python3 scripts/recommend_improvements.py payload.json --response reponse.json
    cat payload.json | python3 scripts/recommend_improvements.py -

Exit code toujours 0 (informe, ne bloque rien — contrairement à validate_payload.py).
Les recommandations sont des pistes à évaluer, jamais des promesses de gain chiffré.
"""
import argparse
import json
import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from validate_payload import iso_duration_to_seconds, parse_dt  # noqa: E402

# Lecture « probable » de chaque code unallocated_reason. La doc publique donne la liste des
# codes sans les détailler : ces explications sont déduites des noms, à confirmer sur le cas réel.
REASON_HINTS = {
    "NoPossibleResources": "aucune ressource ne satisfait les required_skills du job (casse comprise) — vérifier skills des ressources/resource types",
    "ResourceNotPermitted": "la ressource visée n'est pas autorisée pour ce job (fixed_resource_id vers une autre ressource, ou compétences)",
    "AllPossibleResourcesFull": "toutes les ressources compatibles sont déjà pleines — ajouter un shift/une ressource ou allonger les shifts",
    "NoValidTimeWithinSchedulingWindow": "aucun créneau valide dans la time_window — fenêtre trop étroite face aux shifts, indisponibilités et à la durée",
    "NoAvailableResourcesMaxTravel": "trajet depuis le point de départ au-delà de max_travel_time_from_start_location / max_individual_travel_time",
    "NoAvailableResourcesMaxTravelInShift": "max_travel_time_per_shift atteint pour les ressources compatibles",
    "AvailableResourcesLittleTime": "des ressources compatibles existent mais sans assez de temps libre pour la durée du job",
    "PossibleResourcesDistant": "les ressources compatibles sont trop éloignées pour que ce soit rentable",
    "PossibleResourcesHaveMaxJobs": "max_jobs_per_shift atteint chez les ressources compatibles",
    "PossibleResourcesNoShiftAtTime": "aucune ressource compatible n'a de shift pendant la time_window",
    "LowValue": "valeur du job jugée trop faible — relever value_per_hour du job type ou revoir les coûts",
    "CostsOutweighJobValue": "le coût de réalisation dépasse la valeur du job — relever value_per_hour (job_types) ou baisser cost_per_hour/cost_per_kilometre",
    "ZeroValue": "valeur du job nulle — vérifier value_per_hour du job type (0 ?)",
    "JobInvalid": "job invalide — relancer doctor.py sur le payload",
    "InvalidFixedJobsInPossibleRoute": "fixed_start/fixed_resource_id incompatibles entre eux ou avec shifts/indisponibilités",
    "NotCalculated": "job non évalué — relancer ; si persistant, contacter Nomadia",
    "Unknown": "cause non déterminée par le moteur — vérifier le job isolément (payload minimal)",
}


def _total_shift_seconds(resources):
    total = 0.0
    for r in resources:
        for sh in r.get("shifts") or []:
            s, e = parse_dt(sh.get("start")), parse_dt(sh.get("end"))
            if s and e and (s.tzinfo is None) == (e.tzinfo is None) and e > s:
                total += (e - s).total_seconds()
                total -= sum(iso_duration_to_seconds(b.get("duration")) or 0 for b in sh.get("breaks") or [])
    return total


def recommend_from_payload(payload):
    """Recommandations déductibles de la config seule, avant tout appel API."""
    recs = []
    jobs = payload.get("jobs") or []
    resources = payload.get("resources") or []
    resource_types = payload.get("resource_types") or []
    job_types = payload.get("job_types") or []
    goal = payload.get("optimization_goal")

    # 1. Capacité : travail demandé vs temps de shift disponible (hors trajets)
    work_s = sum(iso_duration_to_seconds(j.get("duration")) or 0 for j in jobs)
    shift_s = _total_shift_seconds(resources)
    if work_s and shift_s:
        load = work_s / shift_s * 100
        if load > 100:
            recs.append({
                "priority": "HIGH",
                "finding": f"charge de travail = {load:.0f}% du temps de shift disponible "
                           f"({work_s / 3600:.1f} h de jobs pour {shift_s / 3600:.1f} h de shifts, hors trajets)",
                "action": "capacité structurellement insuffisante : des jobs resteront non planifiés "
                          "(AllPossibleResourcesFull). Ajouter des ressources/shifts, autoriser split_allowed, "
                          "ou accepter explicitement le reste en non planifié",
                "impact": "évite une démo/POC où une partie des interventions retombe en rattrapage manuel",
            })
        elif load > 80:
            recs.append({
                "priority": "MEDIUM",
                "finding": f"charge de travail = {load:.0f}% du temps de shift disponible, avant même les trajets",
                "action": "les trajets vont consommer le reste : prévoir de la marge (ressource en plus, shifts plus "
                          "longs) ou vérifier le taux d'allocation après un vrai appel",
                "impact": "un taux d'allocation < 90% est la cause la plus visible d'échec d'un POC",
            })

    # 2. Objectif d'optimisation jamais choisi
    if goal is None and jobs:
        recs.append({
            "priority": "LOW",
            "finding": "optimization_goal non défini (défaut : minimize_travel)",
            "action": "choisir selon l'objectif métier : minimize_travel (km/temps de trajet), minimize_resources "
                      "(moins de techniciens mobilisés), maximize_on_time_starts (respect des fenêtres), "
                      "balance_workload (équité de charge)",
            "impact": "c'est le levier global le plus direct — voir reference/kpis-metier.md",
        })

    # 3. Aucune compétence définie
    has_job_skills = any(j.get("required_skills") for j in jobs) or any(t.get("required_skills") for t in job_types)
    has_res_skills = any(r.get("skills") for r in resources) or any(t.get("skills") for t in resource_types)
    if jobs and not has_job_skills and not has_res_skills:
        recs.append({
            "priority": "MEDIUM",
            "finding": "aucune compétence/habilitation (required_skills / skills) définie",
            "action": "si certains jobs exigent une qualification précise (habilitation, certification...), ajouter "
                      "required_skills sur le job et skills sur les ressources habilitées — sinon n'importe quelle "
                      "ressource peut recevoir n'importe quel job. Attention : la casse compte",
            "impact": "évite une non-conformité terrain — voir reference/kpis-metier.md §1",
        })

    # 4. Aucune priorité utilisée
    if len(jobs) > 1 and not any(j.get("priority") for j in jobs):
        recs.append({
            "priority": "LOW",
            "finding": "aucun job n'a de priority (tous en `normal`)",
            "action": "marquer `high`/`critical` les interventions qui ne doivent pas sauter (urgence, rendez-vous "
                      "client, SLA contractuel) et `low` celles qui peuvent glisser",
            "impact": "quand la capacité est juste, le solveur sait quoi sacrifier en premier",
        })

    # 5. Fenêtres : aucun job ne pousse à démarrer tôt / tout interdit le retard
    tws = [j.get("time_window") for j in jobs if isinstance(j.get("time_window"), dict)]
    if tws and not any(tw.get("start_preference") == "earliest" for tw in tws):
        recs.append({
            "priority": "LOW",
            "finding": "aucun time_window n'utilise start_preference: \"earliest\"",
            "action": "l'activer sur les jobs sensibles au délai pour que le solveur les place tôt dans leur fenêtre "
                      "plutôt qu'en fin de fenêtre",
            "impact": "réduit le risque de rendez-vous systématiquement tardifs — voir reference/kpis-metier.md §3",
        })
    if tws and all(tw.get("late_start") == "allowed" for tw in tws):
        recs.append({
            "priority": "MEDIUM",
            "finding": "tous les time_window autorisent late_start: \"allowed\" (démarrage après latest_start possible)",
            "action": "garder `forbidden` (défaut) sur tout job dont la fenêtre est un engagement client",
            "impact": "évite des rendez-vous planifiés hors fenêtre promise",
        })

    # 6. shift_penalty / consolidation
    has_shift_penalty = any(t.get("shift_penalty") for t in resource_types)
    if resources and len(resources) > 1 and not has_shift_penalty and goal != "minimize_resources":
        recs.append({
            "priority": "MEDIUM",
            "finding": "aucun shift_penalty défini et optimization_goal ≠ minimize_resources",
            "action": "fixer un shift_penalty > 0 sur les resource_types (ou choisir optimization_goal: "
                      "minimize_resources) pour concentrer le travail sur moins de ressources",
            "impact": "moins de véhicules/techniciens mobilisés pour le même volume — reference/kpis-metier.md §4",
        })

    # 7. Plafond de jobs par shift
    if resource_types and not any(t.get("max_jobs_per_shift") for t in resource_types):
        recs.append({
            "priority": "LOW",
            "finding": "max_jobs_per_shift n'est défini sur aucun resource_type",
            "action": "fixer une limite si le métier a un seuil réaliste au-delà duquel la qualité se dégrade",
            "impact": "protège contre un déséquilibre de charge — reference/kpis-metier.md §4",
        })

    # 8. Heures supplémentaires : défaut changé
    if any(t.get("overtime_period") and t.get("overtime_cost_multiplier") is None for t in resource_types):
        recs.append({
            "priority": "LOW",
            "finding": "overtime_period défini sans overtime_cost_multiplier (le défaut est 1.5 dans l'API v1, il valait 5 avant)",
            "action": "fixer overtime_cost_multiplier explicitement si les heures sup doivent rester dissuasives",
            "impact": "sans ça, le solveur recourt bien plus facilement aux heures supplémentaires qu'avec l'ancien défaut",
        })
    return recs


def recommend_from_response(response, payload):
    """Recommandations tirées d'un vrai appel (réponse API v1 : summary / routes / usage)."""
    recs = []
    if "summary" not in response and any(k in response for k in ("allocations", "travels")):
        return [{
            "priority": "HIGH",
            "finding": "la réponse est au format de l'ANCIEN schéma (allocations/travels) — l'API v1 renvoie summary/routes/usage",
            "action": "ce fichier vient d'un ancien appel ; refaire un appel sur l'API v1 (voir reference/entities.md)",
            "impact": "toute analyse chiffrée sur l'ancien format n'est plus comparable",
        }]

    s = response.get("summary") or {}
    unallocated = response.get("unallocated_job_reasons") or []
    submitted = s.get("jobs_submitted") or (len(payload.get("jobs", [])) if payload else 0)
    allocated = s.get("jobs_allocated", max(submitted - len(unallocated), 0))

    if submitted:
        rate = allocated / submitted * 100
        recs.append({
            "priority": "HIGH" if rate < 90 else "LOW",
            "finding": f"taux d'allocation = {rate:.0f}% ({allocated}/{submitted} jobs planifiés, "
                       f"{s.get('resources_used', '?')} ressource(s) utilisée(s))",
            "action": "si < 90%, traiter les unallocated_job_reasons ci-dessous avant de conclure à un manque de capacité",
            "impact": "chaque job non planifié = rattrapage manuel — reference/kpis-metier.md §1",
        })

    if unallocated:
        tally = {}
        for u in unallocated:
            tally[u.get("unallocated_reason") or "Unknown"] = tally.get(u.get("unallocated_reason") or "Unknown", 0) + 1
        for reason, count in sorted(tally.items(), key=lambda x: -x[1]):
            recs.append({
                "priority": "HIGH",
                "finding": f"{count} job(s) non planifié(s) : {reason}",
                "action": REASON_HINTS.get(reason, "code absent de la doc du 03/12/2026 (la liste peut s'allonger) — vérifier la doc"),
                "impact": "voir troubleshooting.md §2 (lecture déduite du nom du code, à confirmer sur le cas réel)",
            })

    work_s = iso_duration_to_seconds(s.get("work_time"))
    travel_s = iso_duration_to_seconds(s.get("travel_time"))
    if work_s and travel_s is not None:
        ratio = travel_s / work_s * 100
        km = (s.get("distance_in_metres") or 0) / 1000
        recs.append({
            "priority": "HIGH" if ratio > 40 else ("MEDIUM" if ratio > 25 else "LOW"),
            "finding": f"ratio trajet/temps utile ≈ {ratio:.0f}% ({travel_s / 3600:.1f} h de trajet pour "
                       f"{work_s / 3600:.1f} h de travail, {km:.0f} km)",
            "action": "si > 25-30% : optimization_goal: minimize_travel, revoir les points de départ/arrivée "
                      "(start/end_location_id) et la répartition géographique des shifts",
            "impact": "argument ROI le plus parlant face à un prospect — reference/kpis-metier.md §2",
        })

    if s.get("late_starts"):
        recs.append({
            "priority": "MEDIUM",
            "finding": f"{s['late_starts']} démarrage(s) hors fenêtre (late_starts) pour {s.get('on_time_starts', '?')} à l'heure",
            "action": "late_start est-il `allowed` sur ces jobs ? Sinon vérifier la capacité autour de ces horaires ; "
                      "optimization_goal: maximize_on_time_starts peut aider",
            "impact": "rendez-vous clients tardifs — reference/kpis-metier.md §3",
        })

    if payload:
        wanted = sum(len(sh.get("breaks") or []) for r in payload.get("resources", []) for sh in r.get("shifts") or [])
        got = sum(1 for rt in response.get("routes") or [] for st in rt.get("steps") or [] if st.get("type") == "break")
        if wanted and got < wanted:
            recs.append({
                "priority": "HIGH",
                "finding": f"{wanted} pause(s) demandée(s) dans le payload, {got} présente(s) dans routes[].steps[] (type break)",
                "action": "identifier quelle pause n'est pas placée (ressource sans job ce jour-là ? fenêtre de pause incompatible ?)",
                "impact": "une pause réglementaire non respectée est un risque de conformité à ne jamais laisser passer",
            })

    usage = response.get("usage") or {}
    bal = usage.get("credit_balance")
    if isinstance(bal, (int, float)) and bal < 100:
        recs.append({
            "priority": "MEDIUM",
            "finding": f"solde de crédits bas : {bal} (plan {usage.get('plan', '?')})",
            "action": "un schedule coûte 5 + ressources × jobs planifiés : estimer avant de relancer des comparatifs",
            "impact": "évite une erreur 402 en pleine démo",
        })
    exp = parse_dt(usage.get("credits_expire_on") + "T00:00:00") if isinstance(usage.get("credits_expire_on"), str) else None
    if exp and exp - datetime.now() < timedelta(days=7):
        recs.append({
            "priority": "MEDIUM",
            "finding": f"les crédits/l'essai expirent le {usage['credits_expire_on']}",
            "action": "prévenir le prospect ; un essai expiré renvoie 403 trial_expired",
            "impact": "évite un POC bloqué par un compte expiré",
        })
    return recs


def print_recs(recs):
    if not recs:
        print("Aucune recommandation — configuration déjà cohérente sur les points vérifiés.")
        return
    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    for r in sorted(recs, key=lambda r: order.get(r["priority"], 9)):
        print(f"[{r['priority']}] {r['finding']}")
        print(f"    -> action : {r['action']}")
        print(f"    -> impact : {r['impact']}")
        print()


def main():
    parser = argparse.ArgumentParser(description="Recommandations sur un payload (et sa réponse API). Gratuit, local.")
    parser.add_argument("payload", help="chemin du payload JSON, ou '-' pour stdin")
    parser.add_argument("--response", help="chemin de la réponse API JSON (optionnel)")
    args = parser.parse_args()

    try:
        src = sys.stdin.read() if args.payload == "-" else open(args.payload, encoding="utf-8").read()
    except OSError as e:
        print(f"[ERROR] fichier illisible : {args.payload} ({e.strerror or e})")
        sys.exit(1)
    try:
        payload = json.loads(src)
    except json.JSONDecodeError as e:
        print(f"[ERROR] JSON invalide dans {args.payload} : {e}")
        sys.exit(1)

    recs = recommend_from_payload(payload)
    if args.response:
        with open(args.response, encoding="utf-8") as f:
            try:
                response = json.load(f)
            except json.JSONDecodeError as e:
                print(f"[ERROR] JSON invalide dans {args.response} : {e}")
                sys.exit(1)
        recs += recommend_from_response(response, payload)
    print_recs(recs)
    sys.exit(0)


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    main()
