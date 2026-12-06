import path from "node:path";
import { loadEnvConfig } from "@next/env";
import type { NextConfig } from "next";

// Single settings file at the repo root (../.env). In Docker the build arg wins.
loadEnvConfig(path.resolve(__dirname, ".."));

const nextConfig: NextConfig = {
  output: "standalone",
  // Optional second build folder, so an isolated test server can run next to the usual `next dev`.
  distDir: process.env.NEXT_DIST_DIR || ".next",
  skipTrailingSlashRedirect: true,
  // The agent's chat is a server-sent event stream: no gzip here (it would hold the events back until the end; the
  // edge proxy compresses anyway), and the rewrite proxy waits longer than the agent's own limit (MAX_SECONDS = 150 s)
  // instead of Next's default 30 s, which cut long investigations off with an empty answer.
  compress: false,
  experimental: { proxyTimeout: 200_000 },
  // The first solution page used to be e-commerce only; keep its old links working.
  async redirects() {
    return [{ source: "/cozumler/e-ticaret", destination: "/cozumler/reklamverenler", permanent: true }];
  },
  async rewrites() {
    const api = (process.env.INTERNAL_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
    return [
      { source: "/store", destination: api + "/store/index.html" },
      { source: "/store/:path*/", destination: api + "/store/:path*/index.html" },
      ...["/api/:path*", "/store/:path*", "/t.js", "/t-config", "/collect", "/record", "/health"].map(
        (source) => ({ source, destination: api + source })
      ),
    ];
  },
  turbopack: {
    rules: {
      "*.css": { loaders: ["@tailwindcss/turbopack"] },
    },
  },
};

export default nextConfig;
