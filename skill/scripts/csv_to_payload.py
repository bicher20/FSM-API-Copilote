#!/usr/bin/env python3
"""
Convertit deux fichiers CSV (interventions + techniciens) en payload Scheduler API v1 — CLI,
sans dépendance. Le chemin le plus court entre « j'ai un export Excel » et « j'ai un plan ».
Les lieux peuvent être des ADRESSES POSTALES : elles sont géocodées (environnement de TEST).

Usage :
    python3 scripts/csv_to_payload.py --template ./mon-projet       # jobs.csv + resources.csv d'exemple (adresses)
    python3 scripts/csv_to_payload.py --template ./mon-projet --gps # les mêmes, avec latitude/longitude
    python3 scripts/csv_to_payload.py jobs.csv resources.csv -o payload.json
    python3 scripts/csv_to_payload.py jobs.csv resources.csv --demo -o payload.json   # sans clé : positions FICTIVES
    python3 scripts/csv_to_payload.py jobs.csv resources.csv --goal minimize_resources --tz Europe/Paris -o payload.json

jobs.csv (séparateur , ou ;) — colonnes :
    id, duree_min, fenetre_debut, fenetre_fin                            (obligatoires)
    adresse  OU  latitude + longitude                                    (le lieu : l'un ou l'autre)
    competences (séparées par |), priorite (low/normal/high/critical), technicien_impose,
    debut_impose, retard_autorise (oui/non), tot (oui/non : démarrer au plus tôt), decoupable (oui/non)
resources.csv — colonnes :
    id, debut_shift, fin_shift                                           (obligatoires)
    depart_adresse  OU  depart_latitude + depart_longitude               (point de départ)
    arrivee_adresse OU  arrivee_latitude + arrivee_longitude             (facultatif, sinon = départ)
    competences (séparées par |), pause_debut, pause_fin, pause_duree_min, cout_niveau (low/standard/high)

Adresses : « 26 avenue André Morizet, 92100 Boulogne-Billancourt » (numéro et rue, code postal, ville).
Si latitude/longitude sont remplies, elles sont prioritaires : l'adresse de la ligne n'est pas géocodée.
Géocodage : POST /v1/geocode de l'environnement de TEST (https://scheduler-api-test.nomadia-app.com/api,
surchargeable par NOMADIA_BASE_URL), par lots de 100, 1 crédit par lot de 10 adresses. La clé est lue
UNIQUEMENT dans la variable d'environnement NOMADIA_TEST_API_KEY (jamais en argument, jamais affichée).
Avant l'appel : nombre d'adresses et coût en crédits, puis confirmation (--yes pour ne pas la demander).
Cache : .geocache.json à côté de jobs.csv — une adresse déjà géocodée n'est jamais repayée.
Adresse introuvable ou score < --score-min (défaut 70 sur 100) : liste des lignes à corriger, aucun payload écrit.
--demo : géocodage par le simulateur local (gratuit, sans clé ni réseau) ; les positions sont FICTIVES
et les lieux concernés s'appellent FICTIF-n dans le payload.

Dates : `2026-12-07 08:00`, `2026-12-07T08:00` ou avec offset. Les heures sans offset sont lues dans le fuseau
--tz (défaut Europe/Paris) : +01:00 l'hiver, +02:00 l'été, calculé pour chaque date. `--tz +01:00` force un
décalage fixe.

Le résultat doit repasser par scripts/doctor.py avant tout appel réel (ou utiliser `nomadia essai DOSSIER`,
qui enchaîne tout : géocodage, conversion, vérification, coût, calcul, carte).
"""
import argparse
import csv
import json
import math
import os
import re
import sys
from datetime import date, timedelta
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

DEFAULT_URL = "https://scheduler-api-test.nomadia-app.com/api"
KEY_PORTAL = "https://scheduler-api-test.nomadia-app.com/dashboard/cles-api"
TEMPLATE_DAY = "2026-12-07"  # remplacé par le prochain jour ouvré quand --template écrit les modèles

