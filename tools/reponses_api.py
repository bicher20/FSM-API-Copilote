#!/usr/bin/env python3
"""Calcule avec l'API Nomadia (environnement de test) la réponse de chaque payload d'un dossier.

    python tools/reponses_api.py site-extra/scenarios-rdv site/scenarios-rdv https://…/scenarios-rdv/

Écrit <nom>.response.json à côté d'une copie du payload. Une réponse déjà publiée pour le même payload
(même empreinte) est reprise telle quelle : pas de crédit dépensé à chaque reconstruction du site.
"""
import glob
import hashlib
import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "skill", "scripts"))
import build_demo_site as b  # noqa: E402


def digest(p):
    return hashlib.sha256(json.dumps(p, sort_keys=True).encode()).hexdigest()[:16]


def main(src, dst, live):
    os.makedirs(dst, exist_ok=True)
    for f in sorted(glob.glob(os.path.join(src, "*.json"))):
        name = os.path.basename(f)[:-5]
        if name.endswith(".response"):
            continue
        payload = json.load(open(f))
        h = digest(payload)
        resp = None
        try:
            with urllib.request.urlopen(f"{live}{name}.response.json", timeout=30) as r:
                old = json.loads(r.read())
            if old.get("payload_hash") == h:
                resp = old
                print(f"{name} : réponse publiée reprise")
        except Exception:  # noqa: BLE001
            pass
        if resp is None:
            resp = b.call_api(payload, timeout=120)
            resp["payload_hash"] = h
            s = resp.get("summary") or {}
            print(f"{name} : {s.get('jobs_allocated')}/{s.get('jobs_submitted')} planifiés (API)")
        json.dump(resp, open(os.path.join(dst, f"{name}.response.json"), "w"), ensure_ascii=False)


if __name__ == "__main__":
    main(*sys.argv[1:4])
