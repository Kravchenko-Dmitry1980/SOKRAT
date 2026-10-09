import type { NextConfig } from "next";

const apiOrigin = (process.env.SOKRAT_API_ORIGIN ?? "http://127.0.0.1:8100").replace(/\/$/, "");
const parsedApiOrigin = new URL(apiOrigin);

if (!new Set(["http:", "https:"]).has(parsedApiOrigin.protocol)) {
  throw new Error("SOKRAT_API_ORIGIN must use HTTP or HTTPS");
}

const nextConfig: NextConfig = {
  poweredByHeader: false,
  reactStrictMode: true,
  devIndicators: false,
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
