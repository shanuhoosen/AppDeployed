#!/usr/bin/env bash
# Nightly off-site backup of this VM to CipherVault (S3-compatible, data stays in South Africa), using restic:
# encrypted, deduplicated snapshots with retention. Installed as /usr/local/sbin/cv-backup by setup_backup.sh.
#
#   cv-backup run            dump every database, then back up databases + app files + config (cron, nightly)
#   cv-backup restore-test   restore the latest snapshot's databases into throwaway copies and check files (cron, weekly)
#   cv-backup status         last run, last restore test and the snapshot list
#   cv-backup restore PATH [TARGET]   restore PATH from the latest snapshot into TARGET (default /var/tmp/cv-restore)
#
# After each run and restore test it writes /var/lib/cv-backup/status.json (readable by everyone, no secrets in it):
# which app folders and databases are in the latest snapshot and what the restore test found. The feedback hub's
# Backups screen reads that file, so the hub never needs root or the CipherVault keys.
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
APPS_DIR=${CV_APPS_DIR:-$(ls -d /home/*/apps 2>/dev/null | head -1)}
mkdir -p "$STATE"; chmod 755 "$STATE"
log() { echo "[$(date '+%F %T')] $*"; }
WARN=()
warn() { log "WARNING: $*"; WARN+=("$*"); }
# one line per database dumped (engine, server, name, bytes, ok) and per restore check (kind, server, name, ok, detail)
dbrec() { printf '%s\t%s\t%s\t%s\t%s\n' "$@" >> "$STATE/dbs.tsv"; }
rtrec() { printf '%s\t%s\t%s\t%s\t%s\n' "$1" "$2" "$3" "$4" "$(printf '%s' "$5" | tr '\t\n' '  ')" >> "$STATE/restore.tsv"; }

# ---------- SQL Server ----------
have_mssql() { [ -x "$SQLCMD" ] && [ -f "$SAFILE" ] && systemctl is-active -q mssql-server 2>/dev/null; }
msql() { SQLCMDPASSWORD="$(cat "$SAFILE")" "$SQLCMD" -S 127.0.0.1 -U sa -C -I -X -b -h -1 -W "$@"; }
mssql_dbs() { msql -Q "SET NOCOUNT ON; SELECT name FROM sys.databases WHERE database_id > 4 AND state = 0 AND name NOT LIKE '%[_]restoretest'" | sed '/^$/d'; }

dump_mssql() {
  have_mssql || { log "SQL Server: not on this machine, skipped"; return 0; }
  install -d -o mssql -g mssql -m 700 "$MSSQL_STAGE"
  find "$MSSQL_STAGE" -name '*.bak' -delete
  local db list
  list=$(mssql_dbs) || warn "SQL Server: could not list databases"
  for db in $list; do
    case "$db" in *[!A-Za-z0-9_-]*) warn "SQL Server: skipped database with unusual name"; continue;; esac
    if msql -Q "BACKUP DATABASE [$db] TO DISK = N'$MSSQL_STAGE/$db.bak' WITH COPY_ONLY, CHECKSUM, INIT" >/dev/null \
       && msql -Q "RESTORE VERIFYONLY FROM DISK = N'$MSSQL_STAGE/$db.bak' WITH CHECKSUM" >/dev/null; then
      log "SQL Server: $db dumped ($(du -h "$MSSQL_STAGE/$db.bak" | cut -f1))"
      dbrec sqlserver local "$db" "$(stat -c %s "$MSSQL_STAGE/$db.bak")" 1
    else warn "SQL Server: backup of $db failed"; dbrec sqlserver local "$db" 0 0; fi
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
  local t dir db list n=0
  for t in $(pg_targets); do
    n=1; dir="$STAGE/pg-$(safe "${t#docker:}")"; mkdir -p "$dir"
    if [ "$t" != local ]; then
      docker inspect -f '{{.Config.Image}}' "${t#docker:}" > "$dir/IMAGE"
      # the Docker Compose folder tells the hub which app these databases belong to
      printf '%s\t%s\n' "$t" "$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' "${t#docker:}" 2>/dev/null)" >> "$STATE/containers.tsv"
    fi
    pg "$t" pg_dumpall --globals-only > "$dir/globals.sql" || warn "PostgreSQL $t: roles dump failed"
    list=$(pg_dbs "$t") || warn "PostgreSQL $t: could not list databases"
    for db in $list; do
      if pg "$t" pg_dump -Fc -d "$db" > "$dir/$(safe "$db").dump"; then log "PostgreSQL $t: $db dumped ($(du -h "$dir/$(safe "$db").dump" | cut -f1))"
        dbrec postgres "$t" "$db" "$(stat -c %s "$dir/$(safe "$db").dump")" 1
      else warn "PostgreSQL $t: dump of $db failed"; dbrec postgres "$t" "$db" 0 0; fi
    done
  done
  [ "$n" = 1 ] || log "PostgreSQL: none running, skipped"
}

# ---------- SQLite files inside the app folders ----------
# Copied with SQLite's own backup API, so a file being written to still gives a consistent copy.
dump_sqlite() {
  [ -n "$APPS_DIR" ] && [ -d "$APPS_DIR" ] || return 0
  rm -rf "${STAGE:?}/sqlite"
  local folder rel size good
  while IFS=$'\t' read -r folder rel size good; do
    if [ "$good" = 1 ]; then log "SQLite: $folder/$rel copied"; else warn "SQLite: copy of $folder/$rel failed"; fi
    dbrec sqlite "$folder" "$rel" "$size" "$good"
  done < <(python3 -I - "$APPS_DIR" "$STAGE/sqlite" <<'PY'
import os, sqlite3, sys
apps, out = sys.argv[1], sys.argv[2]
SKIP = {"node_modules", ".venv", "venv", ".git", ".next", "__pycache__", ".cache"}
EXT = (".db", ".sqlite", ".sqlite3", ".db3")
for folder in sorted(os.listdir(apps)):
    root = os.path.join(apps, folder)
    if folder.startswith(".") or not os.path.isdir(root):
        continue
    for d, subdirs, files in os.walk(root):
        subdirs[:] = [x for x in subdirs if x not in SKIP and d.count(os.sep) - root.count(os.sep) < 5]
        for fn in files:
            src = os.path.join(d, fn)
            if not fn.lower().endswith(EXT) or os.path.islink(src):
                continue
            try:
                with open(src, "rb") as f:
                    if f.read(16) != b"SQLite format 3\0":
                        continue
            except OSError:
                continue
            rel = os.path.relpath(src, root)
            dst = os.path.join(out, folder, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            try:
                a = sqlite3.connect(f"file:{src}?mode=ro", uri=True, timeout=30)
                b = sqlite3.connect(dst)
                a.backup(b)
                a.close(); b.close()
                print(f"{folder}\t{rel}\t{os.path.getsize(dst)}\t1")
            except sqlite3.Error:
                print(f"{folder}\t{rel}\t0\t0")
PY
)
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
  : > "$STATE/dbs.tsv"; : > "$STATE/containers.tsv"
  dump_mssql; dump_pg; dump_sqlite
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
  write_backup_json "$snap" "$(( $(date +%s) - start ))" "$([ ${#WARN[@]} -eq 0 ] && echo 1 || echo 0)" || log "WARNING: could not write status.json"
  log "Backup $status (snapshot $snap)"
  [ ${#WARN[@]} -eq 0 ]
}

cmd_restore_test() {
  local T=/var/tmp/cv-restore-test fails=0 ok=0
  : > "$STATE/restore.tsv"
  rm -rf "$T"; mkdir -p "$T"
  log "== restoring databases and sample files from the latest snapshot"
  r restore latest --target "$T" --include "$STAGE" --include "$MSSQL_STAGE" --include /etc/hostname --include /etc/fstab --quiet
  # files: what came back must match the live file (these never change between backup and test)
  local f
  for f in /etc/hostname /etc/fstab; do
    [ -f "$f" ] || continue
    if cmp -s "$f" "$T$f"; then log "file $f restored identical"; ok=$((ok+1)); rtrec file local "$f" 1 "identical to the live file"
    else warn "file $f differs after restore"; fails=$((fails+1)); rtrec file local "$f" 0 "differs from the live file"; fi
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
        if msql -Q "DBCC CHECKDB([$test]) WITH NO_INFOMSGS" >/dev/null; then
          log "SQL Server: $db restored, $got of $live tables, integrity check OK"; ok=$((ok+1)); rtrec sqlserver local "$db" 1 "$got of $live tables, integrity check OK"
        else warn "SQL Server: $db integrity check failed"; fails=$((fails+1)); rtrec sqlserver local "$db" 0 "integrity check failed"; fi
      else warn "SQL Server: restore of $db failed"; fails=$((fails+1)); rtrec sqlserver local "$db" 0 "restore failed"; fi
      msql -Q "IF DB_ID('$test') IS NOT NULL DROP DATABASE [$test]" >/dev/null || true
    done
  fi
  # PostgreSQL: restore each dump into <db>_restoretest on the same server, count tables, drop it
  local dir t name dump tdb tables
  # SQLite: open each restored copy, run SQLite's integrity check and count its tables
  if [ -d "$T$STAGE/sqlite" ]; then
    local folder rel good detail
    while IFS=$'\t' read -r folder rel good detail; do
      if [ "$good" = 1 ]; then log "SQLite: $folder/$rel restored, $detail"; ok=$((ok+1))
      else warn "SQLite: $folder/$rel restore check failed: $detail"; fails=$((fails+1)); fi
      rtrec sqlite "$folder" "$rel" "$good" "$detail"
    done < <(python3 -I - "$T$STAGE/sqlite" <<'PY'
import os, sqlite3, sys
base = sys.argv[1]
for d, _, files in os.walk(base):
    for fn in files:
        p = os.path.join(d, fn)
        folder, rel = os.path.relpath(p, base).split(os.sep, 1)
        try:
            c = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
            check = c.execute("PRAGMA integrity_check").fetchone()[0]
            n = c.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
            c.close()
            print(f"{folder}\t{rel}\t{1 if check == 'ok' else 0}\t{n} tables, integrity check {check}"[:300])
        except sqlite3.Error as e:
            print(f"{folder}\t{rel}\t0\t{str(e)[:200]}")
PY
)
  fi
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
        log "PostgreSQL $t: $(basename "$dump" .dump) restored, $tables tables"; ok=$((ok+1)); rtrec postgres "$t" "$(basename "$dump" .dump)" 1 "$tables tables"
      else warn "PostgreSQL $t: restore of $(basename "$dump" .dump) failed: $(head -c 300 "$T/pg_restore.err")"; fails=$((fails+1))
        rtrec postgres "$t" "$(basename "$dump" .dump)" 0 "restore failed: $(head -c 200 "$T/pg_restore.err")"; fi
      pg "$t" psql -X -q -d postgres -c "DROP DATABASE IF EXISTS \"$tdb\"" >/dev/null || true
    done
  done
  rm -rf "$T"
  local res="PASS ($ok restored)"; [ "$fails" = 0 ] && [ "$ok" -gt 0 ] || res="FAIL ($fails failed, $ok restored)"
  printf '%s\t%s\n' "$(date -Is)" "$res" > "$STATE/last-restore-test"
  publish_status || log "WARNING: could not write status.json"
  log "Restore test $res"
  [ "$fails" = 0 ] && [ "$ok" -gt 0 ]
}

# ---------- status.json for the hub's Backups screen ----------
write_backup_json() {  # snapshot seconds ok(1/0)
  r ls --json --recursive latest "$APPS_DIR" > "$STATE/ls.json" 2>/dev/null || : > "$STATE/ls.json"
  r stats --json --mode raw-data > "$STATE/stats.json" 2>/dev/null || echo '{}' > "$STATE/stats.json"
  r snapshots --json > "$STATE/snaps.json" 2>/dev/null || echo '[]' > "$STATE/snaps.json"
  printf '%s\n' "${WARN[@]}" | sed '/^$/d' > "$STATE/warnings.txt"
  python3 -I - "$STATE" "$APPS_DIR" "$1" "$2" "$3" "$RESTIC_REPOSITORY" <<'PY'
import datetime, json, os, re, sys
from urllib.parse import urlparse
state, apps_dir, snap, secs, ok, repo = sys.argv[1:7]
prefix = apps_dir.rstrip("/") + "/"
folders = {}
if os.path.isdir(apps_dir):
    for f in sorted(os.listdir(apps_dir)):
        if not f.startswith(".") and os.path.isdir(os.path.join(apps_dir, f)):
            folders[f] = {"folder": f, "in_backup": False, "files": 0, "bytes": 0, "databases": []}
for line in open(f"{state}/ls.json", errors="replace"):
    try:
        n = json.loads(line)
    except ValueError:
        continue
    p = n.get("path", "")
    if n.get("struct_type", "node") != "node" or not p.startswith(prefix):
        continue
    top = p[len(prefix):].split("/")[0]
    if top not in folders:
        continue
    folders[top]["in_backup"] = True
    if n.get("type") == "file":
        folders[top]["files"] += 1
        folders[top]["bytes"] += int(n.get("size") or 0)

# which database each app uses, from its .env files (only the database name is kept)
NAME_KEYS = {"DB_NAME", "DATABASE_NAME", "POSTGRES_DB", "PGDATABASE", "DB_DATABASE", "MSSQL_DATABASE"}
line_re = re.compile(r"""^\s*(?:export\s+)?([A-Za-z0-9_]+)\s*=\s*["']?([^"'\s#]+)""")
SKIP = {"node_modules", ".venv", "venv", ".git", ".next", "__pycache__", ".cache"}
def db_names(root):
    names = set()
    for d, subdirs, files in os.walk(root):
        subdirs[:] = [s for s in subdirs if s not in SKIP and d.count(os.sep) - root.count(os.sep) < 3]
        for fn in files:
            if fn != ".env" and not fn.startswith(".env."):
                continue
            try:
                lines = open(os.path.join(d, fn), errors="replace").read().splitlines()
            except OSError:
                continue
            for ln in lines:
                m = line_re.match(ln)
                if not m:
                    continue
                k, v = m.group(1).upper(), m.group(2)
                if k in NAME_KEYS:
                    names.add(v.lower())
                elif "://" in v and ("DATABASE" in k or k.startswith("DB") or k.endswith("DB_URL")):
                    path = urlparse(v).path.strip("/").split("/")[0]
                    if path:
                        names.add(path.lower())
    return names
uses = {f: db_names(os.path.join(apps_dir, f)) for f in folders}

# a database in a Docker container belongs to the app whose folder holds the container's Compose project, or whose
# compose file names the container
containers = {}
if os.path.exists(f"{state}/containers.tsv"):
    for line in open(f"{state}/containers.tsv", errors="replace"):
        p = line.rstrip("\n").split("\t")
        if len(p) != 2:
            continue
        server, wd = p
        top = wd[len(prefix):].split("/")[0] if wd.startswith(prefix) else None
        if not (top and top in folders):
            top = None
            cname = server.split(":", 1)[-1]
            for f in folders:
                root = os.path.join(apps_dir, f)
                for d, subdirs, files in os.walk(root):
                    subdirs[:] = [s for s in subdirs if s not in SKIP and d.count(os.sep) - root.count(os.sep) < 2]
                    for fn in files:
                        if fn.endswith((".yml", ".yaml")) and "compose" in fn:
                            try:
                                if re.search(r"container_name:\s*['\"]?" + re.escape(cname) + r"['\"]?\s*$",
                                             open(os.path.join(d, fn), errors="replace").read(), re.M):
                                    top = f
                            except OSError:
                                pass
                if top:
                    break
        if top:
            containers[server] = top

dbs = []
for line in open(f"{state}/dbs.tsv", errors="replace"):
    parts = line.rstrip("\n").split("\t")
    if len(parts) != 5:
        continue
    engine, server, name, size, good = parts
    if engine == "sqlite":
        owner = server if server in folders else None
    else:
        owner = containers.get(server) or next((f for f, n in uses.items() if name.lower() in n), None)
    d = {"engine": engine, "server": server, "name": name, "bytes": int(size or 0), "ok": good == "1", "app_folder": owner}
    dbs.append(d)
    if owner:
        folders[owner]["databases"].append(name)
try:
    stored = int(json.load(open(f"{state}/stats.json")).get("total_size") or 0)
except (ValueError, AttributeError):
    stored = 0
try:
    snaps = len(json.load(open(f"{state}/snaps.json")) or [])
except ValueError:
    snaps = 0
out = {"at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "snapshot": snap,
       "seconds": int(secs), "ok": ok == "1", "warnings": open(f"{state}/warnings.txt").read().splitlines(),
       "repository": repo, "apps_dir": apps_dir, "stored_bytes": stored, "snapshots": snaps,
       "folders": list(folders.values()), "databases": dbs}
json.dump(out, open(f"{state}/backup.json", "w"), indent=1)
PY
  rm -f "$STATE/ls.json" "$STATE/stats.json" "$STATE/snaps.json" "$STATE/warnings.txt"
  publish_status
}

publish_status() {  # merge the last backup and the last restore test into status.json
  python3 -I - "$STATE" <<'PY'
import datetime, json, os, sys
state = sys.argv[1]
def load(name):
    try:
        return json.load(open(f"{state}/{name}"))
    except (OSError, ValueError):
        return None
backup = load("backup.json")
results = []
if os.path.exists(f"{state}/restore.tsv"):
    for line in open(f"{state}/restore.tsv", errors="replace"):
        p = line.rstrip("\n").split("\t")
        if len(p) == 5:
            results.append({"kind": p[0], "server": p[1], "name": p[2], "ok": p[3] == "1", "detail": p[4]})
restore = None
if os.path.exists(f"{state}/last-restore-test"):
    at = open(f"{state}/last-restore-test").read().split("\t")[0].strip()
    bad = sum(1 for r in results if not r["ok"])
    restore = {"at": at, "ok": bad == 0 and len(results) > 0, "restored": len(results) - bad, "failed": bad, "results": results}
if backup:
    for d in backup["databases"]:
        m = next((r for r in results if r["kind"] == d["engine"] and r["server"] == d["server"]
                  and r["name"].lower() in (d["name"].lower(), "".join(c if c.isalnum() or c in "_.-" else "_" for c in d["name"]).lower())), None)
        d["restore_ok"], d["restore_detail"] = (m["ok"], m["detail"]) if m else (None, None)
status = {"version": 1, "written_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
          "backup": backup, "restore_test": restore}
tmp = f"{state}/status.json.tmp"
json.dump(status, open(tmp, "w"), indent=1)
os.chmod(tmp, 0o644)
os.replace(tmp, f"{state}/status.json")
PY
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
