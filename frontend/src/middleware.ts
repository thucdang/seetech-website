import { NextRequest, NextResponse } from "next/server";
import legacyRedirects from "@/lib/legacyRedirects.json";

const LOCALES = ["vi", "en"] as const;
const DEFAULT_LOCALE = "vi";
const REDIRECT_MAP = new Map<string, string>(
  Object.entries(legacyRedirects as Record<string, string>)
);
const PUBLIC_ONLY_HOSTS = new Set(["www.seetech.com.vn", "seetech.com.vn"]);

export function middleware(request: NextRequest) {
  const { pathname } = request.nextUrl;
  const host = (request.headers.get("host") || "").split(":")[0].toLowerCase();

  if (
    pathname.startsWith("/_next") ||
    pathname.startsWith("/api") ||
    pathname.startsWith("/uploads") ||
    pathname === "/sitemap.xml" ||
    pathname === "/robots.txt"
  ) {
    return NextResponse.next();
  }

  // Defense-in-depth: never expose Admin CMS routes on the public domain
  if (PUBLIC_ONLY_HOSTS.has(host) && /^\/(?:(?:vi|en)\/)?admin(?:\/|$)/i.test(pathname)) {
    return NextResponse.rewrite(new URL("/not-found", request.url), { status: 404 });
  }

  // Dedicated Admin domain lands directly on Admin CMS
  if (host.startsWith("admin.") && pathname === "/") {
    return NextResponse.redirect(new URL(`/${DEFAULT_LOCALE}/admin`, request.url));
  }

  // 1. Phase 6: Legacy 301 Redirect Engine (exact & locale-stripped lookup)
  const normalizedPath = pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
  const candidateKeys = [normalizedPath];
  if (normalizedPath.startsWith("/vi/") || normalizedPath.startsWith("/en/")) {
    candidateKeys.push(normalizedPath.slice(3));
  }
  for (const key of candidateKeys) {
    const target = REDIRECT_MAP.get(key);
    if (target) {
      const dest = new URL(target, request.url);
      return NextResponse.redirect(dest, 301);
    }
  }

  // Fallback for legacy /vi/categories/<slug> links -> /vi/products?category=<slug>
  const catMatch = normalizedPath.match(/^\/(vi|en)\/categories\/([^/]+)$/);
  if (catMatch) {
    const dest = request.nextUrl.clone();
    dest.pathname = `/${catMatch[1]}/products`;
    dest.searchParams.set("category", catMatch[2]);
    return NextResponse.redirect(dest, 301);
  }

  if (pathname.includes(".")) {
    return NextResponse.next();
  }

  // 2. Bilingual locale prefix enforcement
  const hasLocale = LOCALES.some(
    (locale) => pathname === `/${locale}` || pathname.startsWith(`/${locale}/`)
  );

  if (!hasLocale) {
    const url = request.nextUrl.clone();
    url.pathname = `/${DEFAULT_LOCALE}${pathname === "/" ? "" : pathname}`;
    return NextResponse.redirect(url);
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"],
};
