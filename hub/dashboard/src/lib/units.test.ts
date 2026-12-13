import { describe, it, expect } from "vitest";
import { bytes, duration, rate } from "./units";

describe("units", () => {
  it("formats sizes, rates and uptime", () => {
    expect(bytes(512)).toBe("512 B");
    expect(bytes(1536)).toBe("1.5 KB");
    expect(bytes(8 * 1024 ** 3)).toBe("8.0 GB");
    expect(rate(2048)).toBe("2.0 KB/s");
    expect(duration(90061)).toBe("1d 1h");
    expect(duration(3720)).toBe("1h 2m");
    expect(duration(59)).toBe("0m");
  });
});
