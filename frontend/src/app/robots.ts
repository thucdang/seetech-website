import type { MetadataRoute } from "next";

export default function robots(): MetadataRoute.Robots {
  const baseUrl = process.env.NEXT_PUBLIC_SITE_URL || "https://www.seetech.com.vn";
  return {
    rules: [
      {
        userAgent: "*",
        allow: ["/", "/vi/", "/en/"],
        disallow: ["/vi/admin", "/en/admin", "/api/", "/internal-protected/"],
      },
    ],
    sitemap: `${baseUrl}/sitemap.xml`,
  };
}
