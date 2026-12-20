"""Settings from api/.env (or the environment). Only infrastructure and secrets live here: anything an admin may want
to change while the hub runs (token markup, assistant limits, the apps themselves) is stored in the database."""
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus, urlparse

from pydantic_settings import BaseSettings, SettingsConfigDict

API_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(API_DIR / ".env"), env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"            # "production" on the VM

    # Database. DATABASE_URL wins (tests use sqlite); otherwise the SQL Server parts below are used.
    database_url: str = ""
    db_server: str = "127.0.0.1"
    db_name: str = "FeedbackHub"
    db_user: str = ""
    db_password: str = ""
    db_driver: str = "ODBC Driver 17 for SQL Server"

    # The first admin. The password is never in code or .env: it is read from this file when the admin is created.
    admin_email: str = ""
    admin_name: str = "Shanu"
    admin_password_file: str = str(Path.home() / "downloads" / "admin_password")

    # Dashboard sessions
    frontend_origin: str = "http://localhost:3040"
    app_base_url: str = ""                  # public address used in emails; defaults to FRONTEND_ORIGIN
    cookie_name: str = "fh_session"
    cookie_secure: bool = True
    session_hours: int = 12
    lockout_after_failures: int = 5
    lockout_minutes: int = 15
    reset_link_minutes: int = 30
    trust_proxy_ip_header: bool = False     # true behind Caddy/Cloudflare (CF-Connecting-IP)

    # Outgoing email. With no SMTP_HOST in development, messages are written to api/outbox/ instead.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "Changecubed Feedback <noreply@changecubed.co.za>"
    outbox_dir: str = str(API_DIR / "outbox")

    # Ask assistant: off until it has its own key (deliberately not ANTHROPIC_API_KEY).
    assistant_api_key: str = ""
    # "api" (default) uses ASSISTANT_API_KEY. "cli" answers through a signed-in Claude Code CLI on this machine
    # (the subscription) instead, for testing before an API key is bought. ASSISTANT_CLI is the claude binary;
    # empty means ~/.local/bin/claude, then claude on PATH.
    assistant_engine: str = "api"
    assistant_cli: str = ""

    # Server monitor: seconds between hardware readings (0 switches the background sampler off, as in tests)
    monitor_interval_seconds: int = 60
    # Written by cv-backup (root) after each nightly backup to CipherVault and each restore test; the Backups screen
    # only reads it, so the hub never needs root or the backup keys.
    backup_status_file: str = "/var/lib/cv-backup/status.json"
    # Where the apps live on this machine (each app in its own folder, e.g. ~/apps/partners); per-app use is measured
    # by which folder a process runs from. On a PC set it to the folder that holds the app clones.
    apps_dir: str = "~/apps"

    # The shared widget, served at /widget.js (install.sh copies it from widget/src on deploy).
    widget_file: str = str(API_DIR / "static" / "changecubed-widget.js")


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.app_env == "production":
        if not s.smtp_host:
            raise RuntimeError("SMTP_HOST is not set: closing an item could not email the person who raised it")
        if not s.database_url and len(s.db_password) < 12:
            raise RuntimeError("DB_PASSWORD is missing or too short in api/.env")
        if not s.admin_email:
            raise RuntimeError("ADMIN_EMAIL is not set in api/.env")
    if s.smtp_host and not (s.smtp_user and s.smtp_password):
        raise RuntimeError("SMTP_USER and SMTP_PASSWORD must be set when SMTP_HOST is set")
    return s


def database_url() -> str:
    s = get_settings()
    if s.database_url:
        return s.database_url
    odbc = (f"DRIVER={{{s.db_driver}}};SERVER={s.db_server};DATABASE={s.db_name};"
            f"UID={s.db_user};PWD={s.db_password};Encrypt=no;")
    return "mssql+pyodbc:///?odbc_connect=" + quote_plus(odbc)


def base_url() -> str:
    s = get_settings()
    return (s.app_base_url or s.frontend_origin).rstrip("/")


def frontend_host() -> str:
    return urlparse(get_settings().frontend_origin).netloc
