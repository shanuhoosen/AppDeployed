"""Tables. One database holds every app's feedback; each row names its app and the person who raised it."""
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Unicode, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


ITEM_KINDS = ("bug", "broken", "slow", "confusing", "idea", "feedback", "unanswered_ask")
ITEM_STATUSES = ("new", "in_progress", "planned", "closed")
ROLES = ("admin", "staff")
CHECK_STATUSES = ("pending", "pass", "fail", "na")


class User(Base):
    """People who sign in to the dashboard (not the users of the apps)."""
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    full_name: Mapped[str] = mapped_column(Unicode(120))
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role: Mapped[str] = mapped_column(String(10), default="staff")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class LoginSession(Base):
    __tablename__ = "login_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class PasswordReset(Base):
    __tablename__ = "password_resets"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class App(Base):
    """The app registry: every deployed app, its help guide for the Ask bot and the origins its widget runs on."""
    __tablename__ = "apps"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(60), unique=True)
    name: Mapped[str] = mapped_column(Unicode(120))
    url: Mapped[str | None] = mapped_column(String(300), nullable=True)
    repo: Mapped[str | None] = mapped_column(String(200), nullable=True)
    owner: Mapped[str | None] = mapped_column(Unicode(120), nullable=True)
    version: Mapped[str | None] = mapped_column(String(60), nullable=True)
    allowed_origins: Mapped[str] = mapped_column(Unicode(), default="")          # one per line
    signing_secret: Mapped[str] = mapped_column(String(128))                 # signs user tokens and server calls
    help_guide: Mapped[str] = mapped_column(Unicode(), default="")         # what the Ask bot answers from
    suggested_questions: Mapped[str] = mapped_column(Unicode(), default="")  # one per line
    map_url: Mapped[str | None] = mapped_column(String(300), nullable=True)  # the app's "How it works (map)" page
    install_dir: Mapped[str | None] = mapped_column(String(120), nullable=True)  # its folder under APPS_DIR; slug if empty
    ask_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    in_production: Mapped[bool] = mapped_column(Boolean, default=False)
    production_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Item(Base):
    """One piece of feedback, bug, or Ask question the bot could not answer."""
    __tablename__ = "items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id"))
    kind: Mapped[str] = mapped_column(String(20))
    message: Mapped[str] = mapped_column(Unicode())
    page: Mapped[str | None] = mapped_column(String(300), nullable=True)
    device: Mapped[str | None] = mapped_column(String(300), nullable=True)
    user_email: Mapped[str] = mapped_column(String(254))        # who raised it: always stored
    user_name: Mapped[str | None] = mapped_column(Unicode(120), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="new")
    reply: Mapped[str | None] = mapped_column(Unicode(), nullable=True)
    handled_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    notified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    __table_args__ = (Index("ix_items_app_status", "app_id", "status"), Index("ix_items_user", "user_email"))


class TokenUsage(Base):
    """AI tokens used by the Ask bot, per app and person, so they can be billed in tokens."""
    __tablename__ = "token_usage"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id"))
    user_email: Mapped[str] = mapped_column(String(254))
    model: Mapped[str] = mapped_column(String(60))
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    __table_args__ = (Index("ix_usage_app_time", "app_id", "created_at"),)


class Setting(Base):
    """Values an admin changes from the dashboard. Defaults are in settings_store.DEFAULTS."""
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[str] = mapped_column(Unicode())


class ChecklistItem(Base):
    """One deployment guideline every app is checked against before production. The list grows from the dashboard."""
    __tablename__ = "checklist_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    number: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(Unicode(200))
    description: Mapped[str] = mapped_column(Unicode(), default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class AppCheck(Base):
    """Where one app stands on one guideline, who checked it and when."""
    __tablename__ = "app_checks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id"))
    item_id: Mapped[int] = mapped_column(ForeignKey("checklist_items.id"))
    status: Mapped[str] = mapped_column(String(10), default="pending")
    note: Mapped[str | None] = mapped_column(Unicode(), nullable=True)
    checked_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    __table_args__ = (UniqueConstraint("app_id", "item_id", name="uq_app_checks_app_item"),)


class ServerSample(Base):
    """One reading of the server's hardware, taken every minute and kept for a week."""
    __tablename__ = "server_samples"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    taken_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    cpu_percent: Mapped[float] = mapped_column(Float)
    memory_percent: Mapped[float] = mapped_column(Float)
    disk_percent: Mapped[float] = mapped_column(Float)
    net_in_bps: Mapped[float] = mapped_column(Float)
    net_out_bps: Mapped[float] = mapped_column(Float)
    load_1m: Mapped[float | None] = mapped_column(Float, nullable=True)


class AppUsageSample(Base):
    """One app's share of the server, taken every minute and kept as long as the server readings."""
    __tablename__ = "app_usage_samples"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id"))
    taken_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    cpu_percent: Mapped[float] = mapped_column(Float)
    memory_bytes: Mapped[float] = mapped_column(Float)
    processes: Mapped[int] = mapped_column(Integer)
    __table_args__ = (Index("ix_app_usage_app_time", "app_id", "taken_at"),)
