#!/usr/bin/env bash
# One-time root setup for the feedback hub on the Change Cubed apps VM. Safe to run again (applies new migrations).
#   sudo bash ~/apps/feedback-hub/hub/deploy/vm/setup_root.sh
# It expects SQL Server, Caddy and Node to be there already (set up by Partner Network's setup_root.sh), and only
# touches this app:
#   1. the FeedbackHub database, its migrations, and the FH_App login that can only read and write its rows
#   2. a nightly backup of that database
#   3. https://feedback.changecubed.co.za in Caddy
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Run with sudo."; exit 1; }
APP=/home/shanu/apps/feedback-hub/hub
ENVF=$APP/api/.env
SAFILE=/root/.mssql_sa
SQLCMD=/opt/mssql-tools18/bin/sqlcmd
[ -f "$ENVF" ] || { echo "Missing $ENVF: run deploy/vm/install.sh first (without sudo)."; exit 1; }
[ -x "$SQLCMD" ] && [ -f "$SAFILE" ] || { echo "SQL Server is not set up on this machine yet; stopping."; exit 1; }
systemctl is-active -q mssql-server || systemctl start mssql-server
export SQLCMDPASSWORD; SQLCMDPASSWORD="$(cat "$SAFILE")"
sql() { "$SQLCMD" -S 127.0.0.1 -U sa -C -I -X -b -h -1 -W "$@"; }

echo "== 1/3 database"
PW="$(sed -n 's/^DB_PASSWORD=//p' "$ENVF")"
case "$PW" in *[!A-Za-z0-9-]*|"") echo "Unexpected database password format; stopping."; exit 1;; esac
sql -Q "IF DB_ID('FeedbackHub') IS NULL CREATE DATABASE [FeedbackHub]"
sql -d FeedbackHub -Q "IF OBJECT_ID('dbo.schema_migrations') IS NULL CREATE TABLE dbo.schema_migrations (name NVARCHAR(200) PRIMARY KEY, applied_at DATETIME2(3) NOT NULL DEFAULT SYSUTCDATETIME())"
for f in "$APP"/api/db/[0-9]*.sql; do
  n=$(basename "$f")
  case "$n" in *[!A-Za-z0-9_.]*) echo "Unexpected migration name; stopping."; exit 1;; esac
  if [ "$(sql -d FeedbackHub -Q "SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.schema_migrations WHERE name = N'$n'" | tr -d '[:space:]')" = 0 ]; then
    sql -d FeedbackHub -i "$f" >/dev/null || { echo "Migration $n failed; stopping."; exit 1; }
    sql -d FeedbackHub -Q "SET NOCOUNT ON; INSERT INTO dbo.schema_migrations (name) VALUES (N'$n')"
    echo "applied $n"
  fi
done
tmpsql=$(mktemp); trap 'rm -f "$tmpsql"' EXIT
cat > "$tmpsql" <<SQL
IF SUSER_ID('FH_App') IS NULL
  CREATE LOGIN [FH_App] WITH PASSWORD = N'$PW', DEFAULT_DATABASE = [FeedbackHub], CHECK_POLICY = ON, CHECK_EXPIRATION = OFF;
ELSE
  ALTER LOGIN [FH_App] WITH PASSWORD = N'$PW';
GO
USE [FeedbackHub];
GO
IF USER_ID('FH_App') IS NULL CREATE USER [FH_App] FOR LOGIN [FH_App];
ALTER ROLE db_datareader ADD MEMBER [FH_App];
ALTER ROLE db_datawriter ADD MEMBER [FH_App];
GO
SQL
sql -i "$tmpsql" >/dev/null
rm -f "$tmpsql"

echo "== 2/3 nightly backup"
install -d -o mssql -g mssql -m 700 /var/opt/mssql/backups /var/opt/mssql/backups/feedback-hub
cat > /usr/local/sbin/backup-feedback-hub <<'BK'
#!/usr/bin/env bash
set -euo pipefail
D=/var/opt/mssql/backups/feedback-hub
F="$D/FeedbackHub_$(date +%Y-%m-%d_%H%M%S)_$(date +%a).bak"
export SQLCMDPASSWORD; SQLCMDPASSWORD="$(cat /root/.mssql_sa)"
Q() { /opt/mssql-tools18/bin/sqlcmd -S 127.0.0.1 -U sa -C -X -b -Q "$1"; }
Q "BACKUP DATABASE [FeedbackHub] TO DISK = N'$F' WITH CHECKSUM, INIT"
Q "RESTORE VERIFYONLY FROM DISK = N'$F' WITH CHECKSUM"
find "$D" -name '*.bak' -mtime +60 -delete
find "$D" -name '*.bak' ! -name '*_Sun.bak' -mtime +14 -delete
echo "Backup OK: $F"
BK
chmod 700 /usr/local/sbin/backup-feedback-hub
echo '55 2 * * * root LC_ALL=C /usr/local/sbin/backup-feedback-hub 2>&1 | logger -t backup-feedback-hub' > /etc/cron.d/backup-feedback-hub
LC_ALL=C /usr/local/sbin/backup-feedback-hub | tail -1

echo "== 3/3 web server"
bash "$(dirname "$(readlink -f "$0")")/update_web.sh"
echo
echo "Feedback hub SETUP DONE"
