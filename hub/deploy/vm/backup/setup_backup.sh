#!/usr/bin/env bash
# One-time setup of nightly off-site backups to CipherVault. Safe to run again (keeps the keys unless you choose new ones).
#   sudo bash ~/apps/feedback-hub/hub/deploy/vm/backup/setup_backup.sh
# 1. installs restic (encrypted, deduplicated backups)
# 2. asks for the CipherVault access key (typed here, never stored in code) and keeps it in /root/.ciphervault/env
# 3. creates an encrypted repository in the "backups" bucket, folder changecubed-vm
# 4. installs /usr/local/sbin/cv-backup with a nightly backup (03:30) and a weekly restore test (Sunday 05:30)
# 5. runs the first backup and a restore test now
set -euo pipefail
umask 077
[ "$(id -u)" -eq 0 ] || { echo "Run with sudo."; exit 1; }
HERE=$(dirname "$(readlink -f "$0")")
CONF=/root/.ciphervault
ENDPOINT=${CV_ENDPOINT:-https://s3.ciphervault.online}
BUCKET=${CV_BUCKET:-backups}
FOLDER=${CV_FOLDER:-$(hostname -s)}
REPO="s3:$ENDPOINT/$BUCKET/$FOLDER"
RESTIC_PIN=0.18.1
RESTIC_SHA=680838f19d67151adba227e1570cdd8af12c19cf1735783ed1ba928bc41f363d

echo "== 1/5 restic"
command -v restic >/dev/null || { apt-get update -qq && apt-get install -y -qq restic bzip2 >/dev/null; }
ver=$(restic version | awk '{print $2}')
if [ "$(printf '%s\n0.16.0\n' "$ver" | sort -V | head -1)" != 0.16.0 ]; then
  echo "restic $ver is too old; installing the official $RESTIC_PIN binary"
  tmp=$(mktemp -d)
  curl -fsSL -o "$tmp/r.bz2" "https://github.com/restic/restic/releases/download/v$RESTIC_PIN/restic_${RESTIC_PIN}_linux_amd64.bz2"
  echo "$RESTIC_SHA  $tmp/r.bz2" | sha256sum -c --quiet
  bunzip2 -c "$tmp/r.bz2" > /usr/local/bin/restic; chmod 755 /usr/local/bin/restic; rm -rf "$tmp"; hash -r
fi
restic version

echo "== 2/5 CipherVault access key"
install -d -m 700 "$CONF"
if [ -f "$CONF/env" ] && grep -q '^AWS_ACCESS_KEY_ID=.' "$CONF/env"; then
  read -r -p "An access key is already saved. Replace it? [y/N] " a
else a=y; fi
if [ "${a:-n}" = y ] || [ "${a:-n}" = Y ]; then
  read -r -p "Access key ID: " KID
  read -r -s -p "Secret (hidden while you type or paste): " KSEC; echo
  case "$KID$KSEC" in *[!A-Za-z0-9/+=_.-]*|"") echo "That key has unexpected characters; nothing saved."; exit 1;; esac
  cat > "$CONF/env" <<ENV
# CipherVault off-site backup settings. Root only. Replace the key with: sudo bash setup_backup.sh
RESTIC_REPOSITORY=$REPO
RESTIC_PASSWORD_FILE=$CONF/repo-password
AWS_ACCESS_KEY_ID=$KID
AWS_SECRET_ACCESS_KEY=$KSEC
CV_REGION=ZA-MID-CV1
ENV
  chmod 600 "$CONF/env"; unset KSEC
fi
[ -s "$CONF/repo-password" ] || { openssl rand -base64 36 | tr -d '\n' > "$CONF/repo-password"; chmod 600 "$CONF/repo-password"; NEWPW=1; }

echo "== 3/5 repository $REPO"
install -m 700 "$HERE/cv-backup.sh" /usr/local/sbin/cv-backup
try() { cv-backup restic cat config >/dev/null 2>&1; }
if ! try; then
  if ! cv-backup restic init 2>/tmp/cv-init.err; then
    # some S3 services sign with the default region rather than their own name; try that before giving up
    sed -i 's/^CV_REGION=.*/CV_REGION=us-east-1/' "$CONF/env"
    try || cv-backup restic init || { sed -i 's/^CV_REGION=.*/CV_REGION=ZA-MID-CV1/' "$CONF/env"; cat /tmp/cv-init.err; echo "Could not reach the bucket: check the key has read and write access to '$BUCKET'."; exit 1; }
  fi
fi
rm -f /tmp/cv-init.err
echo "repository ready"

echo "== 4/5 schedule"
cat > /etc/cron.d/cv-backup <<'CRON'
SHELL=/bin/bash
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
30 3 * * * root cv-backup run 2>&1 | logger -t cv-backup
30 5 * * 0 root cv-backup restore-test 2>&1 | logger -t cv-backup
CRON
chmod 644 /etc/cron.d/cv-backup
echo "nightly backup 03:30, restore test Sundays 05:30 (log: journalctl -t cv-backup)"

echo "== 5/5 first backup and restore test (the first one uploads everything, so it can take a while)"
cv-backup run || echo "Backup finished with warnings (see above)."
cv-backup restore-test || echo "Restore test reported problems (see above)."
cv-backup status | head -20
echo
if [ "${NEWPW:-}" = 1 ]; then
  echo "IMPORTANT: the backups are encrypted with this password. Save it in your password manager now."
  echo "Without it nobody, including CipherVault, can restore them if this VM is lost:"
  echo; cat "$CONF/repo-password"; echo; echo
fi
echo "CIPHERVAULT BACKUP SETUP DONE"
