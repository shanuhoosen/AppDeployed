#!/usr/bin/env bash
# Install or update the feedback hub on the VM, as the normal user (no sudo). Run after copying new code:
#   bash ~/apps/feedback-hub/hub/deploy/vm/install.sh
# Both services run as this user (systemd --user), listen on 127.0.0.1 only, and are reached through Caddy.
set -euo pipefail
umask 077
APP=$HOME/apps/feedback-hub/hub
WIDGET=$HOME/apps/feedback-hub/widget
export PATH="$HOME/apps/.node/current/bin:$PATH" NEXT_TELEMETRY_DISABLED=1
[ "$(id -u)" -ne 0 ] || { echo "Run this as your normal user, not root."; exit 1; }
cd "$APP/api"
if [ ! -f .env ]; then
  sed "s/^DB_PASSWORD=.*/DB_PASSWORD=Aa1-$(openssl rand -hex 24)/" "$APP/deploy/vm/env.production" > .env
  chmod 600 .env
  echo "created api/.env"
fi
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q --disable-pip-version-check -r requirements.txt
# The shared widget (from this repo's widget/ folder) is served by the API at /widget.js
mkdir -p static
cp "$WIDGET/src/changecubed-widget.js" static/changecubed-widget.js
.venv/bin/python -m scripts.init_db || echo "NOTE: init_db did not finish (see above). Run it again after setup_root.sh."
cd "$APP/dashboard"
npm ci --no-audit --no-fund --loglevel=error
npm run build
mkdir -p "$HOME/.config/systemd/user"
cp "$APP"/deploy/vm/*.service "$HOME/.config/systemd/user/"
systemctl --user daemon-reload
for u in feedback-hub-api feedback-hub-web; do
  if systemctl --user is-enabled -q $u 2>/dev/null; then systemctl --user restart $u; echo "restarted $u"; fi
done
echo "INSTALLED"
