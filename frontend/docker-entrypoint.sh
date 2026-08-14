#!/bin/sh
set -e

# Load runtime variables from .env if present in container web root.
# Parse safely and strip CRLF to avoid "/.../.e: not found" errors.
if [ -f /usr/share/nginx/html/.env ]; then
  while IFS= read -r line || [ -n "$line" ]; do
    line="$(printf '%s' "$line" | tr -d '\r')"
    case "$line" in
      ''|\#*) continue
        ;;
      *=*)
        key="${line%%=*}"
        val="${line#*=}"
        # Do not override runtime environment variables passed by Docker/Swarm.
        eval "existing=\${$key-}"
        if [ -z "$existing" ]; then
          export "$key=$val"
        fi
        ;;
    esac
  done < /usr/share/nginx/html/.env
fi

# Allow compose/runtime to pass either API_URL or VITE_API_URL.
# Priority: API_URL > VITE_API_URL > default.
export API_URL="${API_URL:-${VITE_API_URL:-http://localhost:8000/api}}"
# Approval gate: prefer values already loaded from .env / compose; default OFF.
export APPROVAL_ENABLED="${APPROVAL_ENABLED:-${VITE_APPROVAL_ENABLED:-false}}"
export VITE_APPROVAL_ENABLED="${VITE_APPROVAL_ENABLED:-$APPROVAL_ENABLED}"
# Heal-proof flags: pass through from .env / compose (empty if unset).
export VITE_HEAL_PROOF_ENABLED="${VITE_HEAL_PROOF_ENABLED:-}"
export VITE_LAUNCH_HEAL_PROOF_ENABLED="${VITE_LAUNCH_HEAL_PROOF_ENABLED:-}"
export VITE_GTM_HEAL_PROOF_ENABLED="${VITE_GTM_HEAL_PROOF_ENABLED:-}"
export VITE_AEP_HEAL_PROOF_ENABLED="${VITE_AEP_HEAL_PROOF_ENABLED:-}"

# Generate runtime env.js from template using container environment variables
envsubst < /usr/share/nginx/html/env.template.js > /usr/share/nginx/html/env.js

# Start nginx in foreground
exec nginx -g 'daemon off;'
