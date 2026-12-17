#!/usr/bin/env python3
"""
nomadia essai DOSSIER — ton fichier de clients (adresses postales) → ton plan sur une carte, en une commande.

    nomadia essai mon-essai              # 1re fois : crée mon-essai/jobs.csv et resources.csv à remplir
    nomadia essai mon-essai --demo       # tout en local, sans clé : positions FICTIVES, plan du SIMULATEUR
    nomadia essai mon-essai              # avec NOMADIA_TEST_API_KEY : coût affiché, confirmation demandée
    nomadia essai mon-essai --yes        # avec la clé : confirme le géocodage et le calcul sans question

Étapes (temps écoulé affiché) :
  1. lecture des CSV + géocodage des adresses si besoin (cache .geocache.json : jamais repayé)
  2. conversion → DOSSIER/payload.json
  3. vérification (doctor, gratuite)
  4. coût maximum (5 + ressources × jobs planifiés)
  5. calcul : API Nomadia, environnement de TEST, seulement avec la clé ET la confirmation ;
     --demo : simulateur local (ce n'est pas le moteur Nomadia)
  6. carte DOSSIER/plan.html + résumé (planifiés, non planifiés et pourquoi)

Clé : variable d'environnement NOMADIA_TEST_API_KEY uniquement (jamais en argument, jamais affichée).
Portail de test : https://scheduler-api-test.nomadia-app.com/dashboard/cles-api
Options : --goal, --tz (défaut Europe/Paris, heure d'été gérée), --score-min (défaut 70), --pays (défaut FR), --titre.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import csv_to_payload as c2p  # noqa: E402

SUFFIX_DEMO = " (SIMULATEUR — positions fictives)"


def _post(base, path, key, body, timeout=120):
    """Appel HTTP vers l'API (une nouvelle tentative sur 502/504/réseau) ; remplacé dans les tests."""
    import live_check
    return live_check.post(base, path, key, body, timeout)


class Steps:
    NAMES = {1: "lecture et géocodage", 2: "conversion", 3: "vérification", 4: "coût", 5: "calcul du plan", 6: "carte"}

    def __init__(self, out=None):
        self.t0 = time.monotonic()
        self.out = out or sys.stdout
        self.marks = []  # (n° d'étape, instant de début)

    def say(self, msg=""):
        print(msg, file=self.out, flush=True)

    def step(self, n, title):
        self.marks.append((n, time.monotonic()))
        el = time.monotonic() - self.t0
        stamp = f"{int(el // 60)} min {int(el % 60):02d} s" if el >= 60 else f"{el:.1f} s".replace(".", ",")
        self.say(f"\n[{stamp}] Étape {n}/6 — {title}")


    def timings(self):
        """Durée de chaque étape, au format lu par le formulaire « retour pilote » et adoption_report.py."""
        end = time.monotonic()
        out = ["", "Temps par étape (à copier dans le formulaire de retour pilote) :"]
        for i, (n, t) in enumerate(self.marks):
            nxt = self.marks[i + 1][1] if i + 1 < len(self.marks) else end
            out.append(f"   {n} {self.NAMES.get(n, '')} : {nxt - t:.1f} s".replace(".", ","))
        out.append(f"   total : {end - self.t0:.1f} s".replace(".", ","))
        return out


def _confirm_factory(yes, s):
    def confirm(n, cost):
        if yes:
            return True
        if not sys.stdin or not sys.stdin.isatty():
            s.say(f"   Confirmation nécessaire : relance avec --yes pour géocoder {n} adresse(s) ({cost} crédit(s)).")
            return False
        try:
            return input(f"   Géocoder {n} adresse(s) pour {cost} crédit(s) sur le compte de TEST ? [o/N] ").strip().lower() in c2p.YES
        except EOFError:
            return False
    return confirm


def _ask_schedule(yes, max_cost, s):
    if yes:
        return True
    if not sys.stdin or not sys.stdin.isatty():
        return False
    try:
        return input(f"   Lancer le calcul réel ({max_cost} crédits au maximum, compte de TEST) ? [o/N] ").strip().lower() in c2p.YES
    except EOFError:
        return False


# ---------- gros volumes : découpage automatique et fusion des réponses ----------
CALC_BUDGET = 40_000  # ressources × jobs par requête. Mesuré sur l'API de test : 40 × 800 passe, 50 × 1 000 dépasse les 45 s (504)