# Modèles par défaut : des adresses postales (lieux publics réels : mairies d'Île-de-France).
TEMPLATE_JOBS = """id;adresse;duree_min;fenetre_debut;fenetre_fin;competences;priorite;technicien_impose;debut_impose;retard_autorise;tot;decoupable
JOB-1;26 avenue André Morizet, 92100 Boulogne-Billancourt;30;2026-12-07 08:00;2026-12-07 18:00;;;;;;;
JOB-2;31 rue Péclet, 75015 Paris;60;2026-12-07 09:00;2026-12-07 12:00;electrical;high;;;non;oui;
JOB-3;2 place Victor Hugo, 93200 Saint-Denis;45;2026-12-07 08:00;2026-12-07 17:00;;low;;;oui;;
JOB-4;Place Jean Jaurès, 93100 Montreuil;30;2026-12-07 13:00;2026-12-07 17:00;;;;;;;
"""
TEMPLATE_RESOURCES = """id;depart_adresse;debut_shift;fin_shift;arrivee_adresse;competences;pause_debut;pause_fin;pause_duree_min;cout_niveau
RES-1;Place de l'Hôtel de Ville, 75004 Paris;2026-12-07 08:00;2026-12-07 18:00;;electrical;2026-12-07 12:00;2026-12-07 13:30;45;standard
RES-2;Place de l'Hôtel de Ville, 75004 Paris;2026-12-07 08:00;2026-12-07 18:00;;;2026-12-07 12:00;2026-12-07 13:30;45;
"""
# Mêmes modèles avec des coordonnées GPS (--gps) : pour qui a déjà latitude/longitude.
TEMPLATE_JOBS_GPS = """id;latitude;longitude;duree_min;fenetre_debut;fenetre_fin;competences;priorite;technicien_impose;debut_impose;retard_autorise;tot;decoupable
JOB-1;48.8738;2.2950;30;2026-12-07 08:00;2026-12-07 18:00;;;;;;;
JOB-2;48.8462;2.3372;60;2026-12-07 09:00;2026-12-07 12:00;electrical;high;;;non;oui;
JOB-3;48.9000;2.4000;45;2026-12-07 08:00;2026-12-07 17:00;;low;;;oui;;
"""
TEMPLATE_RESOURCES_GPS = """id;depart_latitude;depart_longitude;debut_shift;fin_shift;arrivee_latitude;arrivee_longitude;competences;pause_debut;pause_fin;pause_duree_min;cout_niveau
RES-1;48.8566;2.3522;2026-12-07 08:00;2026-12-07 18:00;;;electrical;2026-12-07 12:00;2026-12-07 13:30;45;standard
RES-2;48.8566;2.3522;2026-12-07 08:00;2026-12-07 18:00;;;;2026-12-07 12:00;2026-12-07 13:30;45;
"""
YES = {"oui", "o", "yes", "y", "true", "1", "x"}
NO = {"non", "n", "no", "false", "0"}
GOALS = ("minimize_travel", "minimize_resources", "maximize_on_time_starts", "balance_workload")
# (fichier, colonne adresse, colonne latitude, colonne longitude)
ADDRESS_COLUMNS = (("jobs.csv", "adresse", "latitude", "longitude"),
                   ("resources.csv", "depart_adresse", "depart_latitude", "depart_longitude"),
                   ("resources.csv", "arrivee_adresse", "arrivee_latitude", "arrivee_longitude"))
BATCH = 100          # adresses max par appel /v1/geocode
SCORE_MIN = 70.0     # score (0-100) en dessous duquel une position est jugée trop incertaine
COARSE = {"CITY", "CITY+POSTCODE"}  # positions approximatives : signalées, non bloquantes
FICTIVE_FLAG = "_fictif_"


class CsvError(Exception):
    pass


class GeocodeError(CsvError):
    """Géocodage impossible ou insuffisant : le message dit quoi faire, ligne par ligne."""


def read_rows(path):
    text = Path(path).read_text(encoding="utf-8-sig")
    sample = text[:2000]
    delim = ";" if sample.count(";") > sample.count(",") else ","
    rows = list(csv.DictReader(text.splitlines(), delimiter=delim))
    return [{(k or "").strip().lower(): (v or "").strip() for k, v in r.items()} for r in rows]


def need(row, cols, where):
    for c in cols:
        if not row.get(c):
            raise CsvError(f"{where}: colonne obligatoire « {c} » vide (ligne {row.get('id') or '?'})")


def num(row, col, where):
    try:
        return float(row[col].replace(",", "."))
    except ValueError:
        raise CsvError(f"{where}: « {col} » = « {row[col]} » n'est pas un nombre (ligne {row.get('id')})") from None


