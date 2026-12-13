"""Runtime settings kept in the database, so they change without a redeploy."""
from sqlalchemy.orm import Session

from .models import Setting

# key: (default, type, label shown on the dashboard)
DEFAULTS: dict[str, tuple[str, type, str]] = {
    "token_markup": ("16", float, "Markup on AI token cost (times)"),
    "assistant_model": ("claude-opus-5-5", str, "Ask bot model"),
    "assistant_daily_limit": ("300", int, "Ask answers per app per day"),
    "assistant_user_hourly_limit": ("40", int, "Ask questions per person per hour"),
    "feedback_user_hourly_limit": ("20", int, "Feedback items per person per hour"),
    "monitor_warn_percent": ("80", float, "Server monitor: warning above this % (CPU, memory, disk)"),
    "monitor_critical_percent": ("90", float, "Server monitor: critical above this %"),
    "monitor_keep_days": ("7", int, "Server monitor: days of history to keep"),
    "footer_copyright": ("© {year} Change³. All rights reserved.", str, "Footer: copyright line ({year} becomes this year)"),
    "footer_email": ("info@changecubed.co.za", str, "Footer: contact email"),
    "footer_site_url": ("https://www.changecubed.co.za", str, "Footer: Changecubed website"),
    "footer_store_url": ("https://apps.changecubed.co.za", str, "Footer: Changecubed apps store"),
    "close_email_subject": ("Update on your feedback for {app}", str, "Subject of the email sent when an item is closed"),
}


def get(db: Session, key: str):
    default, typ, _ = DEFAULTS[key]
    row = db.get(Setting, key)
    raw = row.value if row else default
    try:
        return typ(raw)
    except ValueError:
        return typ(default)


def all_settings(db: Session) -> list[dict]:
    return [{"key": k, "value": str(get(db, k)), "label": label} for k, (_, _, label) in DEFAULTS.items()]


def put(db: Session, key: str, value: str) -> None:
    if key not in DEFAULTS:
        raise KeyError(key)
    DEFAULTS[key][1](value)  # raises ValueError if it is the wrong type
    row = db.get(Setting, key)
    if row:
        row.value = value
    else:
        db.add(Setting(key=key, value=value))
