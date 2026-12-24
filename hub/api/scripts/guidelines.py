"""The deployment guidelines as Shanu wrote them. init_db adds any of these the database does not have yet (matched by
title), so a new one here reaches existing installs; everything else is edited on the dashboard's Checklist screen."""

GUIDELINES = [
    ("Dynamic, nothing hardcoded", "Nothing is hardcoded that should be stored in a database. Build dynamic apps, not static ones."),
    ("UI through the webagency project", "The UI has been run through the webagency project to elevate the design."),
    ("Admin account", "Admin is shanu@changecubed. The password is stored in downloads/admin_password, never in code."),
    ("Feedback and Ask", "Users can log feedback, bugs and anything that doesn't work, and ask the bot questions. Questions it can't answer are logged as bugs."),
    ("On the central dashboard", "The app is registered on this dashboard, its feedback arrives here, closing an item emails the user, and the username is stored on every item."),
    ("Cyber-security service run", "Changecubed's cyber-security as a service has been run on the app and its issues understood."),
    ("AI tokens decided", "If the app uses AI tokens: sold as part of the app or separately through wallets. Currency is tokens, not rands. Default markup 16x the token cost."),
    ("Apps store decided", "Decided whether the app is deployed to the Changecubed apps store."),
    ("Help file", "The app has a help file."),
    ("Process map", "A clickable graphical process map shows how the system works, from high level down to each screen."),
    ("Own repository", "The app works in its own repository, separate from any other app."),
    ("Changecubed footer", "Every page has the Changecubed footer with info@changecubed.co.za."),
    ("Email checked at sign-in", "Sign-in and login check that the email exists. An invalid address shows \"invalid username\"."),
    ("Forgot password", "There is a forgot password option."),
    ("Non-root, minimal ports", "The app runs as a non-root user and exposes only the ports it needs."),
    ("Automated tests pass in CI", "There are automated tests and they pass in CI."),
    ("Light and dark mode", "A sun/moon switch changes between light and dark mode on every page, and the choice is remembered."),
    ("Favicon", "The app has its own favicon, so it is easy to find among open browser tabs."),
    ("QA: layout and alignment", "Every screen is checked at desktop and phone widths: content is centred, and forms, labels, textboxes and buttons line up with consistent sizes and spacing."),
    ("QA: hover states readable", "Hovering over any card, button, link, row or menu item keeps its text readable: the hover colour still contrasts with the text (at least 4.5:1 for normal text) in both light and dark mode, and nothing turns white on white or dark on dark."),
    ("Nightly backups to CipherVault", "The app's data is backed up every night to CipherVault (S3 bucket backups at https://s3.ciphervault.online), and a restore has been tested."),
    ("Animated sign-in background", "Every app's sign-in page follows the Vantage Recon layout (vantagepc.co.za/recon/login), in the app's own colours, not forced to the Changecubed theme: a split screen with a darkened hero image and the app's headline on the left; the sign-in form on the right on a light panel with an animated dot grid and soft colour glows; and a floating, rounded menu bar across the top. The form stays readable in light and dark mode, and on phones the hero stacks above the form."),
]
