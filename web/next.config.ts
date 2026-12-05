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
