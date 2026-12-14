# Appdeployed: Changecubed feedback hub, dashboard and shared widget

One place for the feedback, bugs and unanswered Ask questions of every deployed Changecubed app. Each app keeps its
own repo and only knows two things: the hub's address and its own secret.

```
 App (own repo)                    This repo
 ┌──────────────────────┐          ┌──────────────────────────────────────────┐
 │ widget.js panel      │──HTTPS──▶│ hub/api        FastAPI + SQL Server       │
 │ /api/feedback-token  │          │   /v1/apps/{slug}/...  (apps call this)   │
 │ heartbeat on deploy  │──HTTPS──▶│   /api/...             (dashboard only)   │
 └──────────────────────┘          │ hub/dashboard  Next.js: all apps + items  │
                                   │ widget/        the shared Ask/Feedback UI │
                                   └──────────────────────────────────────────┘
```

| Folder | What it is |
|---|---|
| `hub/api` | The feedback API and its database: app registry, items (feedback, bugs, unanswered Asks), token usage, settings, dashboard users. |
| `hub/dashboard` | The dashboard: Overview of every app, Items, Apps (registry), Checklist (every production app against every deployment guideline), Users, Settings, How it works (clickable map), Help. |
| `hub/deploy/vm` | Install on the apps VM, the same way as Partner Network (user-level systemd, Caddy, SQL Server). |
| `widget` | The Ask / Feedback panel every app embeds, plus token-signing helpers for Python and Node. |

## Adding the panel to an app

1. On the dashboard, **Apps → Add an app**. Put the app's address under *Sites allowed to show the panel*, paste its
   help guide and suggested questions. Copy the signing secret (shown once) into the app's `.env` as `FEEDBACK_SECRET`.
2. Add `/api/feedback-token` to the app's backend. It returns `{"token": ...}` for the signed-in person, signed with
   `widget/server/python/feedback_token.py` or `widget/server/node/feedbackToken.js`.
3. Add the script tag (the Apps screen shows it with the right values):
   ```html
   <script src="https://feedback.changecubed.co.za/widget.js" data-app="partner-network"
           data-hub="https://feedback.changecubed.co.za" data-token-url="/api/feedback-token" defer></script>
   ```
   For the standard Changecubed footer (logo, © Change³ line, info@changecubed.co.za, website and apps store links),
   add `<div data-changecubed-footer></div>` where the footer goes, or `data-footer="auto"` on the script tag to put
   it at the end of the page. Its text and links come from the hub's Settings, so changing them updates every app.
4. Optional but recommended: call `heartbeat()` from `feedback_token.py` (or POST `/v1/apps/{slug}/heartbeat` with
   header `X-App-Secret`) on start-up and every few minutes, so the Overview shows the app as live with its version.

An app's backend can also log items itself: `POST /v1/apps/{slug}/items` with `X-App-Secret` and
`{kind, message, user_email, user_name}`.

## How it fits the deployment checklist

| # | Guideline | Here |
|---|---|---|
| 1 | Nothing hardcoded that belongs in a DB | Apps, help guides, suggested questions, token markup, Ask limits and email subject are all in the database and edited on the dashboard. |
| 3 | Admin `shanu@changecubed`, password in `downloads/admin_password` | `scripts.init_db` creates or updates the admin from `ADMIN_EMAIL` and the file at `ADMIN_PASSWORD_FILE`. The password is never in code or `.env`. |
| 4 | Feedback + Ask; unanswered asks logged as bugs | The widget. The bot answers from the app's guide only; anything it can't answer becomes an `unanswered_ask` item. If the bot is off or busy, the question is still logged. |
| 5 | One dashboard; closing emails the user; username stored | Every item stores the person's email and name from a signed token. Closing emails them once, with the reply. |
| 7 | Tokens, not rands; 16x markup | Ask token usage is recorded per app and person. Overview shows tokens used and billable tokens at the markup in Settings (default 16). |
| 9 | Help file | `hub/HELP.md`, loaded into the dashboard's Help page and used by its own Ask bot. |
| 10 | Clickable process map | Dashboard → How it works. Four levels, every branch ends at a screen. |
| 11 | Own repo | Apps only depend on the hub's URL; this repo holds only the shared pieces. |
| 12 | Changecubed footer | Logo, "© 2026 Change³. All rights reserved.", info@changecubed.co.za, links to the website and apps store. One footer for every app, drawn by the shared widget from the hub's Settings; also on every dashboard page and email. |
| 13 | Email check at login → "invalid username" | Checked when the email field loses focus and again on submit. |
| 14 | Forgot password | Emailed link, 30 minutes, signs out other sessions. |
| 15 | Non-root, minimal ports | Both services run as the normal user (systemd `--user`, `NoNewPrivileges`) on 127.0.0.1 only. Only Caddy (80/443) faces the internet. |
| 17 | Light/dark switch | Sun/moon switch on every dashboard page; the widget's `[data-changecubed-theme-switch]` gives apps the same one. |
| 18 | Favicon | `hub/dashboard/src/app/icon.svg`. |
| 19, 20 | QA: alignment; readable hover states | Checked with Playwright at desktop and phone widths. `qa/hover-contrast.js` hovers every link, button and clickable row on the pages you give it, in light and dark, and fails on any hover text below WCAG AA contrast. It works on any app: `node qa/hover-contrast.js https://app.example/ ...`. |
| 16 | Tests in CI | `.github/workflows/ci.yml`: API (pytest + ruff), dashboard (typecheck, tests, build), widget (tests incl. cross-language token check). |

