#!/usr/bin/env bash
# Write the feedback hub's own block in the Caddy settings. Other sites are not touched. Safe to repeat.
#   sudo bash ~/apps/feedback-hub/hub/deploy/vm/update_web.sh
# Only ports 80/443 (Caddy) face the internet; the API (8040) and dashboard (3040) listen on 127.0.0.1.
set -euo pipefail
CF=${CF:-/etc/caddy/Caddyfile}
new=$(mktemp); trap 'rm -f "$new"' EXIT
python3 - "$CF" > "$new" <<'PY'
import re, sys
BLOCK = """feedback.changecubed.co.za {
	encode zstd gzip
	header Strict-Transport-Security "max-age=31536000"
	request_body {
		max_size 1MiB
	}
	# widget calls from every app, and the widget script itself, go straight to the API
	@api path /v1/* /widget.js /brand/* /health
	handle @api {
		reverse_proxy 127.0.0.1:8040 {
			header_up X-Forwarded-For {remote_host}
			header_up CF-Connecting-IP {remote_host}
		}
	}
	handle {
		reverse_proxy 127.0.0.1:3040 {
			header_up X-Forwarded-For {remote_host}
			header_up CF-Connecting-IP {remote_host}
		}
	}
}
"""
text = open(sys.argv[1], encoding="utf-8").read()
found = re.findall(r"(?ms)^feedback\.changecubed\.co\.za \{\n.*?^\}\n?", text)
if len(found) > 1 or (not found and "feedback.changecubed.co.za" in text):
    sys.exit("The feedback hub block is not in the expected form, so nothing was changed.")
sys.stdout.write(text.replace(found[0], BLOCK) if found else text.rstrip("\n") + "\n\n" + BLOCK)
PY
if cmp -s "$new" "$CF"; then echo "Web settings are already up to date."; exit 0; fi
if ! caddy validate --config "$new" --adapter caddyfile >/dev/null 2>&1; then
  echo "The new web settings did not validate, so nothing was changed."; exit 1
fi
bak="$CF.bak-$(date +%Y%m%d-%H%M%S)"
cp -p "$CF" "$bak"
cat "$new" > "$CF"
if ! systemctl reload caddy; then
  cat "$bak" > "$CF"; systemctl reload caddy || true
  echo "The web server refused the new settings, so the old ones were put back."; exit 1
fi
echo "WEB SETTINGS UPDATED"
