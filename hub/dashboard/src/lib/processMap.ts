// The clickable "How it works" map. Each step either opens a more detailed map (`drill`) or goes to the screen
// where that step happens (`href`). Level 1 is the whole system; the lowest level is a screen.

export type Step = { id: string; title: string; text: string; drill?: string; href?: string };
export type Level = { id: string; title: string; intro: string; parent?: string; steps: Step[] };

export const LEVELS: Record<string, Level> = {
  top: {
    id: "top",
    title: "How it all works",
    intro: "Every app sends its feedback and Ask questions to one hub. The team works through them on this dashboard, and the person is emailed when their item is closed.",
    steps: [
      { id: "apps", title: "Apps", text: "Each app, in its own repo, embeds the Ask / Feedback panel.", drill: "apps" },
      { id: "hub", title: "Feedback hub", text: "One API and one database for every app's feedback.", drill: "hub" },
      { id: "dash", title: "Dashboard", text: "All apps and all open items on one screen.", drill: "dash" },
      { id: "close", title: "Close and email", text: "Closing an item emails the person who raised it.", drill: "close" },
    ],
  },
  apps: {
    id: "apps", parent: "top", title: "Inside an app",
    intro: "The person never leaves the app. The panel proves who they are with a token the app's own backend signs.",
    steps: [
      { id: "signin", title: "Person signs in", text: "The app checks the email exists (\"invalid username\" if not)." },
      { id: "token", title: "App signs a token", text: "The app's backend signs the person's email and name with its secret." },
      { id: "ask", title: "Ask tab", text: "The bot answers from the app's help guide. Questions it can't answer are logged.", drill: "ask" },
      { id: "fb", title: "Feedback tab", text: "Bugs, broken things, ideas. The person sees the status and reply under My feedback." },
    ],
  },
  ask: {
    id: "ask", parent: "apps", title: "The Ask bot",
    intro: "The bot only sees the app's guide, the screen name and the question. It cannot see records.",
    steps: [
      { id: "q", title: "Question", text: "Typed, or picked from the suggested questions set on the app." },
      { id: "guide", title: "Help guide", text: "Each app's guide is stored in the registry and edited on the Apps screen.", href: "/apps" },
      { id: "answer", title: "Answer or log", text: "Not in the guide? It becomes an Unanswered Ask item for the team.", href: "/items?kind=unanswered_ask" },
      { id: "tokens", title: "Tokens counted", text: "AI tokens are recorded per app and shown with the markup on the Overview.", href: "/" },
    ],
  },
  hub: {
    id: "hub", parent: "top", title: "The feedback hub",
    intro: "One small API in its own repo. Apps stay separate: they only know the hub's address and their own secret.",
    steps: [
      { id: "registry", title: "App registry", text: "Every app: address, repo, owner, allowed sites, guide, secret.", href: "/apps" },
      { id: "items", title: "Items", text: "Each item stores the app, the person's email and name, status and reply.", href: "/items" },
      { id: "heartbeat", title: "Heartbeat", text: "Apps check in on deploy and every few minutes, so you see what is live.", href: "/" },
      { id: "server", title: "Server monitor", text: "CPU, memory, disk and network of the VM live and over a week, and what each app uses: click an app for its processes, ports, uptime and history.", href: "/server" },
      { id: "backups", title: "Backups", text: "Each app's folder and databases in last night's encrypted CipherVault backup, and the weekly restore test.", href: "/backups" },
      { id: "settings", title: "Settings", text: "Token markup and Ask limits live in the database, not in code.", href: "/settings" },
    ],
  },
  dash: {
    id: "dash", parent: "top", title: "The dashboard",
    intro: "Work through every app's updates from one list.",
    steps: [
      { id: "overview", title: "Overview", text: "Every app, whether it is live, open items and tokens used.", href: "/" },
      { id: "list", title: "Items", text: "Filter by app, type and status, or search by person.", href: "/items?status=open" },
      { id: "detail", title: "Item", text: "Read it, reply, move it along, close it.", drill: "close" },
      { id: "checklist", title: "Checklist", text: "Every app in production against every deployment guideline.", href: "/checklist" },
    ],
  },
  close: {
    id: "close", parent: "top", title: "Closing an item",
    intro: "Closing is how the loop ends for the person who raised it.",
    steps: [
      { id: "reply", title: "Write a reply", text: "Optional, but it goes in the email and under My feedback.", href: "/items?status=open" },
      { id: "status", title: "Set Closed", text: "In progress and Planned show up for the person too." },
      { id: "email", title: "Email sent", text: "To the stored email, once, with your reply. The item shows when it was sent." },
    ],
  },
};

export function trail(id: string): Level[] {
  const out: Level[] = [];
  let cur: Level | undefined = LEVELS[id];
  while (cur) {
    out.unshift(cur);
    cur = cur.parent ? LEVELS[cur.parent] : undefined;
  }
  return out;
}
