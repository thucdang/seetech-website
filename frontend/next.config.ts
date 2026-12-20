import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  images: {
    formats: ["image/avif", "image/webp"],
    remotePatterns: [
      { protocol: "https", hostname: "www.seetech.com.vn" },
      { protocol: "http", hostname: "localhost" },
    ],
  },
};

export default nextConfig;
