"""Create the tables, register the dashboard as an app (so it has its own feedback panel) and create or update the
first admin. Safe to run again: it never deletes anything.

    cd ~/apps/feedback-hub/api && .venv/bin/python -m scripts.init_db

The admin's address is ADMIN_EMAIL in api/.env. The password is read from ADMIN_PASSWORD_FILE (default
~/downloads/admin_password): it is never in code, in .env or on the command line."""
import secrets
import sys
from pathlib import Path

from sqlalchemy import func, inspect, select, text

from app.config import get_settings
from app.db import Base, SessionLocal, engine
from app.models import App, ChecklistItem, User
from app.routers.auth import HUB_APP_SLUG
from app.security import hash_password
from scripts.guidelines import GUIDELINES

HUB_GUIDE = (Path(__file__).resolve().parent.parent.parent / "HELP.md")


def add_missing_columns() -> list[str]:
    """Add nullable columns that newer versions added to existing tables (create_all only makes missing tables)."""
    added = []
    insp = inspect(engine)
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name not in have and col.nullable:
                    conn.execute(text(f"ALTER TABLE {table.name} ADD {col.name} {col.type.compile(dialect=engine.dialect)}"))
                    added.append(f"{table.name}.{col.name}")
    return added


def main() -> int:
    s = get_settings()
    Base.metadata.create_all(engine)
    for c in add_missing_columns():
        print(f"Added column {c}.")
    with SessionLocal() as db:
        hub = db.scalar(select(App).where(App.slug == HUB_APP_SLUG))
        guide = HUB_GUIDE.read_text(encoding="utf-8") if HUB_GUIDE.is_file() else ""
        if not hub:
            db.add(App(slug=HUB_APP_SLUG, name="Feedback dashboard", url=s.frontend_origin,
                       repo="shanuhoosen/Appdeployed", owner=s.admin_name,
                       allowed_origins=s.frontend_origin, signing_secret=secrets.token_urlsafe(40), help_guide=guide,
                       suggested_questions="How does it all work?\nHow do I close an item?\nHow do I add a new app?\n"
                                           "How do I add the feedback panel to an app?",
                       map_url="/map"))
            print(f"Registered the dashboard as app '{HUB_APP_SLUG}'.")
        else:
            if guide and hub.help_guide != guide:
                hub.help_guide = guide
                print("Updated the dashboard's help guide from HELP.md.")
            # The dashboard's own panel must be allowed from wherever the dashboard now runs (its address can change).
            origins = [o.strip() for o in hub.allowed_origins.splitlines() if o.strip()]
            if s.frontend_origin.rstrip("/") not in [o.rstrip("/") for o in origins]:
                hub.allowed_origins = "\n".join(origins + [s.frontend_origin.rstrip("/")])
                hub.url = s.frontend_origin
                print(f"Allowed the dashboard's feedback panel from {s.frontend_origin}.")

        have = {t.lower() for t in db.scalars(select(ChecklistItem.title)).all()}
        number = db.scalar(select(func.max(ChecklistItem.number))) or 0
        added = 0
        for title, text in GUIDELINES:
            if title.lower() not in have:
                number += 1
                added += 1
                db.add(ChecklistItem(number=number, title=title, description=text))
        if added:
            print(f"Added {added} deployment guideline(s) to the checklist.")

        if s.admin_email:
            pw_file = Path(s.admin_password_file).expanduser()
            if not pw_file.is_file():
                print(f"Admin not created: {pw_file} does not exist. Put the admin password in it and run this again.")
                db.commit()
                return 1
            password = pw_file.read_text(encoding="utf-8").strip()
            if len(password) < 12:
                print(f"Admin not created: the password in {pw_file} must be at least 12 characters.")
                db.commit()
                return 1
            email = s.admin_email.strip().lower()
            admin = db.scalar(select(User).where(func.lower(User.email) == email))
            if admin:
                admin.password_hash, admin.role, admin.active = hash_password(password), "admin", True
                print(f"Admin {email}: password updated from {pw_file}.")
            else:
                db.add(User(email=email, full_name=s.admin_name, role="admin", password_hash=hash_password(password)))
                print(f"Admin {email} created with the password from {pw_file}.")
        db.commit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
