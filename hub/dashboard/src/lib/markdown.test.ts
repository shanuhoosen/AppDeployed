import { describe, it, expect } from "vitest";
import { parse, inline } from "./markdown";
import { LEVELS, trail } from "./processMap";

describe("markdown", () => {
  it("parses headings, lists and paragraphs", () => {
    const b = parse("# Help\n\nSome **bold** text\nwraps.\n\n- one\n- two\n\n1. first\n2. second\n\n```\ncode here\n```");
    expect(b.map((x) => x.type)).toEqual(["h", "p", "ul", "ol", "pre"]);
    expect(b[1]).toEqual({ type: "p", inline: [{ text: "Some " }, { text: "bold", bold: true }, { text: " text wraps." }] });
  });
  it("keeps HTML as plain text", () => {
    expect(inline("<script>x</script>")).toEqual([{ text: "<script>x</script>" }]);
  });
});

describe("process map", () => {
  it("every drill-down points at a level, and every level reaches the top", () => {
    for (const level of Object.values(LEVELS)) {
      for (const s of level.steps) if (s.drill) expect(LEVELS[s.drill], s.drill).toBeDefined();
      expect(trail(level.id)[0].id).toBe("top");
    }
  });
  it("every branch ends at a screen", () => {
    const reach = (id: string, seen = new Set<string>()): boolean => {
      if (seen.has(id)) return false;
      seen.add(id);
      return LEVELS[id].steps.some((s) => s.href || (s.drill && reach(s.drill, seen)));
    };
    for (const id of Object.keys(LEVELS)) expect(reach(id), id).toBe(true);
  });
});