def plan_batches(payload):
    """Lots à envoyer : un seul si tout tient, sinon découpage par zone (limites 50/2 000 et 45 s de calcul)."""
    import math
    import split_batches
    n_res, n_jobs = len(payload["resources"]), len(payload["jobs"])
    max_res = 50
    if n_res * n_jobs > CALC_BUDGET:
        groups = math.ceil(math.sqrt(n_res * n_jobs / CALC_BUDGET))
        max_res = min(max_res, max(1, math.ceil(n_res / groups)))
    if n_res <= max_res and n_jobs <= 2000:
        return [payload], []
    return split_batches.split(payload, max_resources=max_res)


def _iso_sum(values):
    from validate_payload import iso_duration_to_seconds
    total = int(sum(iso_duration_to_seconds(v) or 0 for v in values))
    return f"PT{total // 3600}H{total % 3600 // 60}M{total % 60}S"


def merge_responses(resps):
    """Une seule réponse à partir des réponses de plusieurs lots (mêmes champs que /v1/schedule)."""
    if len(resps) == 1:
        return resps[0]
    sums = lambda k: sum((r.get("summary") or {}).get(k) or 0 for r in resps)  # noqa: E731
    usage = [r.get("usage") or {} for r in resps]
    balances = [u.get("credit_balance") for u in usage if u.get("credit_balance") is not None]
    return {
        "summary": {"jobs_submitted": sums("jobs_submitted"), "jobs_allocated": sums("jobs_allocated"),
                    "resources_used": sums("resources_used"), "late_starts": sums("late_starts"),
                    "work_time": _iso_sum((r.get("summary") or {}).get("work_time") for r in resps),
                    "travel_time": _iso_sum((r.get("summary") or {}).get("travel_time") for r in resps),
                    "distance_in_metres": float(sums("distance_in_metres"))},
        "routes": [rt for r in resps for rt in r.get("routes", [])],
        "unallocated_job_reasons": [u for r in resps for u in r.get("unallocated_job_reasons") or []],
        "usage": {"plan": usage[0].get("plan"), "credits_consumed": sum(u.get("credits_consumed") or 0 for u in usage),
                  "credits_out_of_plan": sum(u.get("credits_out_of_plan") or 0 for u in usage),
                  "credits_expire_on": usage[-1].get("credits_expire_on"),
                  **({"credit_balance": min(balances)} if balances else {})},
        "batches": len(resps),
    }


# Que faire, concrètement, pour chaque raison de non-planification renvoyée par l'API.
REMEDIES = {
    "NoPossibleResources": "aucun technicien n'a la compétence demandée : vérifier l'orthographe exacte de la compétence "
                           "(la casse compte) ou l'ajouter à un technicien",
    "NoValidTimeWithinSchedulingWindow": "le créneau est trop court ou tombe hors des horaires : élargir la fenêtre",
    "AllPossibleResourcesFull": "les techniciens compétents sont pleins : en ajouter, allonger les journées ou étaler sur un jour de plus",
    "PossibleResourcesNoShiftAtTime": "personne ne travaille à ce moment-là : vérifier les horaires et la date du créneau",
    "PossibleResourcesDistant": "le client est trop loin des techniciens disponibles : vérifier l'adresse ou rattacher un technicien plus proche",
    "PossibleResourcesHaveMaxJobs": "le nombre maximum d'interventions par journée est atteint : relever max_jobs_per_shift",
    "AvailableResourcesLittleTime": "il reste du temps, mais pas assez d'un bloc : élargir les créneaux ou ajouter un technicien",
    "NoAvailableResourcesMaxTravel": "au-delà du trajet maximal des techniciens : vérifier l'adresse (latitude et longitude "
                                     "inversées ?) ou relever les limites de trajet du profil de ressource",
    "NoAvailableResourcesMaxTravelInShift": "le trajet maximal par journée serait dépassé : relever la limite ou rapprocher un technicien",
    "CostsOutweighJobValue": "l'intervention vaut moins que le trajet : lui donner une priorité plus haute (high, critical)",
    "LowValue": "valeur trop faible : lui donner une priorité plus haute (high, critical)",
    "ZeroValue": "valeur nulle : vérifier le profil d'intervention (value_per_hour du job type)",
    "JobInvalid": "données invalides : lancer nomadia doctor sur le payload",
    "InvalidFixedJobsInPossibleRoute": "des interventions imposées (fixed_start, fixed_resource_id) se gênent : nomadia doctor "
                                       "signale les chevauchements",
    "ResourceNotPermitted": "le technicien imposé n'est pas autorisé : vérifier fixed_resource_id et ses compétences",
    "NotCalculated": "raison non calculée faute de temps : relancer, ou découper la requête",
}


