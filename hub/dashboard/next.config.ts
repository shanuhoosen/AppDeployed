import type { NextConfig } from "next";

// The dashboard talks to the API through its own address, so the session cookie stays first-party.
const api = process.env.API_URL || "http://127.0.0.1:8040";

const nextConfig: NextConfig = {
  poweredByHeader: false,
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${api}/api/:path*` },
      { source: "/v1/:path*", destination: `${api}/v1/:path*` },
      { source: "/widget.js", destination: `${api}/widget.js` },
      { source: "/brand/:path*", destination: `${api}/brand/:path*` },
    ];
  },
  async headers() {
    return [{
      source: "/:path*",
      headers: [
        { key: "X-Frame-Options", value: "DENY" },
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
      ],
    }];
  },
};

export default nextConfig;