The guidelines themselves are in the database (loaded once from `hub/api/scripts/guidelines.py`) and grow from the
dashboard's Checklist screen, where each production app is ticked off against them.

Still to do from the checklist for this app itself: run the UI through the webagency project (2), run the
cyber-security service (6), and the apps-store question (8).

## Running locally

```bash
cd hub/api && python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
printf 'DATABASE_URL=sqlite:///./dev.db\nCOOKIE_SECURE=false\nFRONTEND_ORIGIN=http://localhost:3040\nADMIN_EMAIL=you@example.com\nADMIN_PASSWORD_FILE=%s\n' "$HOME/downloads/admin_password" > .env
mkdir -p static && cp ../../widget/src/changecubed-widget.js static/
.venv/bin/python -m scripts.init_db && .venv/bin/uvicorn app.main:app --port 8040
cd ../dashboard && npm ci && npm run dev        # http://localhost:3040
```

The dashboard reaches the API at `API_URL` (default `http://127.0.0.1:8040`). It is read when the dashboard is
**built**, so to use other ports set `API_URL` before `npm run build` (and `FRONTEND_ORIGIN` in `hub/api/.env`).

Without `SMTP_HOST`, emails are written to `hub/api/outbox/` as `.eml` files. Without `ASSISTANT_API_KEY`, every Ask
question is logged for the team instead of answered.

Tests: `cd hub/api && .venv/bin/python -m pytest`, `cd hub/dashboard && npm test`, `cd widget && npm test`.

After changing `hub/api/app/models.py`, run `python -m scripts.make_schema` and commit the new `db/001_schema.sql`
(or add a `002_...sql` migration once the database is live). A test fails if they drift.

## Deploying to the apps VM

Address: `https://feedback.changecubed.co.za` (DNS A record to the VM, "DNS only"). Caddy → dashboard on
127.0.0.1:3040 and API on 127.0.0.1:8040. Database `FeedbackHub`, login `FH_App` (rows only, no schema changes).

From this repo on the PC (Git Bash):

```bash
git -c core.autocrlf=false archive HEAD hub widget | ssh changecubed-vm 'mkdir -p ~/apps/feedback-hub && tar -x -C ~/apps/feedback-hub && bash ~/apps/feedback-hub/hub/deploy/vm/install.sh'
```

First time only, then:

1. `sudo bash ~/apps/feedback-hub/hub/deploy/vm/setup_root.sh` (database, login, nightly backup, Caddy block).
2. Put the admin password in `~/downloads/admin_password`, fill SMTP and (optionally) `ASSISTANT_API_KEY` in
   `~/apps/feedback-hub/hub/api/.env`, then run `install.sh` again: it runs `scripts.init_db`, which creates the admin.
3. `systemctl --user enable --now feedback-hub-api feedback-hub-web`.

`install.sh` runs `init_db` on every deploy, so the admin's password always matches `~/downloads/admin_password`.
Logs: `journalctl --user -u feedback-hub-api -n 100`.
