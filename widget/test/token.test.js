import { describe, it, expect } from "vitest";
import { createRequire } from "module";
import { execFileSync } from "child_process";
const require = createRequire(import.meta.url);
const { signFeedbackToken } = require("../server/node/feedbackToken.js");

// The same vector is checked in the hub's tests (test_token_format_matches_widget_signer).
const VECTOR_PAYLOAD = "eyJhcHAiOiJkZW1vIiwiZW1haWwiOiJhQGIuY28iLCJuYW1lIjoiQSIsImV4cCI6NDEwMjQ0NDgwMH0";

describe("token signers", () => {
  it("node signer matches the shared vector", () => {
    const t = signFeedbackToken("test-secret-0123456789", "demo", "a@b.co", "A", 0, 4102444800 * 1000);
    expect(t.split(".")[1]).toBe(VECTOR_PAYLOAD);
  });

  it("python and node signers agree", () => {
    const python = process.env.PYTHON || (process.platform === "win32" ? "python" : "python3");
    const py = execFileSync(python, ["-I", "-c",
      "import sys; sys.path.insert(0, 'server/python'); from feedback_token import sign_feedback_token as s;" +
      "print(s('test-secret-0123456789','demo','a@b.co','A',lifetime=0,now=4102444800))"]).toString().trim();
    const node = signFeedbackToken("test-secret-0123456789", "demo", "a@b.co", "A", 0, 4102444800 * 1000);
    expect(py).toBe(node);
  });

  it("refuses to sign without an email", () => {
    expect(() => signFeedbackToken("s", "demo", "")).toThrow();
  });
});
