import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Build plain HTML/CSS/JS files into out/ so Cloudflare can host them as static
  // assets. There's no Next.js server: the page talks straight to the FastAPI backend.
  // (cacheComponents and partialPrefetching are left off: static export doesn't support them.)
  output: "export",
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
