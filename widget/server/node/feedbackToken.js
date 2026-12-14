// Sign the token the widget sends to the hub, on your app's own backend (never in the browser).
//
//   const { signFeedbackToken } = require("./feedbackToken");
//   app.get("/api/feedback-token", requireLogin, (req, res) =>
//     res.json({ token: signFeedbackToken(process.env.FEEDBACK_SECRET, "my-app", req.user.email, req.user.name) }));
//
// FEEDBACK_SECRET is the signing secret shown once when the app is registered on the dashboard. Keep it in .env.
"use strict";
const crypto = require("crypto");

function b64url(buf) {
  return Buffer.from(buf).toString("base64").replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function signFeedbackToken(secret, app, email, name, lifetimeSeconds = 3600, now = Date.now()) {
  if (!secret || !app || !email) throw new Error("secret, app and email are required");
  const payload = b64url(JSON.stringify({ app, email, name: name || null, exp: Math.floor(now / 1000) + lifetimeSeconds }));
  const sig = b64url(crypto.createHmac("sha256", secret).update(`v1.${payload}`).digest());
  return `v1.${payload}.${sig}`;
}

module.exports = { signFeedbackToken };
