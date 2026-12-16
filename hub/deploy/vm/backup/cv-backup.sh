#!/usr/bin/env bash
# Nightly off-site backup of this VM to CipherVault (S3-compatible, data stays in South Africa), using restic:
# encrypted, deduplicated snapshots with retention. Installed as /usr/local/sbin/cv-backup by setup_backup.sh.
#
#   cv-backup run            dump every database, then back up databases + app files + config (cron, nightly)
#   cv-backup restore-test   restore the latest snapshot's databases into throwaway copies and check files (cron, weekly)
#   cv-backup status         last run, last restore test and the snapshot list
#   cv-backup restore PATH [TARGET]   restore PATH from the latest snapshot into TARGET (default /var/tmp/cv-restore)
#
# Settings and keys: /root/.ciphervault/env (root only). Repository password: /root/.ciphervault/repo-password.
set -euo pipefail
umask 077
export LC_ALL=C
CONF_DIR=${CV_CONF_DIR:-/root/.ciphervault}
STATE=${CV_STATE_DIR:-/var/lib/cv-backup}
STAGE=${CV_STAGE_DIR:-/var/backups/cv-staging}          # PostgreSQL dumps (root only)
MSSQL_STAGE=${CV_MSSQL_STAGE:-/var/opt/mssql/backups/cv-staging}  # SQL Server writes its .bak files here itself
SQLCMD=/opt/mssql-tools18/bin/sqlcmd
SAFILE=/root/.mssql_sa
[ "$(id -u)" -eq 0 ] || { echo "Run as root (sudo cv-backup ...)."; exit 1; }
[ -f "$CONF_DIR/env" ] || { echo "Missing $CONF_DIR/env: run setup_backup.sh first."; exit 1; }
set -a; . "$CONF_DIR/env"; set +a
: "${RESTIC_REPOSITORY:?}" "${RESTIC_PASSWORD_FILE:?}"
export RESTIC_CACHE_DIR=${RESTIC_CACHE_DIR:-/root/.cache/restic}
R_OPTS=()
case "$RESTIC_REPOSITORY" in s3:*) R_OPTS=(-o s3.bucket-lookup=path -o "s3.region=${CV_REGION:-us-east-1}");; esac
r() { restic "${R_OPTS[@]}" "$@"; }
mkdir -p "$STATE"
log() { echo "[$(date '+%F %T')] $*"; }
WARN=()
warn() { log "WARNING: $*"; WARN+=("$*"); }

# ---------- SQL Server ----------
have_mssql() { [ -x "$SQLCMD" ] && [ -f "$SAFILE" ] && systemctl is-active -q mssql-server 2>/dev/null; }
msql() { SQLCMDPASSWORD="$(cat "$SAFILE")" "$SQLCMD" -S 127.0.0.1 -U sa -C -I -X -b -h -1 -W "$@"; }
mssql_dbs() { msql -Q "SET NOCOUNT ON; SELECT name FROM sys.databases WHERE database_id > 4 AND state = 0 AND name NOT LIKE '%[_]restoretest'" | sed '/^$/d'; }

dump_mssql() {
  have_mssql || { log "SQL Server: not on this machine, skipped"; return 0; }
  install -d -o mssql -g mssql -m 700 "$MSSQL_STAGE"
  find "$MSSQL_STAGE" -name '*.bak' -delete
  local db
  for db in $(mssql_dbs); do
    case "$db" in *[!A-Za-z0-9_-]*) warn "SQL Server: skipped database with unusual name"; continue;; esac
    if msql -Q "BACKUP DATABASE [$db] TO DISK = N'$MSSQL_STAGE/$db.bak' WITH COPY_ONLY, CHECKSUM, INIT" >/dev/null \
       && msql -Q "RESTORE VERIFYONLY FROM DISK = N'$MSSQL_STAGE/$db.bak' WITH CHECKSUM" >/dev/null; then
      log "SQL Server: $db dumped ($(du -h "$MSSQL_STAGE/$db.bak" | cut -f1))"
    else warn "SQL Server: backup of $db failed"; fi
  done
}

