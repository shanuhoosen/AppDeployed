/*!
 * Changecubed Ask / Feedback panel. One file, no dependencies. Every Changecubed app embeds it:
 *
 *   <script src="https://feedback.changecubed.co.za/widget.js"
 *           data-app="partner-network"
 *           data-hub="https://feedback.changecubed.co.za"
 *           data-token-url="/api/feedback-token" defer></script>
 *
 * The standard Changecubed footer (logo, copyright, email, website and apps store links) is drawn into any element
 * with a data-changecubed-footer attribute, or at the end of the page with data-footer="auto" on the script tag.
 * Its text and links come from the hub (/v1/brand, edited in the dashboard's Settings).
 *
 * Light / dark: the panel and footer follow data-theme="light|dark" on <html> (or the system setting). For the standard
 * sun/moon switch, add an element with data-changecubed-theme-switch where it should appear.
 *
 * data-token-url is an endpoint on the app's own backend that returns {"token": "..."} for the signed-in person
 * (see server/ for the signing helpers). Everything the panel shows (suggested questions, map link, answers) comes
 * from the hub, so nothing about the app is hardcoded here.
 */
(function (global) {
  "use strict";

  var KINDS = [
    ["bug", "Bug"], ["broken", "Something doesn't work"], ["slow", "Slow"],
    ["confusing", "Confusing"], ["idea", "Idea"], ["feedback", "Other feedback"]
  ];
  var STATUS = { new: "New", in_progress: "In progress", planned: "Planned", closed: "Closed" };

  var CSS = [
    ":host{all:initial;--bg:#1a2030;--ln:#2b3447;--ln2:#3b4a66;--fl:#111827;--fln:#4b5b7a;--t:#e5e7eb;--t2:#cbd5e1;--mu:#9ca3af;--chip:#273043;--ac:#0f766e;--onac:#ecfeff;--focus:#5eead4;--lk:#60a5fa;--nb:#3b2f13;--nl:#6b5420;--nt:#fde68a;--okb:#14532d;--rep:#a7f3d0;--err:#fca5a5}"+
    ":host([data-theme=light]){--bg:#ffffff;--ln:#e2e5ea;--ln2:#c4cad4;--fl:#f8fafc;--fln:#b6bfcc;--t:#111827;--t2:#374151;--mu:#5b6472;--chip:#eef1f5;--ac:#0f766e;--onac:#ffffff;--focus:#0f766e;--lk:#1d4ed8;--nb:#fef3c7;--nl:#f59e0b;--nt:#78350f;--okb:#dcfce7;--rep:#065f46;--err:#b91c1c}"+
    ":host{font-family:system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;font-size:14px;color:var(--t)}",
    "*{box-sizing:border-box;font-family:inherit}",
    ".launcher{position:fixed;bottom:20px;z-index:2147483000;background:var(--ac);color:#fff;border:0;border-radius:999px;",
    "padding:10px 16px;font-size:14px;font-weight:600;cursor:pointer;box-shadow:0 6px 20px rgba(0,0,0,.35)}",
    ".launcher:focus-visible,button:focus-visible,textarea:focus-visible,input:focus-visible,select:focus-visible{outline:2px solid var(--focus);outline-offset:2px}",
    ".right{right:20px}.left{left:20px}",
    ".panel{position:fixed;bottom:72px;z-index:2147483001;width:392px;max-width:calc(100vw - 24px);height:560px;",
    "max-height:calc(100vh - 96px);background:var(--bg);border:1px solid var(--ln);border-radius:12px;display:flex;",
    "flex-direction:column;box-shadow:0 18px 50px rgba(0,0,0,.5);overflow:hidden}",
    ".panel[hidden]{display:none}",
    ".head{display:flex;align-items:center;justify-content:space-between;padding:12px 12px 8px}",
    ".tabs{display:inline-flex;background:var(--fl);border:1px solid var(--ln);border-radius:8px;padding:2px}",
    ".tab{background:none;border:0;color:var(--t2);padding:5px 10px;border-radius:6px;cursor:pointer;font-weight:600;font-size:13px}",
    ".tab[aria-selected=true]{background:var(--chip);color:var(--t)}",
    ".map{color:var(--lk);text-decoration:none;font-size:13px}.map:hover{text-decoration:underline}",
    ".close{background:none;border:0;color:var(--mu);font-size:18px;cursor:pointer;margin-left:8px}",
    ".body{flex:1;overflow:auto;padding:0 12px 8px}",
    ".intro{color:var(--mu);font-size:13px;line-height:1.4;margin:0 0 10px}",
    ".chip{display:block;width:100%;text-align:left;background:var(--fl);border:1px solid var(--ln);color:var(--t);",
    "border-radius:8px;padding:10px;margin:0 0 8px;cursor:pointer;font-size:13px;font-weight:600}",
    ".chip:hover{border-color:var(--ln2)}",
    ".msg{border-radius:8px;padding:9px 10px;margin:0 0 8px;line-height:1.45;white-space:pre-wrap;font-size:13px}",
    ".msg.user{background:var(--chip);margin-left:32px}.msg.bot{background:var(--fl);border:1px solid var(--ln);margin-right:16px}",
    ".msg.note{background:var(--nb);border:1px solid var(--nl);color:var(--nt)}",
    ".foot{padding:10px 12px 12px;border-top:1px solid var(--ln)}",
    ".row{display:flex;gap:8px}",
    "input,textarea,select{width:100%;background:var(--fl);border:1px solid var(--fln);color:var(--t);border-radius:8px;padding:9px 10px;font-size:13px}",
    "textarea{min-height:110px;resize:vertical}",
    ".primary{background:var(--ac);color:var(--onac);border:0;border-radius:8px;padding:9px 14px;font-weight:600;cursor:pointer}.primary:hover:not(:disabled),.launcher:hover{background:#115e59;color:#fff}.tab:hover:not([aria-selected=true]){color:var(--t)}",
    ".primary:disabled{opacity:.5;cursor:default}",
    ".hint{color:var(--mu);font-size:12px;margin:8px 0 0}",
    "label{display:block;color:var(--t2);font-size:12px;margin:0 0 4px}",
    ".field{margin:0 0 10px}",
    ".item{border:1px solid var(--ln);border-radius:8px;padding:8px 10px;margin:0 0 8px;font-size:13px}",
    ".item .meta{display:flex;justify-content:space-between;color:var(--mu);font-size:12px;margin:0 0 4px}",
    ".badge{border-radius:999px;padding:1px 8px;background:var(--chip);color:var(--t)}.badge.closed{background:var(--okb)}",
    ".reply{margin-top:6px;color:var(--rep)}",
    ".err{color:var(--err);font-size:12px;margin:6px 0 0}",
    "h3{font-size:13px;margin:14px 0 8px;color:var(--t2)}"
  ].join("");

  function el(tag, attrs, children) {
    var node = document.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        if (k === "text") node.textContent = attrs[k];
        else if (k.slice(0, 2) === "on") node.addEventListener(k.slice(2), attrs[k]);
        else node.setAttribute(k, attrs[k]);
      });
    }
    (children || []).forEach(function (c) { if (c) node.appendChild(c); });
    return node;
  }

  function Widget(opts) {
    if (!opts || !opts.app || !opts.hub) throw new Error("Changecubed widget: data-app and data-hub are required");
    this.app = opts.app;
    this.hub = String(opts.hub).replace(/\/+$/, "");
    this.tokenUrl = opts.tokenUrl || null;
    this.getToken = opts.getToken || null;
    this.position = opts.position === "left" ? "left" : "right";
    this.fetch = opts.fetch || global.fetch.bind(global);
    this.config = { name: "", ask_enabled: false, suggested_questions: [], map_url: null };
    this.history = [];
    this.token = null;
    this.tokenAt = 0;
  }

  Widget.prototype.base = function () {
    return this.hub + "/v1/apps/" + encodeURIComponent(this.app);
  };

  Widget.prototype.userToken = function () {
    var self = this;
    if (self.token && Date.now() - self.tokenAt < 10 * 60 * 1000) return Promise.resolve(self.token);
    var p = self.getToken ? Promise.resolve(self.getToken())
      : self.fetch(self.tokenUrl, { credentials: "same-origin", headers: { Accept: "application/json" } })
        .then(function (r) { if (!r.ok) throw new Error("token"); return r.json(); })
        .then(function (d) { return d.token; });
    return p.then(function (t) {
      if (!t) throw new Error("token");
      self.token = t; self.tokenAt = Date.now();
      return t;
    });
  };

  Widget.prototype.call = function (method, path, body) {
    var self = this;
    return self.userToken().then(function (token) {
      return self.fetch(self.base() + path, {
        method: method, credentials: "omit",
        headers: { "Content-Type": "application/json", "X-User-Token": token },
        body: body ? JSON.stringify(body) : undefined
      });
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (data) {
        if (!r.ok) {
          if (r.status === 401) self.token = null;
          throw new Error((data && typeof data.detail === "string" && data.detail) || "Something went wrong. Please try again.");
        }
        return data;
      });
    }, function (e) {
      if (e && e.message === "token") throw new Error("Please sign in to use this panel.");
      throw new Error("Could not reach the feedback service. Please try again.");
    });
  };

  Widget.prototype.mount = function (target) {
    var self = this;
    var host = el("div", { id: "changecubed-feedback" });
    (target || document.body).appendChild(host);
    follow(host, null);
    var root = host.attachShadow ? host.attachShadow({ mode: "open" }) : host;
    self.root = root;
    root.appendChild(el("style", { text: CSS }));

    self.launcher = el("button", { "class": "launcher " + self.position, type: "button", "aria-expanded": "false",
      text: "Ask / Feedback", onclick: function () { self.toggle(); } });
    self.panel = el("div", { "class": "panel " + self.position, role: "dialog", "aria-label": "Ask and feedback", hidden: "" });

    self.tabAsk = el("button", { "class": "tab", role: "tab", type: "button", "aria-selected": "true", text: "Ask",
      onclick: function () { self.show("ask"); } });
    self.tabFb = el("button", { "class": "tab", role: "tab", type: "button", "aria-selected": "false", text: "Feedback",
      onclick: function () { self.show("feedback"); } });
    self.mapLink = el("a", { "class": "map", href: "#", target: "_top", text: "How it works (map)", hidden: "" });
    var close = el("button", { "class": "close", type: "button", "aria-label": "Close", text: "×",
      onclick: function () { self.toggle(false); } });
    self.panel.appendChild(el("div", { "class": "head" }, [
      el("div", { "class": "tabs", role: "tablist" }, [self.tabAsk, self.tabFb]),
      el("div", null, [self.mapLink, close])
    ]));

    // Ask
    self.askBody = el("div", { "class": "body" });
    self.askInput = el("input", { type: "text", placeholder: "How do I...?", "aria-label": "Your question", maxlength: "4000" });
    self.askBtn = el("button", { "class": "primary", type: "button", text: "Ask", onclick: function () { self.ask(); } });
    self.askInput.addEventListener("keydown", function (e) { if (e.key === "Enter") self.ask(); });
    self.askFoot = el("div", { "class": "foot" }, [
      el("div", { "class": "row" }, [self.askInput, self.askBtn]),
      el("p", { "class": "hint", text: "Leave out client names and private details." })
    ]);

    // Feedback
    self.kind = el("select", { id: "cc-kind" }, KINDS.map(function (k) { return el("option", { value: k[0], text: k[1] }); }));
    self.message = el("textarea", { id: "cc-msg", maxlength: "4000",
      placeholder: "What happened, or what would make this better? Steps to reproduce help a lot." });
    self.fbErr = el("p", { "class": "err", role: "alert" });
    self.sendBtn = el("button", { "class": "primary", type: "button", text: "Send", onclick: function () { self.send(); } });
    self.mine = el("div");
    self.fbBody = el("div", { "class": "body", hidden: "" }, [
      el("p", { "class": "intro", text: "Tell us about bugs, things that don't work, or ideas. The team sees every message and you'll get an email when it's closed." }),
      el("div", { "class": "field" }, [el("label", { "for": "cc-kind", text: "Type" }), self.kind]),
      el("div", { "class": "field" }, [el("label", { "for": "cc-msg", text: "Message" }), self.message]),
      el("div", { "class": "row" }, [self.sendBtn]), self.fbErr,
      el("h3", { text: "My feedback" }), self.mine
    ]);

    self.panel.appendChild(self.askBody);
    self.panel.appendChild(self.askFoot);
    self.panel.appendChild(self.fbBody);
    root.appendChild(self.launcher);
    root.appendChild(self.panel);
    self.renderAsk();
    return self.loadConfig();
  };

  Widget.prototype.loadConfig = function () {
    var self = this;
    return self.fetch(self.base() + "/config", { credentials: "omit" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (cfg) {
        if (cfg) self.config = cfg;
        if (self.config.map_url) {
          self.mapLink.setAttribute("href", self.config.map_url);
          self.mapLink.removeAttribute("hidden");
        }
        self.renderAsk();
      }, function () { self.renderAsk(); });
  };

  Widget.prototype.toggle = function (open) {
    var isOpen = !this.panel.hasAttribute("hidden");
    var next = open === undefined ? !isOpen : open;
    if (next) this.panel.removeAttribute("hidden"); else this.panel.setAttribute("hidden", "");
    this.launcher.setAttribute("aria-expanded", String(next));
    if (next) (this.tab === "feedback" ? this.message : this.askInput).focus();
  };

  Widget.prototype.show = function (tab) {
    this.tab = tab;
    var ask = tab !== "feedback";
    this.tabAsk.setAttribute("aria-selected", String(ask));
    this.tabFb.setAttribute("aria-selected", String(!ask));
    [this.askBody, this.askFoot].forEach(function (n) { if (ask) n.removeAttribute("hidden"); else n.setAttribute("hidden", ""); });
    if (ask) this.fbBody.setAttribute("hidden", ""); else { this.fbBody.removeAttribute("hidden"); this.loadMine(); }
  };

  Widget.prototype.renderAsk = function () {
    var self = this, body = self.askBody;
    body.textContent = "";
    var name = self.config.name || "this app";
    body.appendChild(el("p", { "class": "intro",
      text: "Ask how to do something in " + name + ". This is an AI assistant: it can make mistakes, and it cannot see your records." }));
    if (!self.history.length) {
      (self.config.suggested_questions || []).forEach(function (q) {
        body.appendChild(el("button", { "class": "chip", type: "button", text: q, onclick: function () { self.ask(q); } }));
      });
    }
    self.history.forEach(function (m) {
      body.appendChild(el("div", { "class": "msg " + (m.note ? "note" : m.role === "user" ? "user" : "bot"), text: m.text }));
    });
    body.scrollTop = body.scrollHeight;
  };

  Widget.prototype.ask = function (text) {
    var self = this;
    var q = (text || self.askInput.value || "").trim();
    if (!q || self.busy) return Promise.resolve();
    self.busy = true;
    self.askBtn.disabled = true;
    self.askInput.value = "";
    self.history.push({ role: "user", text: q });
    self.history.push({ role: "assistant", text: "Thinking…", pending: true });
    self.renderAsk();
    var msgs = self.history.filter(function (m) { return !m.pending && !m.note; }).slice(-20)
      .map(function (m) { return { role: m.role, text: m.text }; });
    return self.call("POST", "/ask", { messages: msgs, page: global.location ? global.location.pathname : null })
      .then(function (d) {
        self.history.pop();
        self.history.push({ role: "assistant", text: d.answer });
        if (d.logged) self.history.push({ role: "assistant", note: true, text: "Logged for the team. You can follow it under Feedback → My feedback." });
      }, function (e) {
        self.history.pop();
        self.history.pop();
        self.history.push({ role: "assistant", note: true, text: e.message });
      })
      .then(function () { self.busy = false; self.askBtn.disabled = false; self.renderAsk(); });
  };

  Widget.prototype.send = function () {
    var self = this;
    var message = self.message.value.trim();
    self.fbErr.textContent = "";
    if (message.length < 3) { self.fbErr.textContent = "Please tell us a little more."; return Promise.resolve(); }
    self.sendBtn.disabled = true;
    var screen = global.screen ? global.screen.width + "x" + global.screen.height : null;
    return self.call("POST", "/feedback", { kind: self.kind.value, message: message,
      page: global.location ? global.location.pathname : null, screen: screen })
      .then(function () { self.message.value = ""; self.sendBtn.textContent = "Sent, thank you"; return self.loadMine(); },
        function (e) { self.fbErr.textContent = e.message; })
      .then(function () {
        self.sendBtn.disabled = false;
        setTimeout(function () { self.sendBtn.textContent = "Send"; }, 2500);
      });
  };

  Widget.prototype.loadMine = function () {
    var self = this;
    return self.call("GET", "/feedback/mine").then(function (items) {
      self.mine.textContent = "";
      if (!items.length) self.mine.appendChild(el("p", { "class": "intro", text: "Nothing yet." }));
      items.forEach(function (i) {
        var kind = (KINDS.filter(function (k) { return k[0] === i.kind; })[0] || [0, "Question for the team"])[1];
        self.mine.appendChild(el("div", { "class": "item" }, [
          el("div", { "class": "meta" }, [el("span", { text: kind + " · " + String(i.created_at).slice(0, 10) }),
            el("span", { "class": "badge " + i.status, text: STATUS[i.status] || i.status })]),
          el("div", { text: i.message }),
          i.reply ? el("div", { "class": "reply", text: "Reply: " + i.reply }) : null
        ]));
      });
    }, function (e) { self.mine.textContent = ""; self.mine.appendChild(el("p", { "class": "err", text: e.message })); });
  };

  // ---- light / dark ----------------------------------------------------------------------------------------------
  // The panel and footer follow the page: data-theme="light|dark" (or class "light"/"dark") on <html>, else the
  // system setting. themeSwitch() gives any app the standard sun/moon switch, saved in localStorage "cc-theme".

  var THEME_KEY = "cc-theme";
  var themed = [];

  function pageTheme() {
    var h = document.documentElement;
    var t = h.getAttribute("data-theme");
    if (t === "light" || t === "dark") return t;
    if (h.classList.contains("dark")) return "dark";
    if (h.classList.contains("light")) return "light";
    return global.matchMedia && global.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
  }

  function follow(host, redraw) {
    themed.push({ host: host, redraw: redraw });
    host.setAttribute("data-theme", pageTheme());
  }

  function retheme() {
    var t = pageTheme();
    themed.forEach(function (x) {
      if (x.host.getAttribute("data-theme") !== t) { x.host.setAttribute("data-theme", t); if (x.redraw) x.redraw(); }
    });
  }

  if (typeof MutationObserver !== "undefined" && typeof document !== "undefined") {
    new MutationObserver(retheme).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme", "class"] });
    if (global.matchMedia) {
      var mq = global.matchMedia("(prefers-color-scheme: light)");
      if (mq.addEventListener) mq.addEventListener("change", retheme);
    }
  }

  function setTheme(t) {
    document.documentElement.setAttribute("data-theme", t);
    try { global.localStorage.setItem(THEME_KEY, t); } catch (e) { /* private mode */ }
    retheme();
  }

  var SUN = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>';
  var MOON = '<svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor" aria-hidden="true"><path d="M20.5 14.5A8.5 8.5 0 0 1 9.5 3.5a8.5 8.5 0 1 0 11 11z"/></svg>';

  function themeSwitch(target) {
    var saved = null;
    try { saved = global.localStorage.getItem(THEME_KEY); } catch (e) { /* ignore */ }
    if (saved === "light" || saved === "dark") document.documentElement.setAttribute("data-theme", saved);
    var host = target || el("div");
    var root = host.shadowRoot || (host.attachShadow ? host.attachShadow({ mode: "open" }) : host);
    root.textContent = "";
    root.appendChild(el("style", { text: ":host{display:inline-block}" +
      ".sw{display:inline-flex;gap:2px;padding:2px;border-radius:999px;background:var(--chip);border:1px solid var(--ln)}" +
      "button{border:0;background:none;color:var(--mu);width:30px;height:26px;border-radius:999px;display:grid;place-items:center;cursor:pointer}" +
      "button[aria-pressed=true]{background:var(--bg);color:var(--t);box-shadow:0 1px 2px rgba(0,0,0,.2)}" +
      ":host{--chip:#273043;--ln:#2b3447;--mu:#9ca3af;--bg:#1a2030;--t:#e5e7eb}" +
      ":host([data-theme=light]){--chip:#eef1f5;--ln:#e2e5ea;--mu:#5b6472;--bg:#fff;--t:#111827}" }));
    var light = el("button", { type: "button", "aria-label": "Light mode", title: "Light mode", onclick: function () { setTheme("light"); } });
    var dark = el("button", { type: "button", "aria-label": "Dark mode", title: "Dark mode", onclick: function () { setTheme("dark"); } });
    light.innerHTML = SUN;   // fixed icons from this file, never from data
    dark.innerHTML = MOON;
    root.appendChild(el("div", { "class": "sw", role: "group", "aria-label": "Colour theme" }, [light, dark]));
    var mark = function () {
      var t = pageTheme();
      light.setAttribute("aria-pressed", String(t === "light"));
      dark.setAttribute("aria-pressed", String(t === "dark"));
    };
    follow(host, mark);
    mark();
    return host;
  }

  // ---- standard footer -----------------------------------------------------------------------------------------

  var FOOTER_DEFAULTS = {
    copyright: "\u00a9 " + new Date().getFullYear() + " Change\u00b3. All rights reserved.",
    email: "info@changecubed.co.za", site_url: "https://www.changecubed.co.za",
    store_url: "https://apps.changecubed.co.za", logo_url: null
  };
  var FOOTER_CSS = [
    ":host{display:block;font-family:system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;font-size:13px;color:var(--cc-footer-text,#a1a1aa)}",
    ":host([data-theme=light]){--cc-footer-bg:#ffffff;--cc-footer-line:#e2e5ea;--cc-footer-text:#5b6472;--cc-footer-link:#111827}",
    ".bar{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:12px;padding:16px 24px;",
    "background:var(--cc-footer-bg,#0b0b0d);border-top:1px solid var(--cc-footer-line,#27272a)}",
    ".brand{display:flex;align-items:center;gap:10px}.brand img{height:28px;width:auto}",
    "nav{display:flex;flex-wrap:wrap;gap:16px}a{color:var(--cc-footer-link,#e4e4e7);text-decoration:none}a:hover{text-decoration:underline}",
    "a:focus-visible{outline:2px solid #5eead4;outline-offset:2px;border-radius:2px}"
  ].join("");

  function safeUrl(u, fallback) {
    return /^(https?:|mailto:|\/)/i.test(String(u || "")) ? String(u) : fallback;
  }

  function drawFooter(host, b) {
    var root = host.shadowRoot || (host.attachShadow ? host.attachShadow({ mode: "open" }) : host);
    root.textContent = "";
    root.appendChild(el("style", { text: FOOTER_CSS }));
    var light = host.getAttribute("data-theme") === "light";
    var src = light && b.logo_light_url ? b.logo_light_url : b.logo_url;
    var logo = src ? el("img", { src: safeUrl(src, ""), alt: "Change\u00b3", width: "27", height: "28" }) : null;
    var link = function (href, text) { return el("a", { href: href, target: "_blank", rel: "noopener", text: text }); };
    root.appendChild(el("footer", { "class": "bar", role: "contentinfo" }, [
      el("div", { "class": "brand" }, [logo, el("span", { text: b.copyright })]),
      el("nav", { "aria-label": "Changecubed" }, [
        el("a", { href: "mailto:" + b.email, text: b.email }),
        link(safeUrl(b.site_url, FOOTER_DEFAULTS.site_url), "changecubed.co.za"),
        link(safeUrl(b.store_url, FOOTER_DEFAULTS.store_url), "Apps store")
      ])
    ]));
  }

  function footer(target, opts) {
    var o = opts || {};
    var host = target || el("div", { "data-changecubed-footer": "" });
    if (!target) document.body.appendChild(host);
    var brand = FOOTER_DEFAULTS;
    follow(host, function () { drawFooter(host, brand); });
    drawFooter(host, brand);
    if (!o.hub) return Promise.resolve(host);
    var f = o.fetch || global.fetch.bind(global);
    return f(String(o.hub).replace(/\/+$/, "") + "/v1/brand", { credentials: "omit" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (b) {
        if (b) {
          var base = String(o.hub).replace(/\/+$/, "");
          ["logo_url", "logo_light_url"].forEach(function (k) { if (b[k] && b[k].charAt(0) === "/") b[k] = base + b[k]; });
          brand = Object.assign({}, FOOTER_DEFAULTS, b);
          drawFooter(host, brand);
        }
        return host;
      }, function () { return host; });
  }

  function autoInit() {
    var script = document.currentScript || document.querySelector("script[data-app][data-hub]");
    if (!script || !script.getAttribute("data-app")) return null;
    var w = new Widget({ app: script.getAttribute("data-app"), hub: script.getAttribute("data-hub"),
      tokenUrl: script.getAttribute("data-token-url"), position: script.getAttribute("data-position") });
    var hubUrl = script.getAttribute("data-hub");
    var start = function () {
      w.mount();
      var spots = document.querySelectorAll("[data-changecubed-footer]");
      if (spots.length) Array.prototype.forEach.call(spots, function (n) { footer(n, { hub: hubUrl }); });
      else if (script.getAttribute("data-footer") === "auto") footer(null, { hub: hubUrl });
      Array.prototype.forEach.call(document.querySelectorAll("[data-changecubed-theme-switch]"), function (n) { themeSwitch(n); });
    };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
    return w;
  }

  var api = { Widget: Widget, footer: footer, themeSwitch: themeSwitch, setTheme: setTheme, init: function (opts) { var w = new Widget(opts); w.mount(opts.target); return w; } };
  global.ChangecubedWidget = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else api.instance = autoInit();
})(typeof window !== "undefined" ? window : globalThis);
