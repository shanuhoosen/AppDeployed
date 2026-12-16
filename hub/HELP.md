# Help: Changecubed feedback dashboard

The dashboard collects feedback, bugs and unanswered Ask questions from every Changecubed app in one place, so the team can work through them from one list. Each app stays in its own repo; it only sends its feedback here.

## How does it all work?

1. Every app shows the **Ask / Feedback** panel (the button at the bottom right).
2. In the **Ask** tab, people ask how to do something. The bot answers from that app's help guide. If the guide does not cover the question, the question is logged here as an **Unanswered Ask** item.
3. In the **Feedback** tab, people report bugs, things that don't work, slowness, confusing steps or ideas.
4. Every item stores the app and the person's email and name.
5. You work through items on this dashboard. When you close an item, the person is emailed, with your reply.

The **How it works** screen shows this as a clickable map. Click a step to see more detail, down to the screen where it happens.

## Screens

- **Overview**: every app, whether it is live (it checked in during the last 30 minutes), its open, unanswered and closed items, and the AI tokens it used in the last 30 days.
- **Items**: every item from every app. Filter by app, status and type, or search by message or person. Click a row to open it.
- **Apps**: the app registry. Admins add apps, edit each app's help guide and suggested questions, mark apps as **In production**, and make new secrets.
- **Checklist**: pick an app from the dropdown to see it against every deployment guideline, or see all apps side by side, with who checked each one, when, and a note.
- **Users**: admins add the people who work on the dashboard.
- **Server** (admins only): the server's CPU, memory, disk and network live (updated every 2 seconds) and over the last hour, day or week, its disks, its busiest processes and **Apps on this server**: what each app uses (CPU, memory, processes, folder size). Click an app for its own screen: its processes with listening ports and start times, how long it has been up, and its CPU and memory over the last hour, day or week. Warning and critical levels are set in **Settings**.
- **Backups** (admins only): whether each app was in last night's off-site backup to CipherVault: its folder (size and number of files) and the databases it uses, each with the result of the latest restore test. Also shows when the last backup ran, how much is stored, and anything backed up that no app claims (such as the Docker stack). A red **Not backed up** means the app's folder or a database dump is missing; amber **Check** means the backup is more than a day old, finished with warnings, or a restore test failed.
- **Settings**: token markup and Ask limits.
- **Help**: this page.

## How do I close an item?

1. Open **Items** and click the item.
2. Write a reply if you want one. It is shown in the person's **My feedback** list and in the closing email.
3. Press **Close and email**. The email goes once, to the address stored on the item. The item then shows when the email was sent.

You can also set an item to **In progress** or **Planned** with **Save**. The person sees that status in the app, but is not emailed.

## How do I add a new app?

1. Open **Apps** and press **Add an app** (admins only).
2. Fill in the short name (for example `partner-network`), the name, the app's address and repo.
3. Under **Sites allowed to show the panel**, put the app's address, for example `https://partners.changecubed.co.za`.
4. Paste the app's help guide and a few suggested questions. The Ask bot answers only from the guide.
5. Press **Save**. Copy the signing secret that appears: it is shown only once. It goes in the app's `.env` as `FEEDBACK_SECRET`.

## How do I add the feedback panel to an app?

1. Register the app (see above) and put its secret in the app's `.env` as `FEEDBACK_SECRET`.
2. Add an endpoint to the app's backend, `/api/feedback-token`, that returns a signed token for the signed-in person. The signing code for Python and Node is in the **Appdeployed** repo, under `widget/server/`.
3. Add the script tag shown on the **Apps** screen to the app's pages.
4. For the standard Changecubed footer, add `<div data-changecubed-footer></div>` where it should appear. Its copyright line, email and links are edited in **Settings** and change in every app at once.
5. Optionally, call the heartbeat from the app's backend on start-up and every few minutes, so the Overview shows it as live with its version.

## How do I use the deployment checklist?

1. On **Apps**, edit the app and tick **In production** when it goes live. It then appears on **Checklist**.
2. On **Checklist**, pick the app from the **App** dropdown (or leave it on **All apps** to compare them side by side). Click a guideline to record the result for that app and guideline: **Passed**, **Failed**, **Not applicable** or **Not checked**, with a note on what was checked or what is missing.
3. Each app's column shows how many guidelines it has passed. Not applicable ones are left out of the count. The Overview shows the same count on each app's card.
4. To add a guideline, use **Add a guideline** at the bottom of the Checklist screen (admins only). It appears for every app as **Not checked**.

Every app is in the dropdown, live or not, so you can check an app before it goes live. On **All apps**, tick **Also show apps not yet in production** to include them in the side-by-side view. Each app card on the Overview links straight to that app's checklist.

## Tokens and billing

The Ask bot's AI use is counted in **tokens**, per app and per person, never in rands. The Overview shows the tokens used and the billable tokens, which is the tokens used times the markup in **Settings** (16 times by default). Whether an app's tokens are part of its price or sold separately through a wallet is decided per app.

## Signing in

- If the email you type is not a dashboard user, the sign-in page says **invalid username**.
- After five wrong passwords, the account is locked for 15 minutes. Use **Forgot password?** to get a reset link by email. The link works for 30 minutes.

## Who to contact

Email info@changecubed.co.za.

## How is each app's use on the Server screen worked out?

Every app lives in its own folder under the apps folder on the server (`~/apps/<app>` on the VM) and its services run from there. A process counts towards an app when it runs from that app's folder, so workers and child processes count too. The folder is the app's short name unless you set **Folder on the server** on the Apps screen. Processes running from a folder that no app is registered for are listed under the table so nothing is missed. A reading for each app is kept every minute for the history charts. A restart shows on the app's screen as a later start time and a short uptime.

## How do backups work?
Every night at 03:30 the server runs `cv-backup`: it dumps every SQL Server and PostgreSQL database (also those in Docker) and copies any SQLite database files in the app folders, then copies the dumps, every app folder (with its .env), the server's settings and Docker volumes to the **backups** bucket at CipherVault, encrypted. It keeps 14 daily, 8 weekly and 12 monthly copies. Every Sunday at 05:30 it restores the latest copy into throwaway databases, checks them and deletes them. After each run it writes a small status file that the **Backups** screen reads; the hub never sees the CipherVault keys. On the server: `sudo cv-backup status` shows the snapshots, `sudo cv-backup restore PATH` restores a folder or file into /var/tmp/cv-restore without touching the live one. SQLite database files inside an app's folder are copied safely and integrity-checked too. Which databases belong to an app is worked out from the database name in its .env files, the Docker Compose folder (or compose file) of a database container, and where a SQLite file lives.
