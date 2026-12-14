// @vitest-environment jsdom
import { describe, it, expect, vi, beforeEach } from "vitest";
import { createRequire } from "module";
const require = createRequire(import.meta.url);
const { Widget } = require("../src/changecubed-widget.js");

function res(status, body) {
  return Promise.resolve({ ok: status < 400, status, json: () => Promise.resolve(body) });
}

function hub(routes) {
  const calls = [];
  const fetch = vi.fn((url, opts = {}) => {
    calls.push({ url, opts });
    const key = (opts.method || "GET") + " " + url.replace("https://hub.test/v1/apps/demo", "");
    const handler = routes[key];
    return handler ? handler(opts) : res(404, { detail: "not found" });
  });
  return { fetch, calls };
}

const tick = () => new Promise((r) => setTimeout(r, 0));
const CONFIG = { name: "Partner Network", ask_enabled: true, map_url: "/how-it-works",
  suggested_questions: ["How does it all work?", "How do I approve a new sign-up?"] };

describe("widget", () => {
  beforeEach(() => { document.body.innerHTML = ""; });

  it("draws the panel from the hub's config", async () => {
    const { fetch } = hub({ "GET /config": () => res(200, CONFIG) });
    const w = new Widget({ app: "demo", hub: "https://hub.test/", getToken: () => "tok", fetch });
    await w.mount();
    const root = w.root;
    const chips = [...root.querySelectorAll(".chip")].map((c) => c.textContent);
    expect(chips).toEqual(CONFIG.suggested_questions);
    expect(root.querySelector(".map").getAttribute("href")).toBe("/how-it-works");
    expect(root.querySelector(".intro").textContent).toContain("Partner Network");
    expect(root.querySelector(".hint").textContent).toBe("Leave out client names and private details.");
    expect(root.querySelector(".panel").hasAttribute("hidden")).toBe(true);
    root.querySelector(".launcher").click();
    expect(root.querySelector(".panel").hasAttribute("hidden")).toBe(false);
  });

  it("asks with the user token and shows the logged note", async () => {
    const { fetch, calls } = hub({
      "GET /config": () => res(200, CONFIG),
      "POST /ask": () => res(200, { answer: "I couldn't find that.", logged: true, item_id: 4 }),
    });
    const w = new Widget({ app: "demo", hub: "https://hub.test", getToken: () => "tok-123", fetch });
    await w.mount();
    await w.ask("How do I export?");
    const ask = calls.find((c) => c.url.endsWith("/ask"));
    expect(ask.opts.headers["X-User-Token"]).toBe("tok-123");
    expect(JSON.parse(ask.opts.body).messages).toEqual([{ role: "user", text: "How do I export?" }]);
    const msgs = [...w.root.querySelectorAll(".msg")].map((m) => m.textContent);
    expect(msgs[0]).toBe("How do I export?");
    expect(msgs[1]).toBe("I couldn't find that.");
    expect(msgs[2]).toContain("Logged for the team");
  });

  it("sends feedback and lists my items with status and reply", async () => {
    const { fetch, calls } = hub({
      "GET /config": () => res(200, CONFIG),
      "POST /feedback": () => res(201, { id: 1 }),
      "GET /feedback/mine": () => res(200, [{ id: 1, kind: "bug", message: "Save fails", status: "closed",
        reply: "Fixed", created_at: "2026-12-13T08:00:00" }]),
    });
    const w = new Widget({ app: "demo", hub: "https://hub.test", getToken: () => "t", fetch });
    await w.mount();
    w.message.value = "Save fails";
    w.kind.value = "bug";
    await w.send();
    const sent = JSON.parse(calls.find((c) => c.url.endsWith("/feedback")).opts.body);
    expect(sent).toMatchObject({ kind: "bug", message: "Save fails" });
    expect(w.message.value).toBe("");
    const item = w.root.querySelector(".item");
    expect(item.textContent).toContain("Closed");
    expect(item.textContent).toContain("Reply: Fixed");
  });

  it("refuses an empty message without calling the hub", async () => {
    const { fetch, calls } = hub({ "GET /config": () => res(200, CONFIG) });
    const w = new Widget({ app: "demo", hub: "https://hub.test", getToken: () => "t", fetch });
    await w.mount();
    await w.send();
    expect(w.fbErr.textContent).toBe("Please tell us a little more.");
    expect(calls.length).toBe(1);
  });

  it("gets the token from the app's own endpoint and shows hub errors", async () => {
    const fetch = vi.fn((url, opts = {}) => {
      if (url === "/api/feedback-token") return res(200, { token: "from-app" });
      if (url.endsWith("/config")) return res(200, CONFIG);
      return res(429, { detail: "That is a lot of questions." });
    });
    const w = new Widget({ app: "demo", hub: "https://hub.test", tokenUrl: "/api/feedback-token", fetch });
    await w.mount();
    await w.ask("Hello?");
    expect(fetch.mock.calls.some((c) => c[0] === "/api/feedback-token")).toBe(true);
    expect(w.root.querySelector(".msg.note").textContent).toBe("That is a lot of questions.");
  });

  it("asks people to sign in when the app gives no token", async () => {
    const fetch = vi.fn((url) => url.endsWith("/config") ? res(200, CONFIG) : res(401, {}));
    const w = new Widget({ app: "demo", hub: "https://hub.test", tokenUrl: "/api/feedback-token", fetch });
    await w.mount();
    await w.ask("Hello?");
    await tick();
    expect(w.root.querySelector(".msg.note").textContent).toBe("Please sign in to use this panel.");
  });

  it("text from the hub is never treated as HTML", async () => {
    const { fetch } = hub({ "GET /config": () => res(200, { ...CONFIG, suggested_questions: ["<img src=x onerror=alert(1)>"] }) });
    const w = new Widget({ app: "demo", hub: "https://hub.test", getToken: () => "t", fetch });
    await w.mount();
    expect(w.root.querySelector("img")).toBeNull();
    expect(w.root.querySelector(".chip").textContent).toBe("<img src=x onerror=alert(1)>");
  });
});