# Fuseaux : l'API ne convertit rien, chaque date doit porter SON décalage (heure d'été comprise).
# Par défaut, les heures du CSV sont l'heure légale française (Europe/Paris) : +01:00 l'hiver, +02:00 l'été.
DEFAULT_TZ = "Europe/Paris"
_EU_BASE = {"Europe/Paris": 1, "Europe/Brussels": 1, "Europe/Luxembourg": 1, "Europe/Madrid": 1, "Europe/Berlin": 1,
            "Europe/Rome": 1, "Europe/Amsterdam": 1, "Europe/Zurich": 1, "Europe/Monaco": 1, "Europe/Vienna": 1,
            "Europe/Warsaw": 1, "Europe/Prague": 1, "Europe/Stockholm": 1, "Europe/Copenhagen": 1, "Europe/Oslo": 1,
            "Europe/London": 0, "Europe/Dublin": 0, "Europe/Lisbon": 0, "Europe/Athens": 2, "Europe/Helsinki": 2,
            "Europe/Bucharest": 2, "Europe/Sofia": 2}


def _last_sunday(year, month):
    import calendar
    d = max(w[6] for w in calendar.monthcalendar(year, month) if w[6])
    return d


def _eu_offset_hours(local, base):
    """Règle de l'heure d'été européenne : du dernier dimanche de mars au dernier dimanche d'octobre."""
    y = local.year
    start = local.replace(month=3, day=_last_sunday(y, 3), hour=2, minute=0, second=0)
    end = local.replace(month=10, day=_last_sunday(y, 10), hour=3, minute=0, second=0)
    return base + (1 if start <= local < end else 0)