def summary_lines(payload, resp, max_routes=8):
    """Résumé en clair d'une réponse /v1/schedule."""
    import plan_map
    s = resp.get("summary") or {}
    out = [f"   Planifiés : {s.get('jobs_allocated', '?')}/{s.get('jobs_submitted', len(payload['jobs']))} interventions, "
           f"{s.get('resources_used', '?')}/{len(payload['resources'])} technicien(s) mobilisé(s)"]
    if s:
        out.append(f"   Temps sur place : {plan_map.dur(s.get('work_time'))}, trajets : {plan_map.dur(s.get('travel_time'))}, "
                   f"distance : {float(s.get('distance_in_metres') or 0) / 1000:.1f} km".replace(".", ",")
                   + (f", retards : {s.get('late_starts')}" if s.get("late_starts") else ""))
    try:  # indicateurs clés, calculés comme `nomadia kpi`
        import kpi
        k = kpi.compute(payload, kpi.visits_from_response(resp))
        if k["shifts_utilises"]:
            out.append(f"   Shifts utilisés : {k['shifts_utilises']}" + (f"/{k['shifts_disponibles']}" if k["shifts_disponibles"] else "")
                       + f", soit {kpi._fmt(k['par_shift']['activites'])} interventions et "
                       f"{kpi._fmt(k['par_shift']['distance_km'])} km par shift ; remplissage {kpi._fmt(k['remplissage_shifts'], '%')}")
        late = kpi.late_visits(payload, kpi.visits_from_response(resp))
        if late:
            far = [x for x in late if x[2] >= 86400]
            out.append(f"   [À VÉRIFIER] {len(late)} intervention(s) démarrent après la fin de leur créneau (retard autorisé)"
                       + (f", dont {len(far)} décalée(s) de plus de 24 h, donc à un autre jour" if far else "") + " :")
            for job, rid, d in late[:5]:
                out.append(f"     - {job} ({rid}) : {d / 3600:.1f} h de retard".replace(".", ","))
            out.append("       que faire : `retard_autorise` à non (late_start: forbidden) pour les rendez-vous promis ; "
                       "l'API ne plafonne pas le retard.")
    except Exception:  # un résumé ne doit jamais faire échouer le parcours
        pass
    routes = [r for r in resp.get("routes", []) if any(x.get("type") == "visit" for x in r.get("steps", []))]
    for r in routes[:max_routes]:
        visits = [x.get("job_id") for x in r.get("steps", []) if x.get("type") == "visit"]
        shown = visits if len(visits) <= 12 else visits[:12] + [f"… (+{len(visits) - 12})"]
        out.append(f"   {r.get('resource_id')} : {' → '.join(str(v) for v in shown)}")
    if len(routes) > max_routes:
        out.append(f"   … et {len(routes) - max_routes} autres tournées : tout est sur la carte.")
    un = resp.get("unallocated_job_reasons") or []
    if un:
        out.append(f"   Non planifiés ({len(un)}), par raison :")
        by = {}
        for u in un:
            by.setdefault(u.get("unallocated_reason") or "Unknown", []).append(str(u.get("job_id")))
        for code, ids in sorted(by.items(), key=lambda x: -len(x[1])):
            ex = ", ".join(ids[:4]) + (f" et {len(ids) - 4} autre(s)" if len(ids) > 4 else "")
            out.append(f"     - {len(ids)} × {plan_map.REASONS.get(code, code)} ({ex})")
            if code in REMEDIES:
                out.append(f"       que faire : {REMEDIES[code]}")
        out.append("     → plus de détails : troubleshooting.md, section 2 « Un job précis n'est pas planifié ».")
    else:
        out.append("   Toutes les interventions ont trouvé une place.")
    u = resp.get("usage") or {}
    if u:
        sim = u.get("plan") == "sandbox"
        out.append(f"   Crédits {'simulés' if sim else 'consommés'} : {u.get('credits_consumed', '?')}"
                   + ("" if sim else f" (solde : {u.get('credit_balance', '?')}"
                                     + (f", valable jusqu'au {u['credits_expire_on']}" if u.get("credits_expire_on") else "")
                                     + (f" ; {u['credits_out_of_plan']} hors forfait" if u.get("credits_out_of_plan") else "")
                                     + ")"))
    return out


