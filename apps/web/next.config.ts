import type { NextConfig } from "next";

import { resolveNextDistDir } from "./lib/nextBuildDir";

const apiOrigin = (process.env.SOKRAT_API_ORIGIN ?? "http://127.0.0.1:8100").replace(/\/$/, "");
const parsedApiOrigin = new URL(apiOrigin);

if (!new Set(["http:", "https:"]).has(parsedApiOrigin.protocol)) {
  throw new Error("SOKRAT_API_ORIGIN must use HTTP or HTTPS");
}

const nextConfig: NextConfig = {
  distDir: resolveNextDistDir(process.env.SOKRAT_NEXT_DIST_DIR),
  poweredByHeader: false,
  reactStrictMode: true,
  devIndicators: false,
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "SAMEORIGIN" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          {
            key: "Permissions-Policy",
            value: "camera=(), microphone=(), geolocation=()",
          },
          { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
          { key: "Cross-Origin-Resource-Policy", value: "same-origin" },
        ],
      },
    ];
  },
  async rewrites() {
    return [
      {
        source: "/api/v1/:path*",
        destination: `${apiOrigin}/api/v1/:path*`,
      },
    ];
  },
};

export default nextConfig;
