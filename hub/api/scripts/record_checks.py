"""Record checklist results for one app from a JSON file (used for QA runs; the dashboard is the normal way).

    python -m scripts.record_checks ../checklist/feedback-hub.json

Results are matched to guidelines by title and stored as checked by the first admin, with the file's note
prefixed so it is clear who did the check. Existing results for those guidelines are replaced."""
import json
import sys

from sqlalchemy import select

from app.db import SessionLocal
from app.models import App, AppCheck, ChecklistItem, User, utcnow


def main(path: str) -> int:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    with SessionLocal() as db:
        app = db.scalar(select(App).where(App.slug == data["app"]))
        if not app:
            print(f"No app '{data['app']}'.")
            return 1
        admin = db.scalar(select(User).where(User.role == "admin").order_by(User.id))
        items = {i.title: i for i in db.scalars(select(ChecklistItem)).all()}
        done, missing = 0, []
        for title, (status, note) in data["results"].items():
            item = items.get(title)
            if not item:
                missing.append(title)
                continue
            c = db.scalar(select(AppCheck).where(AppCheck.app_id == app.id, AppCheck.item_id == item.id))
            if not c:
                c = AppCheck(app_id=app.id, item_id=item.id)
                db.add(c)
            c.status, c.note = status, f"{data.get('checked_by_note', 'QA')}: {note}"
            c.checked_by, c.checked_at = (admin.id if admin else None), utcnow()
            done += 1
        db.commit()
    print(f"Recorded {done} result(s) for {data['app']}." + (f" Not found: {', '.join(missing)}" if missing else ""))
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
