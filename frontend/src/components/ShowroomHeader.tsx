"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Mail, Phone, Search, ShoppingBag } from "lucide-react";
import { DICTIONARIES, Locale } from "@/lib/i18n";
import { useRfq } from "./RfqContext";

export function ShowroomHeader({ locale }: { locale: Locale }) {
  const dict = DICTIONARIES[locale];
  const pathname = usePathname() || "";
  const otherLocale: Locale = locale === "vi" ? "en" : "vi";
  const { totalQuantity, openDrawer } = useRfq();

  return (
    <header className="w-full border-b border-seetech-border">
      {/* Top Utility Bar (#2B2B2B) */}
      <div className="bg-seetech-topbar text-xs text-neutral-300">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2 px-4 py-2.5">
          <div className="flex flex-wrap items-center gap-4">
            <span className="inline-flex items-center gap-1.5 font-medium text-seetech-amber">
              <Phone className="h-3.5 w-3.5" />
              0937 668 993 - 0938 637 063
            </span>
            <a
              href="mailto:support@seetech.com.vn"
              className="inline-flex items-center gap-1.5 text-neutral-200 transition hover:text-seetech-amber"
            >
              <Mail className="h-3.5 w-3.5" />
              support@seetech.com.vn
            </a>
          </div>
          <div className="flex items-center gap-4">
            <Link
              href={`/${otherLocale}`}
              className="rounded border border-neutral-600 px-2 py-0.5 font-semibold text-white transition hover:border-seetech-amber hover:text-seetech-amber"
            >
              {locale === "vi" ? "EN" : "VI"}
            </Link>
            <button
              type="button"
              onClick={openDrawer}
              className="inline-flex items-center gap-1.5 font-semibold text-white transition hover:text-seetech-amber"
            >
              <ShoppingBag className="h-4 w-4 text-seetech-amber" />
              <span>{dict.rfqBasket}</span>
              <span className="rounded-full bg-seetech-amber px-1.5 py-0.5 text-[11px] font-bold text-seetech-header">
                {totalQuantity}
              </span>
            </button>
          </div>
        </div>
      </div>

      {/* Main Header (#151515) */}
      <div className="bg-seetech-header">
        <div className="mx-auto flex max-w-7xl flex-col gap-4 px-4 py-4 md:flex-row md:items-center md:justify-between">
          <Link href={`/${locale}`} className="flex items-center gap-3">
            <div className="flex flex-col leading-none">
              <span className="text-2xl font-extrabold italic tracking-tight text-seetech-wordmark">
                See<span className="text-white">Tech</span>
              </span>
              <span className="mt-1 text-[10px] font-semibold uppercase tracking-widest text-seetech-amber">
                Broadcast &amp; Pro AV
              </span>
            </div>
          </Link>

          <form
            action={`/${locale}/products`}
            method="GET"
            className="flex w-full max-w-xl overflow-hidden rounded border border-neutral-700 bg-seetech-search"
          >
            <input
              type="search"
              name="q"
              placeholder={dict.searchPlaceholder}
              className="w-full bg-transparent px-4 py-2.5 text-sm text-white placeholder-neutral-400 focus:outline-none"
            />
            <button
              type="submit"
              aria-label="Search"
              className="flex items-center justify-center bg-seetech-amber px-5 text-seetech-header transition hover:bg-seetech-gold"
            >
              <Search className="h-4 w-4" />
            </button>
          </form>
        </div>
      </div>

      {/* Main Navigation Bar (#262321) */}
      <nav className="bg-seetech-nav">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-1 px-4 text-xs font-bold tracking-wide text-white sm:text-sm">
          {[
            { label: dict.nav.home, href: `/${locale}`, active: pathname === `/${locale}` },
            {
              label: dict.nav.about,
              href: `/${locale}/pages/Gioi-thieu-1512611949-8441230`,
              active: pathname.includes("/pages/Gioi-thieu"),
            },
            {
              label: dict.nav.products,
              href: `/${locale}/products`,
              active: pathname.startsWith(`/${locale}/products`),
            },
            {
              label: dict.nav.news,
              href: `/${locale}/news`,
              active: pathname.startsWith(`/${locale}/news`),
            },
            {
              label: dict.nav.services,
              href: `/${locale}/pages/Dich-vu-1512611949-6174574`,
              active: pathname.includes("/pages/Dich-vu"),
            },
            {
              label: dict.nav.careers,
              href: `/${locale}/pages/Tuyen-dung-1512611949-2515918`,
              active: pathname.includes("/pages/Tuyen-dung"),
            },
            {
              label: dict.nav.contact,
              href: `/${locale}/pages/https-seetech-com-vn-contact`,
              active: pathname.includes("contact"),
            },
          ].map((item) => (
            <Link
              key={item.label}
              href={item.href}
              className={`px-4 py-3.5 transition ${
                item.active
                  ? "bg-seetech-amber text-seetech-header"
                  : "text-neutral-100 hover:bg-neutral-800 hover:text-seetech-amber"
              }`}
            >
              {item.label}
            </Link>
          ))}
        </div>
      </nav>
    </header>
  );
}
