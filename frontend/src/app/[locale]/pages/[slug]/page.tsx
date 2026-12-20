import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ChevronRight, Mail, MapPin, Phone } from "lucide-react";
import { getStaticPageBySlug } from "@/lib/catalog";
import { isValidLocale } from "@/lib/i18n";
import { ShowroomHeader } from "@/components/ShowroomHeader";
import { ShowroomFooter } from "@/components/ShowroomFooter";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}): Promise<Metadata> {
  const { locale, slug } = await params;
  const page = getStaticPageBySlug(slug);
  if (!page) return { title: "SEETECH" };
  return {
    title: `${page.title} | SEETECH`,
    description: page.contentText.slice(0, 160) || "SEETECH Broadcast & Pro AV Solutions Vietnam",
    openGraph: {
      title: page.title,
      type: "website",
      locale: locale === "en" ? "en_US" : "vi_VN",
    },
  };
}

export default async function StaticPageDetail({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}) {
  const { locale, slug } = await params;
  const safeLocale = isValidLocale(locale) ? locale : "vi";
  const page = getStaticPageBySlug(slug);
  if (!page) {
    notFound();
  }

  return (
    <div className="min-h-screen bg-seetech-surface text-seetech-body">
      <ShowroomHeader locale={safeLocale} />

      <main className="mx-auto max-w-5xl px-4 py-8">
        <nav aria-label="Breadcrumb" className="mb-4 flex items-center gap-1.5 text-xs text-seetech-muted">
          <Link href={`/${safeLocale}`} className="hover:text-seetech-orange">
            {safeLocale === "en" ? "Home" : "Trang chủ"}
          </Link>
          <ChevronRight className="h-3.5 w-3.5" />
          <span className="font-semibold text-seetech-ink">{page.title}</span>
        </nav>

        <article className="rounded border border-seetech-border bg-white p-6 md:p-8">
          <h1 className="border-b-2 border-seetech-amber pb-3 text-2xl font-extrabold text-seetech-ink">
            {page.title}
          </h1>

          {page.contentHtml && !page.isEmptyOrPlaceholder ? (
            <div
              className="prose prose-sm mt-6 max-w-none leading-relaxed text-seetech-body"
              dangerouslySetInnerHTML={{ __html: page.contentHtml }}
            />
          ) : (
            <div className="mt-6 space-y-5 text-sm leading-relaxed text-seetech-body">
              <p>
                {safeLocale === "en"
                  ? "SEETECH Co., Ltd. is a trusted Broadcast, Pro-AV & Studio System Integrator in Vietnam, representing Lumantek, Canon Broadcast, Sony Pro, Libec, Ross Video, and BirdDog."
                  : "Công ty TNHH Công Nghệ SeeTech chuyên tư vấn, tích hợp hệ thống truyền hình Broadcast, Pro-AV, trường quay 4K/12G-SDI & IP SMPTE ST 2110 tại Việt Nam."}
              </p>
              <div className="grid gap-4 rounded border border-seetech-border bg-seetech-surface/70 p-4 md:grid-cols-3">
                <div className="flex items-start gap-2.5 text-xs">
                  <Phone className="mt-0.5 h-4 w-4 text-seetech-orange" />
                  <div>
                    <div className="font-bold text-seetech-ink">Hotline Kinh Doanh &amp; Kỹ Thuật</div>
                    <div>0937 668 993 - 0938 637 063</div>
                  </div>
                </div>
                <div className="flex items-start gap-2.5 text-xs">
                  <Mail className="mt-0.5 h-4 w-4 text-seetech-orange" />
                  <div>
                    <div className="font-bold text-seetech-ink">Email Hỗ Trợ &amp; Báo Giá</div>
                    <div>support@seetech.com.vn</div>
                  </div>
                </div>
                <div className="flex items-start gap-2.5 text-xs">
                  <MapPin className="mt-0.5 h-4 w-4 text-seetech-orange" />
                  <div>
                    <div className="font-bold text-seetech-ink">Văn Phòng TP.HCM</div>
                    <div>TP. Hồ Chí Minh, Việt Nam</div>
                  </div>
                </div>
              </div>
              <div>
                <Link
                  href={`/${safeLocale}/products`}
                  className="inline-block rounded bg-seetech-amber px-5 py-2.5 text-xs font-bold uppercase text-seetech-header transition hover:bg-seetech-gold"
                >
                  {safeLocale === "en" ? "Explore Broadcast Catalog" : "Xem Danh mục Thiết bị Broadcast"}
                </Link>
              </div>
            </div>
          )}
        </article>
      </main>

      <ShowroomFooter locale={safeLocale} />
    </div>
  );
}
