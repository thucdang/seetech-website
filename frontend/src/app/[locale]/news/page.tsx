import Link from "next/link";
import { ShowroomFooter } from "@/components/ShowroomFooter";
import { ShowroomHeader } from "@/components/ShowroomHeader";
import { listAllArticles } from "@/lib/catalog";
import { Locale } from "@/lib/i18n";

export default async function NewsListPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale: rawLocale } = await params;
  const locale = (rawLocale === "en" ? "en" : "vi") as Locale;
  const isVi = locale === "vi";
  const articles = listAllArticles();

  return (
    <div className="flex min-h-screen flex-col">
      <ShowroomHeader locale={locale} />
      <main className="mx-auto w-full max-w-7xl flex-1 px-4 pt-6">
        <h1 className="border-b-2 border-seetech-amber pb-2 text-2xl font-extrabold uppercase text-seetech-ink">
          {isVi ? "Tin tức & Kiến thức Kỹ thuật" : "Technical News & Insights"}
        </h1>
        <div className="mt-6 grid gap-6 md:grid-cols-2 lg:grid-cols-3">
          {articles.map((art) => (
            <Link
              key={art.slug}
              href={`/${locale}/news/${art.slug}`}
              className="rounded border border-seetech-border bg-white p-5 transition hover:border-seetech-amber"
            >
              <span className="text-xs font-bold text-seetech-orange">{art.publishedDate}</span>
              <h2 className="mt-2 text-base font-bold text-seetech-ink">{art.title}</h2>
              <p className="mt-2 line-clamp-3 text-sm text-seetech-body">{art.excerpt}</p>
            </Link>
          ))}
        </div>
      </main>
      <ShowroomFooter locale={locale} />
    </div>
  );
}