# ---------- PostgreSQL (installed on the machine, and in Docker containers) ----------
# Each target is "local" or "docker:<container>". pg <target> <command...> runs a postgres client tool as the superuser.
pg_targets() {
  if command -v pg_dump >/dev/null && systemctl is-active -q postgresql 2>/dev/null; then echo local; fi
  command -v docker >/dev/null || return 0
  local c img
  for c in $(docker ps --format '{{.Names}}' 2>/dev/null); do
    img=$(docker inspect -f '{{.Config.Image}}' "$c")
    case "$img" in *postgres*|*postgis*|*pgvector*|*timescale*) echo "docker:$c";; esac
  done
}
pg_user() { local u; u=$(docker exec "${1#docker:}" printenv POSTGRES_USER 2>/dev/null || true); echo "${u:-postgres}"; }
pg() {
  local t=$1; shift
  if [ "$t" = local ]; then (cd / && sudo -u postgres "$@")
  else docker exec -i "${t#docker:}" "$@" -U "$(pg_user "$t")"; fi
}
pg_dbs() { pg "$1" psql -X -At -d postgres -c "SELECT datname FROM pg_database WHERE NOT datistemplate AND datname NOT LIKE '%\_restoretest' ORDER BY 1"; }
safe() { printf '%s' "$1" | tr -c 'A-Za-z0-9_.-' '_'; }

dump_pg() {
  install -d -m 700 "$STAGE"
  rm -rf "${STAGE:?}"/pg-*
  local t dir db n=0
  for t in $(pg_targets); do
    n=1; dir="$STAGE/pg-$(safe "${t#docker:}")"; mkdir -p "$dir"
    if [ "$t" != local ]; then docker inspect -f '{{.Config.Image}}' "${t#docker:}" > "$dir/IMAGE"; fi
    pg "$t" pg_dumpall --globals-only > "$dir/globals.sql" || warn "PostgreSQL $t: roles dump failed"
    for db in $(pg_dbs "$t"); do
      if pg "$t" pg_dump -Fc -d "$db" > "$dir/$(safe "$db").dump"; then log "PostgreSQL $t: $db dumped ($(du -h "$dir/$(safe "$db").dump" | cut -f1))"
      else warn "PostgreSQL $t: dump of $db failed"; fi
    done
  done
  [ "$n" = 1 ] || log "PostgreSQL: none running, skipped"
}

# ---------- Docker volumes ----------
# Named volumes and bind mounts are backed up as files, except the raw data folders of database containers (they are
# dumped above, and copying them live would not give a usable copy) and of search/cache containers (rebuilt on start).
docker_excludes() {
  command -v docker >/dev/null || return 0
  local c img
  for c in $(docker ps -a --format '{{.Names}}' 2>/dev/null); do
    img=$(docker inspect -f '{{.Config.Image}}' "$c")
    case "$img" in *postgres*|*postgis*|*pgvector*|*timescale*|*mysql*|*mariadb*|*mongo*|*elasticsearch*|*opensearch*|*redis*|*valkey*)
      docker inspect -f '{{range .Mounts}}{{println .Source}}{{end}}' "$c" | sed '/^$/d' | grep -v '\.sock$' || true;;
    esac
    case "$img" in *mysql*|*mariadb*|*mongo*) warn "Docker: $c ($img) is not dumped; only PostgreSQL and SQL Server are";; esac
  done
}