describe("footer", () => {
  const { footer } = require("../src/changecubed-widget.js");

  it("draws the standard footer from the hub's brand settings", async () => {
    const fetch = vi.fn(() => res(200, { copyright: "© 2026 Change³. All rights reserved.", email: "info@changecubed.co.za",
      site_url: "https://www.changecubed.co.za", store_url: "https://apps.changecubed.co.za", logo_url: "https://hub.test/brand/logo-on-dark.svg" }));
    const host = document.createElement("div");
    await footer(host, { hub: "https://hub.test", fetch });
    const root = host.shadowRoot;
    expect(root.textContent).toContain("© 2026 Change³. All rights reserved.");
    const links = [...root.querySelectorAll("a")].map((a) => [a.textContent, a.getAttribute("href")]);
    expect(links).toEqual([["info@changecubed.co.za", "mailto:info@changecubed.co.za"],
      ["changecubed.co.za", "https://www.changecubed.co.za"], ["Apps store", "https://apps.changecubed.co.za"]]);
    expect(root.querySelector("img").getAttribute("src")).toBe("https://hub.test/brand/logo-on-dark.svg");
  });

  it("falls back to the defaults and refuses unsafe links", async () => {
    const host = document.createElement("div");
    await footer(host, { hub: "https://hub.test", fetch: () => res(200, { store_url: "javascript:alert(1)" }) });
    expect(host.shadowRoot.querySelectorAll("a")[2].getAttribute("href")).toBe("https://apps.changecubed.co.za");
    const offline = document.createElement("div");
    await footer(offline, { hub: "https://hub.test", fetch: () => Promise.reject(new Error("down")) });
    expect(offline.shadowRoot.textContent).toContain("info@changecubed.co.za");
  });
});

describe("light and dark", () => {
  const { themeSwitch, footer, Widget } = require("../src/changecubed-widget.js");
  const flush = () => new Promise((r) => setTimeout(r, 0));

  it("panel and footer follow the page theme, and the switch sets and saves it", async () => {
    document.documentElement.setAttribute("data-theme", "dark");
    const w = new Widget({ app: "demo", hub: "https://hub.test", getToken: () => "t", fetch: () => res(200, CONFIG) });
    await w.mount();
    const panelHost = document.getElementById("changecubed-feedback");
    const foot = document.createElement("div");
    await footer(foot, { hub: "https://hub.test", fetch: () => res(200, { logo_url: "/d.svg", logo_light_url: "/l.svg" }) });
    expect(panelHost.getAttribute("data-theme")).toBe("dark");
    const sw = themeSwitch(document.createElement("div"));
    const [light] = sw.shadowRoot.querySelectorAll("button");
    light.click();
    await flush();
    expect(document.documentElement.getAttribute("data-theme")).toBe("light");
    expect(localStorage.getItem("cc-theme")).toBe("light");
    expect(panelHost.getAttribute("data-theme")).toBe("light");
    expect(foot.getAttribute("data-theme")).toBe("light");
    expect(foot.shadowRoot.querySelector("img").getAttribute("src")).toBe("https://hub.test/l.svg");
    expect(light.getAttribute("aria-pressed")).toBe("true");
  });
});
