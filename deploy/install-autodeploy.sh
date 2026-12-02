#!/usr/bin/env bash
# One-time setup of continuous deployment on the server (docs/cd_plan.md). Run from the repo:
#   bash deploy/install-autodeploy.sh
# Safe to run again (for example after the unit files change).
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
STATE="$HOME/codebase-qa-deploy"
TRIGGER="$STATE/trigger"

echo "== Trigger folder (the API container writes here as uid 10001)"
mkdir -p "$TRIGGER"
sudo chown 10001:"$(id -gn)" "$TRIGGER"
sudo chmod 2775 "$TRIGGER"

echo "== The commit running now counts as deployed"
if [ ! -s "$STATE/deployed" ]; then
  git -C "$REPO" rev-parse HEAD > "$STATE/deployed"
fi
cat "$STATE/deployed"

echo "== systemd units"
for unit in codebase-qa-deploy.service codebase-qa-deploy.path codebase-qa-deploy.timer; do
  sed -e "s|@USER@|$USER|g" -e "s|@HOME@|$HOME|g" -e "s|@REPO@|$REPO|g" \
    "$REPO/deploy/systemd/$unit" | sudo tee "/etc/systemd/system/$unit" > /dev/null
done
sudo systemctl daemon-reload
sudo systemctl enable --now codebase-qa-deploy.path codebase-qa-deploy.timer

echo "== What a deploy would do now (dry run)"
DRY_RUN=1 python3 "$REPO/deploy/autodeploy.py"

systemctl --no-pager list-timers codebase-qa-deploy.timer
echo "Done. Next: one manual 'up -d --build' (for the trigger mount and the new Caddy routes),"
echo "then add the webhook in GitHub (deploy/README.md, 'Continuous deployment')."
