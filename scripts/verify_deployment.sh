#!/usr/bin/env bash
# =============================================================================
# verify_deployment.sh — smoke-test the deployed House Price Predictor stack
# =============================================================================
#
# Checks every link in the chain that must be green for the site to work:
#
#   1. FastAPI backend  : GET  $API/health          -> 200 + "healthy"
#   2. POST endpoint    : POST $API/predict         -> 200 + predicted_price
#   3. Method safety    : GET  $API/predict         -> 405 (POST-only, by design)
#   4. Vercel frontend  : GET  $SITE/               -> 200 HTML (SPA served)
#   5. Vercel /api proxy: GET  $SITE/api/health     -> 200 + "healthy"
#                         POST $SITE/api/predict    -> 200 + predicted_price
#
# USAGE
#   bash scripts/verify_deployment.sh https://your-api.onrender.com
#   bash scripts/verify_deployment.sh https://your-api.onrender.com https://your-site.vercel.app
#
set -uo pipefail

API="${1:-}"
SITE="${2:-}"

if [[ -z "$API" ]]; then
  echo "usage: bash scripts/verify_deployment.sh <API_BASE_URL> [FRONTEND_URL]"
  echo "  e.g. bash scripts/verify_deployment.sh https://house-price-predictor-api.onrender.com https://house-price-predictor.vercel.app"
  exit 2
fi
API="${API%/}"
SITE="${SITE%/}"

PASS=0; FAIL=0
ok()   { printf '  \033[1;32mPASS\033[0m  %s\n' "$1"; PASS=$((PASS+1)); }
bad()  { printf '  \033[1;31mFAIL\033[0m  %s\n' "$1"; FAIL=$((FAIL+1)); }
note() { printf '\033[1;36m[check]\033[0m %s\n' "$1"; }

PAYLOAD='{"location":"Whitefield","size":"2 BHK","furnishingstatus":"Semi-Furnished","total_sqft":1200,"floor":"2 out of 5","bathrooms":2,"balcony":1,"car_parking":1}'

health_check() { # $1=label $2=url -> sets BODY/STATUS
  BODY="$(curl -fsS --max-time 90 -w '\n%{http_code}' "$2" 2>/dev/null || echo $'\n000')"
  STATUS="${BODY##*$'\n'}"
  BODY="${BODY%$'\n'*}"
}

predict_check() { # $1=label $2=url
  BODY="$(curl -fsS --max-time 90 -X POST -H 'Content-Type: application/json' -d "$PAYLOAD" -w '\n%{http_code}' "$2" 2>/dev/null || echo $'\n000')"
  STATUS="${BODY##*$'\n'}"
  BODY="${BODY%$'\n'*}"
}

method_check() { # $1=label $2=url $3=expected
  STATUS="$(curl -s -o /dev/null --max-time 90 -w '%{http_code}' "$2" || echo 000)"
  [[ "$STATUS" == "$3" ]] && ok "$1 -> $STATUS" || bad "$1 -> $STATUS (expected $3)"
}

printf '\nHouse Price Predictor — deployment verification\n'
printf 'API : %s\n' "$API"
printf 'SITE: %s\n' "${SITE:-<not provided>}"

# ---------------------------------------------------------------- backend API
note "FastAPI backend ($API)"
health_check "" "$API/health"
if [[ "$STATUS" == "200" && "$BODY" == *'"status":"healthy"'* ]]; then
  ok "GET /health -> 200 healthy"
else
  bad "GET /health -> $STATUS (${BODY:0:120})"
  echo '       The frontend can never go green until this is 200 {"status":"healthy",...}.'
  echo '       Free-tier services sleep: open the URL once in a browser, wait ~60s, rerun.'
fi

predict_check "" "$API/predict"
[[ "$STATUS" == "200" && "$BODY" == *'"predicted_price"'* ]] \
  && ok "POST /predict -> 200 prediction returned" \
  || bad "POST /predict -> $STATUS (${BODY:0:120})"

method_check "GET /predict is 405 (POST-only by design)" "$API/predict" 405

# ----------------------------------------------------------------- frontend
if [[ -n "$SITE" ]]; then
  note "Vercel frontend ($SITE)"
  method_check "GET / serves the SPA" "$SITE/" 200

  health_check "" "$SITE/api/health"
  [[ "$STATUS" == "200" && "$BODY" == *'"status"'* ]] \
    && ok "GET /api/health via site proxy -> 200" \
    || { bad "GET /api/health via site proxy -> $STATUS (${BODY:0:120})"
         echo '       Fix: set API_BASE_URL on Vercel to the FastAPI origin and redeploy.'; }

  predict_check "" "$SITE/api/predict"
  [[ "$STATUS" == "200" && "$BODY" == *'"predicted_price"'* ]] \
    && ok "POST /api/predict via site proxy -> 200" \
    || bad "POST /api/predict via site proxy -> $STATUS (${BODY:0:120})"
else
  note "Vercel frontend: skipped (pass the site URL as the 2nd argument)"
fi

printf '\n%s: %d passed, %d failed' "$([[ $FAIL -eq 0 ]] && echo RESULT-ALL-GREEN || echo RESULT-HAS-FAILURES)" "$PASS" "$FAIL"
printf '\nOpen the site and confirm the status strip shows "API online".\n\n'
[[ "$FAIL" -eq 0 ]]
