import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ProductCard } from "@/components/ProductCard";
import { ProductDetailInteractive } from "@/components/ProductDetailInteractive";
import { ShowroomFooter } from "@/components/ShowroomFooter";
import { ShowroomHeader } from "@/components/ShowroomHeader";
import { getProductDetailBySlug } from "@/lib/catalog";
import { Locale } from "@/lib/i18n";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}): Promise<Metadata> {
  const { locale, slug } = await params;
  const { product } = getProductDetailBySlug(slug);
  if (!product) return { title: "SEETECH" };
  return {
    title: `${product.title} | SEETECH`,
    description: product.shortHighlights || `${product.title} — ${product.brand}`,
    openGraph: {
      title: product.title,
      description: product.shortHighlights || `${product.title} (${product.brand})`,
      type: "website",
      locale: locale === "en" ? "en_US" : "vi_VN",
    },
  };
}

export default async function ProductDetailPage({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}) {
  const { locale: rawLocale, slug } = await params;
  const locale = (rawLocale === "en" ? "en" : "vi") as Locale;
  const isVi = locale === "vi";

  const { product, related, categoryMeta } = getProductDetailBySlug(slug);
  if (!product) {
    notFound();
  }

  const productJsonLd = {
    "@context": "https://schema.org",
    "@type": "Product",
    name: product.title,
    sku: product.sku,
    brand: { "@type": "Brand", name: product.brand },
    description: product.shortHighlights || product.title,
    offers: product.priceVnd
      ? {
          "@type": "Offer",
          priceCurrency: "VND",
          price: product.priceVnd,
          availability: product.stockStatus === "OUT_OF_STOCK" ? "https://schema.org/OutOfStock" : "https://schema.org/InStock",
        }
      : { "@type": "Offer", availability: "https://schema.org/InStock", priceCurrency: "VND" },
  };

  const breadcrumbJsonLd = {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: [
      { "@type": "ListItem", position: 1, name: isVi ? "Trang chủ" : "Home", item: `https://www.seetech.com.vn/${locale}` },
      { "@type": "ListItem", position: 2, name: isVi ? "Sản phẩm" : "Products", item: `https://www.seetech.com.vn/${locale}/products` },
      { "@type": "ListItem", position: 3, name: product.title, item: `https://www.seetech.com.vn/${locale}/products/${product.slug}` },
    ],
  };

  return (
    <div className="flex min-h-screen flex-col">
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(productJsonLd) }} />
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(breadcrumbJsonLd) }} />
      <ShowroomHeader locale={locale} />

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 pt-6">
        {/* Clean Breadcrumbs */}
        <nav className="mb-5 flex flex-wrap items-center gap-2 text-xs text-neutral-500">
          <Link href={`/${locale}`} className="hover:text-seetech-orange">
            {isVi ? "Trang chủ" : "Home"}
          </Link>
          <span>/</span>
          <Link href={`/${locale}/products`} className="hover:text-seetech-orange">
            {isVi ? "Sản phẩm" : "Products"}
          </Link>
          {categoryMeta && (
            <>
              <span>/</span>
              <Link
                href={`/${locale}/products?category=${categoryMeta.slug}`}
                className="hover:text-seetech-orange"
              >
                {isVi ? categoryMeta.name_vi : categoryMeta.name_en}
              </Link>
            </>
          )}
          <span>/</span>
          <span className="font-semibold text-seetech-ink">{product.title}</span>
        </nav>

        <ProductDetailInteractive product={product} locale={locale} />

        {related.length > 0 && (
          <section className="mt-12">
            <div className="border-t-2 border-seetech-amber bg-seetech-surface px-4 py-2.5">
              <h2 className="inline-block bg-seetech-amber px-3 py-1 text-sm font-extrabold uppercase text-seetech-header">
                {isVi ? "SẢN PHẨM LIÊN QUAN" : "RELATED EQUIPMENT"}
              </h2>
            </div>
            <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {related.map((item) => (
                <ProductCard key={item.slug} item={item} locale={locale} />
              ))}
            </div>
          </section>
        )}
      </main>

      <ShowroomFooter locale={locale} />
    </div>
  );
}