def main(argv=None, out=None):
    ap = argparse.ArgumentParser(prog="nomadia essai", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dossier", help="dossier contenant jobs.csv et resources.csv (créés s'ils manquent)")
    ap.add_argument("--demo", action="store_true", help="tout en local, sans clé : géocodage et plan SIMULÉS")
    ap.add_argument("--yes", action="store_true", help="confirme le géocodage et le calcul réel sans question")
    ap.add_argument("--goal", choices=c2p.GOALS)
    ap.add_argument("--tz", default=c2p.DEFAULT_TZ, help="fuseau des heures du CSV (défaut Europe/Paris, heure d'été gérée)")
    ap.add_argument("--score-min", type=float, default=c2p.SCORE_MIN)
    ap.add_argument("--pays", default="FR")
    ap.add_argument("--titre", default="Mon plan de tournées Nomadia")
    a = ap.parse_args(argv)
    s = Steps(out)
    d = Path(a.dossier)
    jobs_csv, res_csv = d / "jobs.csv", d / "resources.csv"

    # 0. Pas encore de fichiers : on crée les modèles et on explique.
    if not (jobs_csv.exists() and res_csv.exists()):
        written = c2p.write_templates(d, only_missing=True)
        s.say(f"Dossier d'essai prêt : {d}")
        for f in written:
            s.say(f"  créé : {f}")
        s.say("\nÀ faire maintenant (5 minutes) — ouvre les deux fichiers dans Excel ou un éditeur, séparateur « ; » :\n"
              "  • jobs.csv : une ligne par intervention chez un client\n"
              "      id, adresse (« 26 avenue André Morizet, 92100 Boulogne-Billancourt »), duree_min,\n"
              f"      fenetre_debut / fenetre_fin (« {c2p.next_workday()} 08:00 ») ; le reste est facultatif\n"
              "  • resources.csv : une ligne par technicien\n"
              "      id, depart_adresse (dépôt ou domicile), debut_shift / fin_shift ; le reste est facultatif\n"
              "  Tu as déjà des coordonnées GPS ? Colonnes latitude/longitude à la place de l'adresse.\n"
              "  Les lignes d'exemple (des mairies) peuvent rester pour un premier essai.\n"
              f"\nPuis relance : nomadia essai {d}            (clé de test dans NOMADIA_TEST_API_KEY)\n"
              f"   ou, sans clé : nomadia essai {d} --demo     (positions et plan SIMULÉS, pour voir le parcours)")
        return 0

    key = os.environ.get("NOMADIA_TEST_API_KEY")
    base = (os.environ.get("NOMADIA_BASE_URL") or c2p.DEFAULT_URL).rstrip("/")
    if a.demo:
        s.say("MODE DÉMO : tout reste sur ta machine. Positions des adresses FICTIVES et plan du SIMULATEUR local :\n"
              "le parcours est réel, le résultat ne l'est pas. Pour ton vrai plan : clé de test, puis relance sans --demo.")

    # 1. Lecture + géocodage
    s.step(1, "lecture des fichiers et géocodage des adresses")
    try:
        jobs_rows, res_rows = c2p.read_rows(jobs_csv), c2p.read_rows(res_csv)
    except (OSError, UnicodeDecodeError) as e:
        s.say(f"   [ERREUR] lecture impossible : {e}\n   → enregistre les fichiers en CSV UTF-8 (Excel : « CSV UTF-8 »), puis relance.")
        return 1
    if not jobs_rows or not res_rows:
        s.say(f"   [ERREUR] {'jobs.csv' if not jobs_rows else 'resources.csv'} est vide : ajoute au moins une ligne sous l'en-tête.")
        return 1
    s.say(f"   {len(jobs_rows)} intervention(s), {len(res_rows)} technicien(s).")
    try:
        rep = c2p.geocode_rows(jobs_rows, res_rows, cache_path=d / ".geocache.json", demo=a.demo, yes=a.yes,
                               score_min=a.score_min, country=a.pays, confirm=_confirm_factory(a.yes, s),
                               base=base, log=lambda m: s.say("   " + m))
    except c2p.GeocodeError as e:
        s.say("   [ARRÊT] " + str(e).replace("\n", "\n   "))
        return 1
    if not rep["addresses"]:
        s.say("   Tous les lieux ont déjà latitude/longitude : rien à géocoder.")
    elif not rep["fictive"]:
        s.say(f"   {rep['addresses']} adresse(s) localisée(s) : {rep['from_cache']} depuis le cache, "
              f"{rep['geocoded']} géocodée(s) ({rep['credits']} crédit(s)).")
    for c in rep["coarse"]:
        s.say(f"   [À VÉRIFIER] {c}")

    # 2. Conversion
    s.step(2, "conversion en payload.json")
    try:
        payload = c2p.build(jobs_rows, res_rows, a.tz, a.goal)
    except c2p.CsvError as e:
        s.say(f"   [ERREUR] {e}\n   → corrige la ligne indiquée dans le CSV, puis relance (le géocodage est en cache).")
        return 1
    ppath = d / "payload.json"
    ppath.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    s.say(f"   {ppath} : {len(payload['jobs'])} jobs, {len(payload['resources'])} ressources, {len(payload['locations'])} lieux"
          + (" (lieux FICTIF-n : positions fictives)" if rep["fictive"] else ""))

    # 3. Vérification
    s.step(3, "vérification de la requête (gratuite)")
    from validate_payload import validate
    from recommend_improvements import recommend_from_payload
    errors, warnings = validate(payload)
    limit_only = [e for e in errors if "par requête (400 too_many" in e]
    batches, split_notes = [payload], []
    if errors and len(limit_only) == len(errors) or (not errors and len(payload["resources"]) * len(payload["jobs"]) > CALC_BUDGET):
        try:
            batches, split_notes = plan_batches(payload)
        except Exception as e:  # SplitError : un lot resterait invalide
            s.say(f"   [ERREUR] découpage automatique impossible : {e}\n   → découpe la source (par jour ou par agence), voir nomadia split.")
            return 1
        if len(batches) > 1:
            bad = [(i, e) for i, b in enumerate(batches, 1) for e in validate(b)[0]]
            if bad:
                for i, e in bad[:5]:
                    s.say(f"   [ERREUR] lot {i} : {e}")
                s.say("   → le découpage automatique ne suffit pas : découpe la source (par jour ou par agence), voir nomadia split.")
                return 1
            s.say(f"   Volume trop grand pour un seul appel (50 ressources, 2 000 jobs, 45 s de calcul) : "
                  f"découpage automatique en {len(batches)} lots par zone, envoyés en parallèle.\n"
                  f"   À savoir : un technicien d'un lot ne peut pas prendre une intervention d'un autre lot ; "
                  f"découper par agence dans tes données donne souvent un meilleur plan.")
            for n in [n for n in split_notes if "ne traverse pas" not in n][:3]:
                s.say(f"   [À VÉRIFIER] {n}")
            errors = []
    for e in errors:
        s.say(f"   [ERREUR] {e}")
    if errors:
        s.say(f"   → {len(errors)} erreur(s) : l'API refuserait la requête. Corrige les CSV (dates, durées, compétences…) puis relance.\n"
              f"     Détail : nomadia doctor {ppath}")
        return 1
    high = [r for r in recommend_from_payload(payload) if r["priority"] == "HIGH"]
    s.say(f"   Requête valide. {len(warnings)} avertissement(s), {len(high)} point(s) important(s).")
    for w in warnings[:5]:
        s.say(f"   [À VÉRIFIER] {w}")
    for r in high:
        s.say(f"   [IMPORTANT] {r['finding']}\n               → {r['action']}")

    # 4. Coût
    s.step(4, "coût maximum")
    n_jobs, n_res = len(payload["jobs"]), len(payload["resources"])
    max_cost = sum(5 + len(b["resources"]) * len(b["jobs"]) for b in batches)
    s.say(f"   {n_jobs} jobs × {n_res} ressources" + (f" en {len(batches)} lots" if len(batches) > 1 else "")
          + f" → {max_cost} crédits au MAXIMUM (5 + ressources × jobs planifiés ; "
          "une erreur ne coûte rien)." + (" En --demo : 0 crédit réel." if a.demo else ""))

    # 5. Calcul
    rpath = d / "payload.response.json"
    if a.demo:
        s.step(5, "calcul du plan par le SIMULATEUR local (--demo, pas le moteur Nomadia)")
        import plan_map
        resp = merge_responses([plan_map.demo_response(b) for b in batches])
    else:
        s.step(5, f"calcul du plan par l'API Nomadia (environnement de TEST : {base})")
        if not key:
            s.say("   Pas de clé de test (variable NOMADIA_TEST_API_KEY) : rien n'a été envoyé.\n"
                  f"   → crée une clé sur {c2p.KEY_PORTAL}, puis\n"
                  "       export NOMADIA_TEST_API_KEY=\"…\"      (PowerShell : $env:NOMADIA_TEST_API_KEY=\"…\")\n"
                  f"     et relance : nomadia essai {d} --yes\n"
                  f"   → ou, pour voir tout de suite le parcours avec le simulateur : nomadia essai {d} --demo")
            return 1
        if not _ask_schedule(a.yes, max_cost, s):
            s.say(f"   Pas de confirmation : rien n'a été envoyé, aucun crédit dépensé. payload.json est prêt.\n"
                  f"   → pour lancer le calcul réel : nomadia essai {d} --yes")
            return 0
        import run as run_mod
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=min(4, len(batches))) as pool:
            results = list(pool.map(lambda b: _post(base, "/v1/schedule", key, b), batches))
        failed = [(i, st, rp) for i, (st, rp) in enumerate(results, 1) if st != 200]
        if failed and len(failed) < len(results):
            for i, st, rp in failed:
                code = (rp or {}).get("code")
                s.say(f"   [ERREUR] lot {i}/{len(results)} : HTTP {st} {code or ''} — {run_mod.HINTS.get(code) or c2p._http_hint(st, rp)}")
            s.say("   Les autres lots sont calculés et affichés ; relance pour recalculer les lots en erreur (gratuit en cas d'erreur).")
        status, resp = (200, merge_responses([rp for st, rp in results if st == 200])) if len(failed) < len(results) else results[0]
        if status != 200:
            code = (resp or {}).get("code")
            s.say(f"   [ERREUR] HTTP {status} {code or ''} — {run_mod.HINTS.get(code) or c2p._http_hint(status, resp)}")
            det = (resp or {}).get("details")
            if det:
                s.say("   Détail : " + json.dumps(det, ensure_ascii=False)[:600])
            s.say("   Aucun crédit n'est débité sur une erreur. Voir troubleshooting.md, puis relance.")
            return 1
    rpath.write_text(json.dumps(resp, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    s.say(f"   Réponse enregistrée : {rpath}")

    # 6. Carte + résumé
    s.step(6, "carte du plan et résumé")
    import plan_map
    meta = {}
    title = a.titre + (SUFFIX_DEMO if a.demo else "")
    if rep["fictive"]:
        meta["desc"] = ("POSITIONS FICTIVES : les adresses ont été placées par le simulateur local (--demo), près du "
                        "chef-lieu de leur département. Ce plan ne montre pas tes vraies tournées.")
    hpath = d / "plan.html"
    hpath.write_text(plan_map.render(payload, resp, title, meta), encoding="utf-8")
    s.say(f"   Carte : {hpath.resolve()}  (ouvre-la dans ton navigateur)")
    for line in summary_lines(payload, resp):
        s.say(line)
    if a.demo:
        s.say("\n⚠️  Plan SIMULÉ" + (" sur des positions FICTIVES" if rep["fictive"] else "")
              + " : ne juge pas le moteur Nomadia sur ce résultat.\n"
              f"   Ton vrai plan : clé de test dans NOMADIA_TEST_API_KEY ({c2p.KEY_PORTAL}), puis nomadia essai {d}")
    else:
        s.say(f"\n✅ Plan calculé par l'API Nomadia (environnement de test). Tout est dans {d} : "
              "payload.json, payload.response.json, plan.html.")
    for line in s.timings():
        s.say(line)
    return 0


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    sys.exit(main())
