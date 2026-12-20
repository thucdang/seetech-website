import type { MetadataRoute } from "next";
import { listAllArticles, listCatalogFiltered, listStaticPages } from "@/lib/catalog";

export const dynamic = "force-dynamic";

export default function sitemap(): MetadataRoute.Sitemap {
  const baseUrl = process.env.NEXT_PUBLIC_SITE_URL || "https://www.seetech.com.vn";
  const now = new Date();
  const entries: MetadataRoute.Sitemap = [];

  for (const locale of ["vi", "en"] as const) {
    entries.push(
      { url: `${baseUrl}/${locale}`, lastModified: now, changeFrequency: "daily", priority: 1.0 },
      { url: `${baseUrl}/${locale}/products`, lastModified: now, changeFrequency: "daily", priority: 0.9 },
      { url: `${baseUrl}/${locale}/news`, lastModified: now, changeFrequency: "weekly", priority: 0.8 }
    );
  }

  const { products } = listCatalogFiltered({});
  for (const prod of products) {
    for (const locale of ["vi", "en"] as const) {
      entries.push({
        url: `${baseUrl}/${locale}/products/${prod.slug}`,
        lastModified: now,
        changeFrequency: "weekly",
        priority: 0.85,
      });
    }
  }

  for (const art of listAllArticles()) {
    for (const locale of ["vi", "en"] as const) {
      entries.push({
        url: `${baseUrl}/${locale}/news/${art.slug}`,
        lastModified: now,
        changeFrequency: "monthly",
        priority: 0.75,
      });
    }
  }

  for (const page of listStaticPages()) {
    for (const locale of ["vi", "en"] as const) {
      entries.push({
        url: `${baseUrl}/${locale}/pages/${page.slug}`,
        lastModified: now,
        changeFrequency: "monthly",
        priority: 0.6,
      });
    }
  }

  return entries;
}
