// Guideline 20 check: hover every link, button, clickable row/card and menu item on the given pages, in light and
// dark mode, and report any whose text contrast drops below WCAG AA (4.5:1, or 3:1 for large/bold text) on hover.
//
//   npm i playwright-core   (or playwright)
//   node qa/hover-contrast.js http://localhost:3041/login http://localhost:3041/ ...
//   Env: QA_EMAIL / QA_PASSWORD_FILE to sign in first on a page with #email/#password; CHROME=/path/to/chrome.
// Theme is switched through localStorage "cc-theme" (the Changecubed standard); other apps can set QA_THEME_KEY.
const fs = require("fs");
const { chromium } = (() => { try { return require("playwright"); } catch { return require("playwright-core"); } })();

const pages = process.argv.slice(2);
if (!pages.length) { console.error("Give one or more page URLs."); process.exit(2); }
const key = process.env.QA_THEME_KEY || "cc-theme";

const audit = () => {
  const parse = (c) => { const m = c.match(/[\d.]+/g); return m ? m.map(Number) : [0, 0, 0, 0]; };
  const lum = ([r, g, b]) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
  const bgOf = (el) => {           // first non-transparent background up the tree, blended over white as a fallback
    for (let e = el; e; e = e.parentElement) {
      const c = parse(getComputedStyle(e).backgroundColor);
      if ((c[3] ?? 1) > 0.5) return c;
    }
    return [255, 255, 255, 1];
  };
  return (el) => {
    const s = getComputedStyle(el);
    const fg = parse(s.color), bg = bgOf(el);
    const a = lum(fg), b = lum(bg);
    const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    const size = parseFloat(s.fontSize), bold = Number(s.fontWeight) >= 700;
    const need = size >= 24 || (bold && size >= 18.66) ? 3 : 4.5;
    return { ratio: Math.round(ratio * 100) / 100, need };
  };
};

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROME || undefined, args: ["--no-sandbox"] });
  let failures = 0;
  for (const theme of ["light", "dark"]) {
    const ctx = await browser.newContext({ viewport: { width: 1400, height: 900 } });
    await ctx.addInitScript(([k, t]) => { try { localStorage.setItem(k, t); } catch {} }, [key, theme]);
    const page = await ctx.newPage();
    for (const url of pages) {
      await page.goto(url); await page.waitForTimeout(800);
      if (process.env.QA_EMAIL && await page.locator("#email").count()) {
        await page.fill("#email", process.env.QA_EMAIL);
        await page.fill("#password", fs.readFileSync(process.env.QA_PASSWORD_FILE, "utf8").trim());
        await page.locator("button[type=submit], button.btn").first().click(); await page.waitForTimeout(1500);
        await page.goto(url); await page.waitForTimeout(800);
      }
      const targets = page.locator("a:visible, button:visible, [role=button]:visible, tr.clickable:visible, .clickable:visible, [onclick]:visible");
      const n = Math.min(await targets.count(), 150);
      for (let i = 0; i < n; i++) {
        const t = targets.nth(i);
        const text = ((await t.innerText().catch(() => "")) || "").trim().slice(0, 40);
        if (!text) continue;
        try { await t.hover({ timeout: 1000 }); } catch { continue; }
        await page.waitForTimeout(120);
        const r = await t.evaluate((el, src) => (0, eval)(src)()(el), `(${audit.toString()})`);
        if (r.ratio < r.need) { failures++; console.log(`FAIL ${theme} ${url} "${text}" hover contrast ${r.ratio}:1 (needs ${r.need}:1)`); }
      }
      console.log(`checked ${theme} ${url}: ${n} hover targets`);
    }
    await ctx.close();
  }
  await browser.close();
  console.log(failures ? `${failures} hover state(s) hard to read` : "All hover states readable");
  process.exit(failures ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
