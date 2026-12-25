import type { NextConfig } from "next";

// On Render or Vercel, default to the FRONTIER API so a judge or a fork needs no setup. Project settings still win.
const hosted = process.env.VERCEL || process.env.RENDER ? {
  NEXT_PUBLIC_APP_API_URL: process.env.NEXT_PUBLIC_APP_API_URL || "https://sosora-frontier-api.onrender.com",
  NEXT_PUBLIC_HOSTED_DEMO: process.env.NEXT_PUBLIC_HOSTED_DEMO || "true",
} : {};

const nextConfig: NextConfig = {
  reactStrictMode: true,
  devIndicators: false,
  env: hosted,
  distDir: process.env.SOSORA_NEXT_DIST_DIR || ".next",
};

export default nextConfig;
