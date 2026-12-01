#!/usr/bin/env bash
# Update the live site from GitHub (Step 8.7d). Run on your PC:
#   SERVER=ubuntu@203.0.113.10 bash deploy/deploy.sh
# The server pulls master, rebuilds what changed, restarts, and runs migrations (the
# migrate service runs before the API and worker start).
set -euo pipefail
: "${SERVER:?Set SERVER, for example SERVER=ubuntu@203.0.113.10}"

ssh "$SERVER" 'set -euo pipefail
  cd ~/codebase-qa
  git pull --ff-only
  docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
  docker image prune -f
  docker compose -f docker-compose.yml -f docker-compose.prod.yml ps'
