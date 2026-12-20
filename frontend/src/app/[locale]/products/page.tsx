import Link from "next/link";
import { ProductCard } from "@/components/ProductCard";
import { ShowroomFooter } from "@/components/ShowroomFooter";
import { ShowroomHeader } from "@/components/ShowroomHeader";
import { listCatalogFiltered } from "@/lib/catalog";
import { Locale } from "@/lib/i18n";

export default async function CatalogPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<{ category?: string; brand?: string; q?: string; sort?: string }>;
}) {
  const { locale: rawLocale } = await params;
  const { category, brand, q, sort } = await searchParams;
  const locale = (rawLocale === "en" ? "en" : "vi") as Locale;
  const isVi = locale === "vi";

  const { products, categories, brands } = listCatalogFiltered({ category, brand, q, sort });

  return (
    <div className="flex min-h-screen flex-col">
      <ShowroomHeader locale={locale} />

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 pt-6">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-2 border-b border-seetech-border pb-3">
          <div>
            <h1 className="text-xl font-extrabold uppercase text-seetech-ink">
              {isVi ? "Danh mục Thiết bị Seetech" : "SEETECH Equipment Catalog"}
            </h1>
            <p className="text-xs text-neutral-500">
              {isVi ? `Hiển thị ${products.length} sản phẩm` : `Showing ${products.length} products`}
            </p>
          </div>
          {(category || brand || q) && (
            <Link
              href={`/${locale}/products`}
              className="rounded border border-seetech-border px-3 py-1.5 text-xs font-bold text-seetech-orange hover:border-seetech-amber"
            >
              {isVi ? "Xóa bộ lọc" : "Clear Filters"}
            </Link>
          )}
        </div>

        <div className="grid gap-6 lg:grid-cols-12">
          {/* Left Filter Sidebar */}
          <aside className="space-y-6 lg:col-span-3">
            <div className="rounded border border-seetech-border bg-white p-4">
              <h2 className="border-b border-seetech-border pb-2 text-xs font-extrabold uppercase text-seetech-ink">
                {isVi ? "Danh mục Sản phẩm" : "Categories"}
              </h2>
              <ul className="mt-2 space-y-1.5 text-sm">
                {categories.map((c) => (
                  <li key={c.slug} className={c.parent_slug ? "pl-4 text-xs" : "font-semibold"}>
                    <Link
                      href={`/${locale}/products?category=${c.slug}${brand ? `&brand=${brand}` : ""}`}
                      className={`block rounded px-2 py-1 transition ${
                        category === c.slug
                          ? "bg-seetech-amber font-bold text-seetech-header"
                          : "text-seetech-body hover:bg-seetech-surface hover:text-seetech-orange"
                      }`}
                    >
                      {isVi ? c.name_vi : c.name_en}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>

            <div className="rounded border border-seetech-border bg-white p-4">
              <h2 className="border-b border-seetech-border pb-2 text-xs font-extrabold uppercase text-seetech-ink">
                {isVi ? "Thương hiệu" : "Brands"}
              </h2>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {brands.map((b) => (
                  <Link
                    key={b.slug}
                    href={`/${locale}/products?brand=${b.slug}${category ? `&category=${category}` : ""}`}
                    className={`rounded border px-2.5 py-1 text-xs font-semibold transition ${
                      brand === b.slug
                        ? "border-seetech-amber bg-seetech-amber text-seetech-header"
                        : "border-seetech-border bg-seetech-surface/50 text-seetech-body hover:border-seetech-amber"
                    }`}
                  >
                    {b.name}
                  </Link>
                ))}
              </div>
            </div>
          </aside>

          {/* Right Product Grid */}
          <div className="lg:col-span-9">
            {products.length === 0 ? (
              <div className="rounded border border-seetech-border bg-seetech-surface/40 p-10 text-center text-sm text-neutral-500">
                {isVi ? "Không tìm thấy sản phẩm phù hợp với bộ lọc." : "No matching products found."}
              </div>
            ) : (
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {products.map((item) => (
                  <ProductCard key={item.slug} item={item} locale={locale} />
                ))}
              </div>
            )}
          </div>
        </div>
      </main>

      <ShowroomFooter locale={locale} />
    </div>
  );
}
