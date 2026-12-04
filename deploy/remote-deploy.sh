#!/usr/bin/env bash
# Runs ON the server, called by .github/workflows/deploy.yml after the code is unpacked into /opt/ccl-release.
# Syncs the new code into /opt/ccl (keeping .env and backups/), rebuilds and restarts the stack, waits until healthy.
# Database data, uploaded files and certificates live in Docker volumes and are never touched.
#   usage: bash /opt/ccl-release/deploy/remote-deploy.sh <git sha>
set -euo pipefail
RELEASE=/opt/ccl-release
APP=/opt/ccl
SHA="${1:-unknown}"
COMPOSE=(docker compose -f docker-compose.prod.yml)

rsync -a --delete --exclude '.env' --exclude 'backups/' --exclude 'REVISION' "$RELEASE/" "$APP/"
cd "$APP"
"${COMPOSE[@]}" up -d --build --remove-orphans

# Wait for every service with a health check to report healthy (backend, worker, frontend, postgres).
for i in $(seq 1 60); do
  unhealthy=$("${COMPOSE[@]}" ps --format '{{.Service}} {{.Status}}' | grep -E 'starting|unhealthy|Restarting|Exited' || true)
  [ -z "$unhealthy" ] && break
  sleep 5
done
"${COMPOSE[@]}" ps --format '{{.Service}}	{{.Status}}'
if [ -n "$unhealthy" ]; then
  echo "Not healthy after 5 minutes:"; echo "$unhealthy"
  "${COMPOSE[@]}" logs --tail 40 backend worker frontend caddy
  exit 1
fi

echo "$SHA $(date -u +%FT%TZ)" > REVISION
docker image prune -f >/dev/null
echo "Deployed $SHA"