def offset_for(local_iso, tz):
    """Décalage « +HH:MM » de la date locale `local_iso` (sans offset) dans le fuseau `tz` (nom IANA ou +HH:MM)."""
    import re as _re
    from datetime import datetime as _dt
    if _re.fullmatch(r"[+-]\d{2}:\d{2}|Z", tz):
        return tz
    local = _dt.fromisoformat(local_iso)
    try:
        from zoneinfo import ZoneInfo
        off = local.replace(tzinfo=ZoneInfo(tz)).utcoffset()
        minutes = int(off.total_seconds() // 60)
    except Exception:  # zoneinfo sans base de fuseaux (Windows sans tzdata) : règle européenne intégrée
        if tz not in _EU_BASE:
            raise CsvError(f"fuseau « {tz} » inconnu sur ce poste : `pip install tzdata`, ou donner un décalage fixe "
                           f"(--tz +01:00)") from None
        minutes = _eu_offset_hours(local, _EU_BASE[tz]) * 60
    sign = "+" if minutes >= 0 else "-"
    return f"{sign}{abs(minutes) // 60:02d}:{abs(minutes) % 60:02d}"


def dt(value, tz, where):
    v = value.strip().replace(" ", "T")
    if len(v) == 16:
        v += ":00"
    if "T" not in v:
        raise CsvError(f"{where}: date « {value} » invalide (attendu 2026-12-07 08:00)")
    if not (v.endswith("Z") or "+" in v[10:] or "-" in v[10:]):
        try:
            v += offset_for(v, tz)
        except ValueError:
            raise CsvError(f"{where}: date « {value} » invalide (attendu 2026-12-07 08:00)") from None
    return v


def flag(row, col):
    v = row.get(col, "").lower()
    return True if v in YES else (False if v in NO else None)


# ---------------------------------------------------------------- géocodage

def has_coords(row, lat, lng):
    return bool(row.get(lat)) and bool(row.get(lng))


# Compléments qui gênent le géocodage (bâtiment, appartement, boîte postale…) : retirés avant l'envoi, gardés dans le
# CSV. Une adresse avec complément peut sinon être ramenée au centre de la ville.
_VOIE = re.compile(r"\d+\s*(?:bis|ter|[a-d])?,?\s+(?:rue|av\.?|avenue|bd|boulevard|chemin|ch\.|place|pl\.|all[ée]e|impasse|"
                   r"imp\.|route|rte|quai|cours|square|sq\.|passage|voie|sentier|faubourg|rond-point|esplanade|promenade)\b",
                   re.I)
# Morceau entier (entre virgules, sans numéro de voie) qui n'est qu'un complément.
_COMP_SEG = re.compile(r"^(?:b[aâ]t(?:iment)?\b|appt?\b|appartement|apt\b|[ée]tage|\d+\s*(?:e|er|[èe]me)\s+[ée]tage|"
                       r"esc(?:alier)?\b|porte\b|entr[ée]e\b|r[ée]sidence|r[ée]s\.|immeuble|imm\.|tour\b|"
                       r"lot(?:issement)?\b|logement|log\.|bo[iî]te\s+postale|bp\b|cs\b|tsa\b|chez\b|c/o\b)", re.I)
# Dans la même ligne que la voie : seulement les compléments sans ambiguïté (jamais « Tour », « Porte », « Lot »,
# qui sont aussi des noms de rue).
_COMP_INLINE = re.compile(r"\s+(?:b[aâ]t(?:iment)?\b\.?\s*[\w-]{1,3}|(?:appt|apt|appartement)\b\.?\s*n?°?\s*[\w-]{1,5}|"
                          r"\d+\s*(?:e|er|[èe]me)\s+[ée]tage|[ée]tage\s*\d+|esc(?:alier)?\b\.?\s*\w{1,3}|"
                          r"bp\s*\d+|cs\s*\d+|tsa\s*\d+)(?=\s|,|$)", re.I)
_CEDEX = re.compile(r"\s+cedex(?:\s+\d+)?\b", re.I)


def strip_complement(line):
    """Retire d'une ligne d'adresse les compléments (« Bât. B », « Appt 12 », « Résidence Les Lilas », « BP 12 »).
    Un morceau entre virgules qui n'est qu'un complément disparaît ; dans le morceau qui porte la voie, seuls les
    compléments sans ambiguïté sont retirés. « lieu-dit » est retiré, le nom du lieu-dit gardé. Jamais de ligne vide."""
    parts = [p.strip() for p in line.split(",") if p.strip()]
    has_voie = any(_VOIE.search(p) for p in parts)
    kept = []
    for p in parts:
        q = re.sub(r"^lieu[- ]dit\s+", "", p, flags=re.I)
        if has_voie and not _VOIE.search(q) and _COMP_SEG.match(q):
            continue
        q = " ".join(_COMP_INLINE.sub("", " " + q).split()) or q
        kept.append(q)
    return ", ".join(kept) or line


def split_address(text, country="FR"):
    """« 26 avenue André Morizet, 92100 Boulogne-Billancourt » -> champs GeocodeAddress de l'API."""
    t = " ".join(text.replace("\n", " ").split())
    m = re.match(r"^(?P<line>.*?)[,\s]+(?P<cp>\d{5})\s+(?P<city>[^,]+?)(?:\s*,\s*(?P<country>[A-Za-z][A-Za-z .'-]+))?$", t)
    if m and m.group("line").strip(" ,"):
        out = {"address_line": strip_complement(m.group("line").strip(" ,")), "post_code": m.group("cp"),
               "city": _CEDEX.sub("", m.group("city")).strip()}
    else:
        m2 = re.match(r"^(?P<cp>\d{5})\s+(?P<city>.+)$", t)
        out = {"post_code": m2.group("cp"), "city": m2.group("city").strip()} if m2 else {"address_line": t}
    if country:
        out["country_code"] = country
    return out


def cache_key(text, country="FR"):
    return f"{country}|" + " ".join(text.lower().replace(",", " ").split())


def geocode_cost(n):
    """Crédits pour n adresses : lots de 100, 1 crédit par tranche de 10 dans chaque lot."""
    return sum(math.ceil(min(BATCH, n - i) / 10) for i in range(0, n, BATCH))


def pending_addresses(jobs_rows, res_rows):
    """Lignes dont le lieu est une adresse sans coordonnées. Ligne = numéro dans le fichier (en-tête = 1)."""
    out = []
    for fname, acol, lat, lng in ADDRESS_COLUMNS:
        rows = jobs_rows if fname == "jobs.csv" else res_rows
        for i, r in enumerate(rows):
            if r.get(acol) and not has_coords(r, lat, lng):
                out.append({"file": fname, "line": i + 2, "id": r.get("id") or "?", "column": acol,
                            "lat": lat, "lng": lng, "address": r[acol], "row": r})
    return out


def load_cache(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return data if isinstance(data.get("adresses"), dict) else {"version": 1, "adresses": {}}
    except (OSError, ValueError, AttributeError):
        return {"version": 1, "adresses": {}}


def save_cache(path, cache):
    Path(path).write_text(json.dumps(cache, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _post(base, path, key, body, timeout=60):
    """Appel HTTP (une nouvelle tentative sur 502/504/réseau) ; isolé pour être remplacé dans les tests."""
    import live_check
    return live_check.post(base, path, key, body, timeout)


def _http_hint(status, body):
    code = (body or {}).get("code") or ""
    if status == 0:
        return f"serveur injoignable ({(body or {}).get('details', 'réseau')}) : vérifie ta connexion ou ton proxy, puis relance"
    if status == 401:
        return ("clé refusée (401 invalid_api_key) : recopie la clé de TEST depuis " + KEY_PORTAL
                + " dans NOMADIA_TEST_API_KEY, puis relance")
    if status == 402:
        return "plus de crédits sur le compte de test (402 " + code + ") : recharge-les sur le portail, ou relance avec --demo"
    if status == 403:
        return f"compte bloqué ou essai terminé (403 {code}) : contacte Nomadia"
    if code == "geocoding_unavailable":
        return ("service de géocodage indisponible (502 geocoding_unavailable, aucun crédit débité) : relance plus tard, "
                "ou remplis les colonnes latitude/longitude")
    if status == 400 and (body or {}).get("addresses"):
        return ("adresse(s) incomplète(s) (400) : chaque adresse doit avoir au moins une rue, une ville ou un code postal ; "
                f"lignes concernées : {str(body['addresses'])[:200]}")
    return f"HTTP {status} {code} {str((body or {}).get('details') or (body or {}).get('error') or '')[:200]}".strip()


def ask_confirmation(n, cost, yes=False, stream=None):
    """Confirmation avant de dépenser des crédits : --yes, sinon question au clavier (refus si pas de clavier)."""
    stream = stream or sys.stderr
    if yes:
        return True
    if not sys.stdin or not sys.stdin.isatty():
        print(f"Confirmation nécessaire : relance avec --yes pour géocoder {n} adresse(s) ({cost} crédit(s)).", file=stream)
        return False
    try:
        return input(f"Géocoder {n} adresse(s) pour {cost} crédit(s) sur le compte de TEST ? [o/N] ").strip().lower() in YES
    except EOFError:
        return False


def no_key_message():
    return ("Des lieux sont des adresses postales : il faut les géocoder, et la clé de test est absente "
            "(variable NOMADIA_TEST_API_KEY).\nTrois possibilités :\n"
            f"  1. crée une clé de TEST sur {KEY_PORTAL}, puis\n"
            "       export NOMADIA_TEST_API_KEY=\"…\"            (PowerShell : $env:NOMADIA_TEST_API_KEY=\"…\")\n"
            "     et relance la même commande ;\n"
            "  2. ou remplis les colonnes latitude/longitude (depart_latitude/depart_longitude…) à la place des adresses ;\n"
            "  3. ou relance avec --demo : positions FICTIVES calculées par le simulateur local (gratuit, sans clé),\n"
            "     pour voir le parcours en entier — le plan ne vaut rien tant que les positions sont fictives.")


def geocode_rows(jobs_rows, res_rows, *, cache_path=None, demo=False, yes=False, score_min=SCORE_MIN,
                 country="FR", confirm=None, base=None, log=None):
    """Remplit latitude/longitude des lignes qui n'ont qu'une adresse. Modifie les lignes en place.

    Retourne un rapport {addresses, from_cache, geocoded, credits, fictive, coarse}. Lève GeocodeError
    (sans rien modifier) si une adresse est introuvable, trop incertaine, ou si le géocodage n'est pas possible.
    """
    log = log or (lambda msg: print(msg, file=sys.stderr))
    pend = pending_addresses(jobs_rows, res_rows)
    report = {"addresses": 0, "from_cache": 0, "geocoded": 0, "credits": 0, "fictive": False, "coarse": []}
    if not pend:
        return report
    uniq = {}
    for p in pend:
        uniq.setdefault(cache_key(p["address"], country), p["address"])
    report["addresses"] = len(uniq)
    results = {}

    if demo:
        import sandbox_server
        for k, text in uniq.items():
            results[k] = sandbox_server._fake_geocode(split_address(text, country))
        report["fictive"] = True
        log(f"Géocodage SIMULÉ de {len(uniq)} adresse(s) (--demo) : positions FICTIVES, gratuit, rien n'est envoyé.")
    else:
        base = (base or os.environ.get("NOMADIA_BASE_URL") or DEFAULT_URL).rstrip("/")
        cache = load_cache(cache_path) if cache_path else {"version": 1, "adresses": {}}
        for k in uniq:
            hit = cache["adresses"].get(k)
            if hit and hit.get("base") == base:
                results[k] = hit
        report["from_cache"] = len(results)
        todo = [k for k in uniq if k not in results]
        if todo:
            key = os.environ.get("NOMADIA_TEST_API_KEY")
            if not key:
                raise GeocodeError(no_key_message())
            cost = geocode_cost(len(todo))
            log(f"Géocodage : {len(uniq)} adresse(s) différente(s), {report['from_cache']} déjà en cache, "
                f"{len(todo)} à géocoder → {cost} crédit(s) (1 par lot de 10), environnement de TEST.")
            ok = (confirm or (lambda n, c: ask_confirmation(n, c, yes)))(len(todo), cost)
            if not ok:
                raise GeocodeError("Géocodage annulé : aucun crédit dépensé, aucun payload écrit. "
                                   "Relance avec --yes pour confirmer, ou avec --demo pour des positions fictives.")
            for start in range(0, len(todo), BATCH):
                chunk = todo[start:start + BATCH]
                body = {"addresses": [dict(split_address(uniq[k], country), id=f"A{j + 1}") for j, k in enumerate(chunk)]}
                status, data = _post(base, "/v1/geocode", key, body, 60)
                if status != 200 or not isinstance((data or {}).get("results"), list):
                    raise GeocodeError(f"Géocodage refusé ({_http_hint(status, data)}). "
                                       f"Les {report['geocoded']} adresse(s) déjà géocodée(s) sont gardées en cache : "
                                       "relancer ne les repaiera pas.")
                by_id = {r.get("id"): r for r in data["results"] if isinstance(r, dict)}
                for j, k in enumerate(chunk):
                    r = by_id.get(f"A{j + 1}") or (data["results"][j] if j < len(data["results"]) else {"found": False})
                    entry = {"found": bool(r.get("found")), "latitude": r.get("latitude"), "longitude": r.get("longitude"),
                             "score": r.get("score"), "quality": r.get("quality"), "address": uniq[k], "base": base}
                    results[k] = entry
                    cache["adresses"][k] = entry
                report["geocoded"] += len(chunk)
                report["credits"] += (data.get("usage") or {}).get("credits_consumed", geocode_cost(len(chunk)))
                if cache_path:
                    save_cache(cache_path, cache)  # après chaque lot : rien de payé n'est perdu
        else:
            log(f"Géocodage : {len(uniq)} adresse(s), toutes déjà en cache ({Path(cache_path).name if cache_path else 'cache'}) : 0 crédit.")

    problems = []
    for p in pend:
        r = results[cache_key(p["address"], country)]
        score = r.get("score")
        if not r.get("found") or r.get("latitude") is None or r.get("longitude") is None:
            problems.append((p, "introuvable"))
        elif not demo and score is not None and float(score) < score_min:
            problems.append((p, f"position incertaine (score {float(score):.0f}/100, qualité {r.get('quality') or '?'})"))
        elif not demo and str(r.get("quality") or "").upper() in COARSE:
            report["coarse"].append(f"{p['file']} ligne {p['line']} ({p['id']}) : « {p['address']} » "
                                    f"localisée seulement au niveau {r.get('quality')}")
    if problems:
        lines = [f"  - {p['file']} ligne {p['line']} ({p['id']}), colonne {p['column']} : « {p['address']} » → {why}"
                 for p, why in problems]
        raise GeocodeError(f"{len(problems)} adresse(s) à corriger — aucun payload écrit (il serait faux) :\n"
                           + "\n".join(lines)
                           + "\nCorrige ces lignes (numéro, rue, code postal, ville) ou remplis leurs colonnes "
                             "latitude/longitude, puis relance : les adresses déjà trouvées sont en cache, elles ne "
                             "seront pas repayées.")
    for p in pend:
        r = results[cache_key(p["address"], country)]
        p["row"][p["lat"]] = str(r["latitude"])
        p["row"][p["lng"]] = str(r["longitude"])
        if demo:
            p["row"][FICTIVE_FLAG + p["lat"]] = "1"
    return report


# ---------------------------------------------------------------- conversion

def _unresolved(row, acol, lat, lng, where):
    if row.get(acol) and not has_coords(row, lat, lng):
        raise CsvError(f"{where}: ligne {row.get('id') or '?'} : « {acol} » n'est pas encore géocodée — lance "
                       "`nomadia convert` (géocodage automatique) ou remplis latitude/longitude")


def build(jobs_rows, res_rows, tz=DEFAULT_TZ, goal=None):
    locations, loc_ids = [], {}

    def loc(lat, lng, prefix):
        key = (round(lat, 6), round(lng, 6))
        if key not in loc_ids:
            loc_ids[key] = f"{prefix}-{len(loc_ids) + 1}"
            locations.append({"id": loc_ids[key], "latitude": lat, "longitude": lng})
        return loc_ids[key]

    def prefix(row, lat):
        return "FICTIF" if row.get(FICTIVE_FLAG + lat) else "LOC"

    resources = []
    for r in res_rows:
        w = "resources.csv"
        _unresolved(r, "depart_adresse", "depart_latitude", "depart_longitude", w)
        _unresolved(r, "arrivee_adresse", "arrivee_latitude", "arrivee_longitude", w)
        need(r, ("id", "depart_latitude", "depart_longitude", "debut_shift", "fin_shift"), w)
        start = loc(num(r, "depart_latitude", w), num(r, "depart_longitude", w), prefix(r, "depart_latitude"))
        end = start
        if r.get("arrivee_latitude") and r.get("arrivee_longitude"):
            end = loc(num(r, "arrivee_latitude", w), num(r, "arrivee_longitude", w), prefix(r, "arrivee_latitude"))
        shift = {"start": dt(r["debut_shift"], tz, w), "end": dt(r["fin_shift"], tz, w)}
        if r.get("pause_debut") and r.get("pause_fin") and r.get("pause_duree_min"):
            shift["breaks"] = [{"earliest_start": dt(r["pause_debut"], tz, w), "latest_start": dt(r["pause_fin"], tz, w),
                                "duration": f"PT{int(float(r['pause_duree_min']))}M"}]
        res = {"id": r["id"], "start_location_id": start, "end_location_id": end, "shifts": [shift]}
        if r.get("competences"):
            res["skills"] = [s.strip() for s in r["competences"].split("|") if s.strip()]
        if r.get("cout_niveau"):
            res["cost_level"] = r["cout_niveau"]
        resources.append(res)

    jobs = []
    for r in jobs_rows:
        w = "jobs.csv"
        _unresolved(r, "adresse", "latitude", "longitude", w)
        need(r, ("id", "latitude", "longitude", "duree_min", "fenetre_debut", "fenetre_fin"), w)
        tw = {"earliest_start": dt(r["fenetre_debut"], tz, w), "latest_start": dt(r["fenetre_fin"], tz, w)}
        if flag(r, "retard_autorise") is True:
            tw["late_start"] = "allowed"
        if flag(r, "tot") is True:
            tw["start_preference"] = "earliest"
        job = {"id": r["id"], "location_id": loc(num(r, "latitude", w), num(r, "longitude", w), prefix(r, "latitude")),
               "duration": f"PT{int(round(num(r, 'duree_min', w)))}M", "time_window": tw}
        if r.get("competences"):
            job["required_skills"] = [s.strip() for s in r["competences"].split("|") if s.strip()]
        if r.get("priorite"):
            job["priority"] = r["priorite"]
        if r.get("technicien_impose"):
            job["fixed_resource_id"] = r["technicien_impose"]
        if r.get("debut_impose"):
            job["fixed_start"] = dt(r["debut_impose"], tz, w)
        if flag(r, "decoupable") is True:
            job["split_allowed"] = True
        jobs.append(job)

    payload = {}
    if goal:
        payload["optimization_goal"] = goal
    payload.update({"locations": locations, "jobs": jobs, "resources": resources})
    return payload


def next_workday(today=None):
    d = (today or date.today()) + timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d.isoformat()


def write_templates(folder, gps=False, only_missing=False):
    """Écrit les CSV modèles (dates = prochain jour ouvré). Retourne la liste des fichiers écrits."""
    d = Path(folder)
    d.mkdir(parents=True, exist_ok=True)
    day = next_workday()
    written = []
    for name, text in (("jobs.csv", TEMPLATE_JOBS_GPS if gps else TEMPLATE_JOBS),
                       ("resources.csv", TEMPLATE_RESOURCES_GPS if gps else TEMPLATE_RESOURCES)):
        if only_missing and (d / name).exists():
            continue
        (d / name).write_text(text.replace(TEMPLATE_DAY, day), encoding="utf-8")
        written.append(d / name)
    return written


def convert(jobs_csv, resources_csv, *, tz=DEFAULT_TZ, goal=None, demo=False, yes=False, score_min=SCORE_MIN,
            country="FR", confirm=None, log=None):
    """Lecture + géocodage éventuel + conversion. Retourne (payload, rapport de géocodage)."""
    jobs_rows, res_rows = read_rows(jobs_csv), read_rows(resources_csv)
    if not jobs_rows:
        raise CsvError(f"{jobs_csv} : aucune intervention (une ligne par intervention sous l'en-tête)")
    if not res_rows:
        raise CsvError(f"{resources_csv} : aucun technicien (une ligne par technicien sous l'en-tête)")
    report = geocode_rows(jobs_rows, res_rows, cache_path=Path(jobs_csv).parent / ".geocache.json", demo=demo,
                          yes=yes, score_min=score_min, country=country, confirm=confirm, log=log)
    return build(jobs_rows, res_rows, tz, goal), report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("jobs_csv", nargs="?")
    ap.add_argument("resources_csv", nargs="?")
    ap.add_argument("-o", "--output")
    ap.add_argument("--tz", default=DEFAULT_TZ,
                    help="fuseau des heures du CSV : nom (Europe/Paris, défaut ; heure d'été gérée) ou décalage fixe (+01:00)")
    ap.add_argument("--goal", choices=GOALS)
    ap.add_argument("--template", metavar="DOSSIER", help="écrit jobs.csv et resources.csv d'exemple dans ce dossier")
    ap.add_argument("--gps", action="store_true", help="avec --template : modèles en latitude/longitude au lieu d'adresses")
    ap.add_argument("--demo", action="store_true", help="géocodage simulé en local : positions FICTIVES, sans clé")
    ap.add_argument("--yes", action="store_true", help="confirme le géocodage payant sans poser la question")
    ap.add_argument("--score-min", type=float, default=SCORE_MIN, help="score minimal accepté (0-100, défaut 70)")
    ap.add_argument("--pays", default="FR", help="code pays des adresses (défaut FR)")
    a = ap.parse_args(argv)

    if a.template:
        files = write_templates(a.template, gps=a.gps)
        d = Path(a.template)
        print(f"Écrit {files[0]} et {files[1]} — remplace par tes données "
              f"({'coordonnées GPS' if a.gps else 'adresses postales ou latitude/longitude'}), puis :\n"
              f"  python3 scripts/csv_to_payload.py {d / 'jobs.csv'} {d / 'resources.csv'} -o payload.json\n"
              f"  python3 scripts/doctor.py payload.json\n"
              f"ou tout en une commande : nomadia essai {d}")
        return 0
    if not (a.jobs_csv and a.resources_csv):
        ap.print_help()
        return 2
    try:
        payload, rep = convert(a.jobs_csv, a.resources_csv, tz=a.tz, goal=a.goal, demo=a.demo, yes=a.yes,
                               score_min=a.score_min, country=a.pays)
    except GeocodeError as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        return 1
    except (CsvError, OSError) as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        return 1
    for c in rep["coarse"]:
        print(f"[WARN] {c} : vérifie-la", file=sys.stderr)
    if rep["fictive"]:
        print("⚠️  POSITIONS FICTIVES (--demo) : les lieux FICTIF-n du payload ne sont PAS tes adresses. "
              "Pour un vrai plan : clé de test (NOMADIA_TEST_API_KEY) puis relance sans --demo.", file=sys.stderr)
    out = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    if a.output:
        Path(a.output).write_text(out, encoding="utf-8")
        print(f"Écrit {a.output} : {len(payload['jobs'])} jobs, {len(payload['resources'])} ressources, "
              f"{len(payload['locations'])} lieux. Prochaine étape : nomadia doctor (ou python scripts/doctor.py) {a.output}", file=sys.stderr)
    else:
        sys.stdout.write(out)
    return 0


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents, emojis)
        getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")
    sys.exit(main())
