// A small, safe Markdown subset for the help file: headings, paragraphs, bullet and numbered lists, **bold** and
// `code`. Returns plain data (never HTML strings), so nothing in the text can run as markup.

export type Inline = { text: string; bold?: boolean; code?: boolean };
export type Block =
  | { type: "h"; level: number; inline: Inline[] }
  | { type: "p"; inline: Inline[] }
  | { type: "ul" | "ol"; items: Inline[][] }
  | { type: "pre"; text: string };

export function inline(s: string): Inline[] {
  const out: Inline[] = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let last = 0;
  for (const m of s.matchAll(re)) {
    if (m.index! > last) out.push({ text: s.slice(last, m.index) });
    const t = m[0];
    out.push(t.startsWith("**") ? { text: t.slice(2, -2), bold: true } : { text: t.slice(1, -1), code: true });
    last = m.index! + t.length;
  }
  if (last < s.length) out.push({ text: s.slice(last) });
  return out;
}

export function parse(md: string): Block[] {
  const blocks: Block[] = [];
  const lines = md.replace(/\r\n/g, "\n").split("\n");
  let para: string[] = [];
  const flush = () => { if (para.length) { blocks.push({ type: "p", inline: inline(para.join(" ")) }); para = []; } };
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (line.startsWith("```")) {
      flush();
      const code: string[] = [];
      for (i++; i < lines.length && !lines[i].startsWith("```"); i++) code.push(lines[i]);
      blocks.push({ type: "pre", text: code.join("\n") });
      continue;
    }
    const h = /^(#{1,4})\s+(.*)$/.exec(line);
    const ul = /^\s*[-*]\s+(.*)$/.exec(line);
    const ol = /^\s*\d+[.)]\s+(.*)$/.exec(line);
    if (h) { flush(); blocks.push({ type: "h", level: h[1].length, inline: inline(h[2]) }); }
    else if (ul || ol) {
      flush();
      const type = ul ? "ul" : "ol";
      const prev = blocks[blocks.length - 1];
      const item = inline((ul || ol)![1]);
      if (prev && prev.type === type) prev.items.push(item); else blocks.push({ type, items: [item] });
    } else if (!line.trim()) flush();
    else para.push(line.trim());
  }
  flush();
  return blocks;
}
