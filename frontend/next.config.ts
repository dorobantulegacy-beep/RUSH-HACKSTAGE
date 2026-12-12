import type { NextConfig } from "next";

const BACKEND_INTERNAL_URL =
  process.env.RUSH_BACKEND_INTERNAL_URL?.replace(/\/+$/, "") ||
  "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  /* config options here */
  // Hide the Next.js dev badge so it does not show up in demo recordings
  devIndicators: false,
  // Let phones / Safari on the LAN IP receive hot reload (otherwise the page never updates)
  allowedDevOrigins: ["172.20.10.2", "*.local"],
  cacheComponents: true,
  partialPrefetching: true,
  experimental: {
    proxyClientMaxBodySize: "500mb",
    proxyTimeout: 300_000,
  },
  async rewrites() {
    return [
      {
        source: "/api/health",
        destination: `${BACKEND_INTERNAL_URL}/api/health`,
      },
      {
        source: "/api/ai/:path*",
        destination: `${BACKEND_INTERNAL_URL}/api/ai/:path*`,
      },
      {
        source: "/api/festivals",
        destination: `${BACKEND_INTERNAL_URL}/api/festivals`,
      },
      {
        source: "/api/festivals/:path*",
        destination: `${BACKEND_INTERNAL_URL}/api/festivals/:path*`,
      },
      {
        source: "/api/moments",
        destination: `${BACKEND_INTERNAL_URL}/api/moments`,
      },
      {
        source: "/api/moments/:path*",
        destination: `${BACKEND_INTERNAL_URL}/api/moments/:path*`,
      },
      {
        source: "/api/feed",
        destination: `${BACKEND_INTERNAL_URL}/api/feed`,
      },
      {
        source: "/api/feed/:path*",
        destination: `${BACKEND_INTERNAL_URL}/api/feed/:path*`,
      },
      {
        source: "/api/chat/:path*",
        destination: `${BACKEND_INTERNAL_URL}/api/chat/:path*`,
      },
      {
        source: "/storage/:path*",
        destination: `${BACKEND_INTERNAL_URL}/storage/:path*`,
      },
    ];
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