cmd_run() {
  local start; start=$(date +%s)
  log "== dumping databases"
  dump_mssql; dump_pg
  log "== backing up to $RESTIC_REPOSITORY"
  local ex; ex=$(mktemp)
  cat > "$ex" <<'X'
/var/opt/mssql/data
/var/opt/mssql/log
/var/opt/mssql/backups/feedback-hub
/var/lib/postgresql
/root/.cache
/home/*/.cache
/home/*/.npm
/home/*/snap
**/node_modules
**/.venv
**/.next/cache
**/__pycache__
/var/lib/docker/overlay2
/var/lib/docker/image
/var/lib/docker/containers
/var/lib/docker/buildkit
/swap.img
X
  docker_excludes >> "$ex"
  local paths=() p
  for p in /etc /root /home /opt /srv /usr/local /var/spool/cron /var/lib/caddy /var/lib/docker/volumes "$STAGE" "$MSSQL_STAGE" ${CV_EXTRA_PATHS:-}; do
    [ -e "$p" ] && paths+=("$p")
  done
  r backup --tag nightly --exclude-caches --exclude-file "$ex" --one-file-system --quiet "${paths[@]}"
  rm -f "$ex"
  local snap; snap=$(r snapshots --latest 1 --json | grep -o '"short_id":"[^"]*"' | tail -1 | cut -d'"' -f4)
  log "== retention: 14 daily, 8 weekly, 12 monthly"
  if [ "$(date +%u)" = 7 ] || [ "${CV_PRUNE:-}" = 1 ]; then
    r forget --tag nightly --keep-daily 14 --keep-weekly 8 --keep-monthly 12 --prune --quiet
    r check --read-data-subset=2% --quiet && log "repository check OK"
  else
    r forget --tag nightly --keep-daily 14 --keep-weekly 8 --keep-monthly 12 --quiet
  fi
  rm -rf "${STAGE:?}"/pg-*; find "$MSSQL_STAGE" -name '*.bak' -delete 2>/dev/null || true
  local status="OK"; [ ${#WARN[@]} -eq 0 ] || status="OK with ${#WARN[@]} warning(s): ${WARN[*]}"
  printf '%s\tsnapshot %s\t%ss\t%s\n' "$(date -Is)" "$snap" "$(( $(date +%s) - start ))" "$status" > "$STATE/last-backup"
  log "Backup $status (snapshot $snap)"
  [ ${#WARN[@]} -eq 0 ]
}

cmd_restore_test() {
  local T=/var/tmp/cv-restore-test fails=0 ok=0
  rm -rf "$T"; mkdir -p "$T"
  log "== restoring databases and sample files from the latest snapshot"
  r restore latest --target "$T" --include "$STAGE" --include "$MSSQL_STAGE" --include /etc/hostname --include /etc/fstab --quiet
  # files: what came back must match the live file (these never change between backup and test)
  local f
  for f in /etc/hostname /etc/fstab; do
    [ -f "$f" ] || continue
    if cmp -s "$f" "$T$f"; then log "file $f restored identical"; ok=$((ok+1)); else warn "file $f differs after restore"; fails=$((fails+1)); fi
  done
  # SQL Server: restore each .bak as <db>_restoretest, compare table counts with the live database, drop it
  if have_mssql && [ -d "$T$MSSQL_STAGE" ]; then
    chown -R mssql:mssql "$T"; chmod 711 /var/tmp "$T" 2>/dev/null || true
    local bak db test moves live got
    for bak in "$T$MSSQL_STAGE"/*.bak; do
      [ -e "$bak" ] || continue
      db=$(basename "$bak" .bak); test="${db}_restoretest"
      moves=$(msql -s '|' -Q "SET NOCOUNT ON; RESTORE FILELISTONLY FROM DISK = N'$bak'" | awk -F'|' -v t="$test" 'NF>3 { ext = ($3=="L") ? "ldf" : "mdf"; printf "MOVE N%c%s%c TO N%c/var/opt/mssql/data/%s_%d.%s%c, ", 39, $1, 39, 39, t, NR, ext, 39 }')
      if msql -Q "RESTORE DATABASE [$test] FROM DISK = N'$bak' WITH ${moves} CHECKSUM, RECOVERY, REPLACE" >/dev/null; then
        live=$(msql -d "$db" -Q "SET NOCOUNT ON; SELECT COUNT(*) FROM sys.tables" | tr -d '[:space:]')
        got=$(msql -d "$test" -Q "SET NOCOUNT ON; SELECT COUNT(*) FROM sys.tables" | tr -d '[:space:]')
        msql -Q "DBCC CHECKDB([$test]) WITH NO_INFOMSGS" >/dev/null && log "SQL Server: $db restored, $got of $live tables, integrity check OK" && ok=$((ok+1)) || { warn "SQL Server: $db integrity check failed"; fails=$((fails+1)); }
      else warn "SQL Server: restore of $db failed"; fails=$((fails+1)); fi
      msql -Q "IF DB_ID('$test') IS NOT NULL DROP DATABASE [$test]" >/dev/null || true
    done
  fi
  # PostgreSQL: restore each dump into <db>_restoretest on the same server, count tables, drop it
  local dir t name dump tdb tables
  for dir in "$T$STAGE"/pg-*; do
    [ -d "$dir" ] || continue
    name=${dir##*/pg-}
    if [ "$name" = local ]; then t=local; else t="docker:$name"; fi
    if ! pg "$t" psql -X -At -d postgres -c 'SELECT 1' >/dev/null 2>&1; then warn "PostgreSQL $t: not running now, restore test skipped"; continue; fi
    for dump in "$dir"/*.dump; do
      [ -e "$dump" ] || continue
      tdb="$(basename "$dump" .dump)_restoretest"
      pg "$t" psql -X -q -d postgres -c "SET client_min_messages TO warning" -c "DROP DATABASE IF EXISTS \"$tdb\"" -c "CREATE DATABASE \"$tdb\"" >/dev/null
      if pg "$t" pg_restore --no-owner --no-acl --exit-on-error -d "$tdb" < "$dump" 2>"$T/pg_restore.err"; then
        tables=$(pg "$t" psql -X -At -d "$tdb" -c "SELECT count(*) FROM information_schema.tables WHERE table_schema NOT IN ('pg_catalog','information_schema')")
        log "PostgreSQL $t: $(basename "$dump" .dump) restored, $tables tables"; ok=$((ok+1))
      else warn "PostgreSQL $t: restore of $(basename "$dump" .dump) failed: $(head -c 300 "$T/pg_restore.err")"; fails=$((fails+1)); fi
      pg "$t" psql -X -q -d postgres -c "DROP DATABASE IF EXISTS \"$tdb\"" >/dev/null || true
    done
  done
  rm -rf "$T"
  local res="PASS ($ok restored)"; [ "$fails" = 0 ] && [ "$ok" -gt 0 ] || res="FAIL ($fails failed, $ok restored)"
  printf '%s\t%s\n' "$(date -Is)" "$res" > "$STATE/last-restore-test"
  log "Restore test $res"
  [ "$fails" = 0 ] && [ "$ok" -gt 0 ]
}

cmd_status() {
  echo "Repository: $RESTIC_REPOSITORY"
  echo "Last backup:       $(cat "$STATE/last-backup" 2>/dev/null || echo never)"
  echo "Last restore test: $(cat "$STATE/last-restore-test" 2>/dev/null || echo never)"
  r snapshots --compact
  r stats --mode raw-data 2>/dev/null | grep -i 'total size' | sed 's/^ */Stored in CipherVault: /' || true
}

cmd_restore() {
  local path=${1:?Usage: cv-backup restore PATH [TARGET]} target=${2:-/var/tmp/cv-restore}
  r restore latest --target "$target" --include "$path"
  echo "Restored into $target$path (nothing live was overwritten)."
}

case "${1:-run}" in
  run) cmd_run ;;
  restore-test) cmd_restore_test ;;
  status) cmd_status ;;
  restore) shift; cmd_restore "$@" ;;
  restic) shift; r "$@" ;;   # any other restic command, e.g. cv-backup restic snapshots
  *) sed -n '2,10p' "$0"; exit 1 ;;
esac
