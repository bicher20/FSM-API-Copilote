#!/usr/bin/env bash
# Appel du Scheduler API Nomadia (v1) en ligne de commande — curl (+ jq si présent, pour un résumé lisible).
# Environnement de TEST par défaut. Clé : variable NOMADIA_TEST_API_KEY (jamais dans un script versionné).
# Usage : ./nomadia.sh payload.json            (réponse complète enregistrée dans payload.response.json)
#         ./nomadia.sh --geocode adresses.json  ({"addresses":[…]})
set -uo pipefail
BASE="${NOMADIA_BASE_URL:-https://scheduler-api-test.nomadia-app.com/api}"; BASE="${BASE%/}"
path="/v1/schedule"; [ "${1:-}" = "--geocode" ] && { path="/v1/geocode"; shift; }
file="${1:?usage : nomadia.sh [--geocode] fichier.json}"
[ -n "${NOMADIA_TEST_API_KEY:-}" ] || { echo "ERREUR — HTTP 0 code=no_key"; exit 2; }
out="${file%.json}.response.json"
for attempt in 1 2; do   # une seule nouvelle tentative, sur 502/504/réseau
  status=$(curl -sS -o "$out" -w '%{http_code}' --max-time 90 -X POST "$BASE$path" \
           -H "Content-Type: application/json" -H "x-api-key: $NOMADIA_TEST_API_KEY" --data-binary "@$file") || status=000
  case "$status" in 502|504|000) [ "$attempt" = 1 ] && { sleep 1; continue; } ;; esac
  break
done
get() { if command -v jq >/dev/null; then jq -r "$1" "$out"; else grep -o "\"$2\"[^,}]*" "$out" | head -1 | sed 's/.*: *"\{0,1\}\([^"]*\)"\{0,1\}/\1/'; fi; }
if [ "$status" = 200 ]; then
  if [ "$path" = "/v1/schedule" ]; then
    echo "OK — jobs planifiés : $(get .summary.jobs_allocated jobs_allocated)/$(get .summary.jobs_submitted jobs_submitted) ; crédits : $(get .usage.credits_consumed credits_consumed)"
  else
    echo "OK — géocodage : réponse dans $out"
  fi
else
  echo "ERREUR — HTTP $status code=$( [ -s "$out" ] && get .code code )"; exit 1
fi
