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
- **Apps**: the app registry. Admins add apps, edit each app's help guide and suggested questions, and make new secrets.
- **Users**: admins add the people who work on the dashboard.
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
4. Optionally, call the heartbeat from the app's backend on start-up and every few minutes, so the Overview shows it as live with its version.

## Tokens and billing

The Ask bot's AI use is counted in **tokens**, per app and per person, never in rands. The Overview shows the tokens used and the billable tokens, which is the tokens used times the markup in **Settings** (16 times by default). Whether an app's tokens are part of its price or sold separately through a wallet is decided per app.

## Signing in

- If the email you type is not a dashboard user, the sign-in page says **invalid username**.
- After five wrong passwords, the account is locked for 15 minutes. Use **Forgot password?** to get a reset link by email. The link works for 30 minutes.

## Who to contact

Email info@changecubed.co.za.
