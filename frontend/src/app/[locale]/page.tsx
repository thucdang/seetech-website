import Link from "next/link";
import { Award, ChevronRight, FileText, Newspaper } from "lucide-react";
import { ProductCard } from "@/components/ProductCard";
import { ShowroomFooter } from "@/components/ShowroomFooter";
import { ShowroomHeader } from "@/components/ShowroomHeader";
import { getShowroomCatalog } from "@/lib/catalog";
import { DICTIONARIES, Locale } from "@/lib/i18n";

export default async function HomePage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<{ q?: string }>;
}) {
  const { locale: rawLocale } = await params;
  const { q } = await searchParams;
  const locale = (rawLocale === "en" ? "en" : "vi") as Locale;
  const dict = DICTIONARIES[locale];
  const { products, articles } = await getShowroomCatalog(q);

  return (
    <div className="flex min-h-screen flex-col">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{
          __html: JSON.stringify({
            "@context": "https://schema.org",
            "@type": "Organization",
            name: "SEETECH Co., Ltd.",
            url: "https://www.seetech.com.vn",
            email: "support@seetech.com.vn",
            telephone: "+84937668993",
            address: {
              "@type": "PostalAddress",
              addressLocality: "Ho Chi Minh City",
              addressCountry: "VN",
            },
          }),
        }}
      />
      <ShowroomHeader locale={locale} />

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 pt-6">
        <section className="grid gap-6 lg:grid-cols-12">
          <aside className="lg:col-span-3">
            <div className="overflow-hidden rounded border border-seetech-border bg-white shadow-sm">
              <div className="bg-[#2F2E2E] px-4 py-3 text-sm font-bold uppercase tracking-wide text-white">
                {dict.categoryMenuTitle}
              </div>
              <ul className="divide-y divide-seetech-border">
                {dict.categories.map((cat) => (
                  <li key={cat.slug} style={{ borderLeft: `4px solid ${cat.accent}` }}>
                    <Link
                      href={`/${locale}/products?category=${cat.slug}`}
                      className="flex items-center justify-between px-3.5 py-2.5 text-sm font-medium text-seetech-ink transition hover:bg-seetech-surface hover:text-seetech-orange"
                    >
                      <span>{cat.name}</span>
                      <ChevronRight className="h-4 w-4 text-neutral-400" />
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          </aside>

          <div className="flex flex-col gap-5 lg:col-span-9">
            <div className="relative overflow-hidden rounded border border-seetech-border bg-gradient-to-br from-seetech-header via-seetech-nav to-[#2F2E2E] p-8 text-white shadow-sm md:p-10">
              <span className="inline-block rounded bg-seetech-amber/20 px-3 py-1 text-xs font-bold uppercase tracking-wider text-seetech-amber">
                {dict.hero.eyebrow}
              </span>
              <h1 className="mt-4 max-w-2xl text-2xl font-extrabold leading-tight md:text-4xl">
                {dict.hero.title}
              </h1>
              <p className="mt-3 max-w-2xl text-sm leading-relaxed text-neutral-300 md:text-base">
                {dict.hero.subtitle}
              </p>
              <div className="mt-6 flex flex-wrap gap-3">
                <Link
                  href={`/${locale}/products`}
                  className="rounded bg-seetech-amber px-5 py-2.5 text-sm font-bold text-seetech-header transition hover:bg-seetech-gold"
                >
                  {dict.hero.ctaPrimary}
                </Link>
                <Link
                  href={`/${locale}/pages/https-seetech-com-vn-contact`}
                  className="inline-flex items-center gap-2 rounded border border-seetech-amber px-5 py-2.5 text-sm font-bold text-seetech-amber transition hover:bg-seetech-amber/10"
                >
                  <FileText className="h-4 w-4" />
                  {dict.hero.ctaSecondary}
                </Link>
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              {dict.distributors.map((d) => (
                <div
                  key={d.brand}
                  className="rounded border border-seetech-border bg-seetech-surface/70 p-4 transition hover:border-seetech-amber"
                >
                  <div className="flex items-center gap-1.5 text-[11px] font-bold uppercase text-seetech-orange">
                    <Award className="h-3.5 w-3.5" />
                    {d.badge}
                  </div>
                  <div className="mt-1 text-base font-extrabold text-seetech-ink">{d.brand}</div>
                  <p className="mt-1 text-xs leading-relaxed text-seetech-body">{d.desc}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section id="catalog" className="mt-10">
          <div className="flex flex-wrap items-center justify-between gap-2 border-t-2 border-seetech-amber bg-seetech-surface px-4 py-2.5">
            <h2 className="bg-seetech-amber px-3 py-1 text-sm font-extrabold uppercase text-seetech-header">
              {locale === "vi" ? "SẢN PHẨM SEETECH TIÊU BIỂU" : "FEATURED SEETECH EQUIPMENT"}
            </h2>
            <Link href={`/${locale}/products`} className="text-xs font-bold text-seetech-orange hover:underline">
              {locale === "vi" ? "Xem toàn bộ 64 thiết bị ▸" : "View all 64 products ▸"}
            </Link>
          </div>

          <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {products.map((item) => (
              <ProductCard key={item.slug} item={item} locale={locale} />
            ))}
          </div>
        </section>

        <section id="news" className="mt-12">
          <div className="flex items-center justify-between border-t-2 border-seetech-amber bg-seetech-surface px-4 py-2.5">
            <h2 className="inline-flex items-center gap-2 bg-seetech-amber px-3 py-1 text-sm font-extrabold uppercase text-seetech-header">
              <Newspaper className="h-4 w-4" />
              {locale === "vi" ? "TIN TỨC & GIẢI PHÁP KỸ THUẬT" : "TECHNICAL NEWS & SOLUTIONS"}
            </h2>
            <Link href={`/${locale}/news`} className="text-xs font-bold text-seetech-orange hover:underline">
              {locale === "vi" ? "Xem tất cả ▸" : "View all ▸"}
            </Link>
          </div>

          <div className="mt-4 grid gap-4 md:grid-cols-2 lg:grid-cols-4">
            {articles.map((art) => (
              <Link
                key={art.slug}
                href={`/${locale}/news/${art.slug}`}
                className="flex flex-col justify-between rounded border border-seetech-border bg-white p-4 transition hover:border-seetech-amber"
              >
                <div>
                  <span className="text-xs font-semibold text-seetech-orange">{art.publishedDate || "2026"}</span>
                  <h3 className="mt-1.5 line-clamp-2 text-sm font-bold text-seetech-ink">{art.title}</h3>
                  <p className="mt-2 line-clamp-3 text-xs leading-relaxed text-seetech-body">{art.excerpt}</p>
                </div>
              </Link>
            ))}
          </div>
        </section>
      </main>

      <ShowroomFooter locale={locale} />
    </div>
  );
}
