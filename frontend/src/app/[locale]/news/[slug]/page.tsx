import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ShowroomFooter } from "@/components/ShowroomFooter";
import { ShowroomHeader } from "@/components/ShowroomHeader";
import { getArticleBySlug } from "@/lib/catalog";
import { Locale } from "@/lib/i18n";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}): Promise<Metadata> {
  const { locale, slug } = await params;
  const article = getArticleBySlug(slug);
  if (!article) return { title: "SEETECH" };
  return {
    title: `${article.title} | SEETECH`,
    description: article.excerpt || article.title,
    openGraph: {
      title: article.title,
      description: article.excerpt,
      type: "article",
      locale: locale === "en" ? "en_US" : "vi_VN",
    },
  };
}

export default async function NewsDetailPage({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}) {
  const { locale: rawLocale, slug } = await params;
  const locale = (rawLocale === "en" ? "en" : "vi") as Locale;
  const isVi = locale === "vi";
  const article = getArticleBySlug(slug);
  if (!article) {
    notFound();
  }

  return (
    <div className="flex min-h-screen flex-col">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{
          __html: JSON.stringify({
            "@context": "https://schema.org",
            "@type": "TechArticle",
            headline: article.title,
            datePublished: article.publishedDate || undefined,
            description: article.excerpt,
            publisher: { "@type": "Organization", name: "SEETECH Co., Ltd." },
          }),
        }}
      />
      <ShowroomHeader locale={locale} />
      <main className="mx-auto w-full max-w-4xl flex-1 px-4 pt-6">
        <nav className="mb-4 flex items-center gap-2 text-xs text-neutral-500">
          <Link href={`/${locale}`}>{isVi ? "Trang chủ" : "Home"}</Link>
          <span>/</span>
          <Link href={`/${locale}/news`}>{isVi ? "Tin tức" : "News"}</Link>
        </nav>
        <article className="rounded border border-seetech-border bg-white p-6 md:p-8">
          <span className="text-xs font-bold text-seetech-orange">{article.publishedDate}</span>
          <h1 className="mt-2 text-2xl font-extrabold text-seetech-ink md:text-3xl">{article.title}</h1>
          {article.contentHtml && (
            <div
              className="prose mt-6 max-w-none text-sm leading-relaxed text-seetech-body"
              dangerouslySetInnerHTML={{ __html: article.contentHtml }}
            />
          )}
        </article>
      </main>
      <ShowroomFooter locale={locale} />
    </div>
  );
}
