import type { NextConfig } from "next";

// On Render or Vercel, default to the FRONTIER API so a judge or a fork needs no setup. Project settings still win.
const onHost = Boolean(process.env.VERCEL || process.env.RENDER);
const api = (process.env.NEXT_PUBLIC_APP_API_URL || "https://sosora-frontier-api.onrender.com").replace(/\/+$/, "");

const nextConfig: NextConfig = {
  reactStrictMode: true,
  devIndicators: false,
  env: onHost ? {
    NEXT_PUBLIC_APP_API_URL: api,
    NEXT_PUBLIC_HOSTED_DEMO: process.env.NEXT_PUBLIC_HOSTED_DEMO || "true",
    NEXT_PUBLIC_API_PROXY: "true",
  } : {},
  // Hosted pages call their own address and this server passes the call on, so the API needs no list of allowed sites.
  rewrites: async () => onHost ? [{ source: "/api/:path*", destination: `${api}/api/:path*` }] : [],
  experimental: { proxyTimeout: 120_000 }, // the free API can take a minute to wake
  distDir: process.env.SOSORA_NEXT_DIST_DIR || ".next",
};

export default nextConfig;
