import { DICTIONARIES, Locale } from "@/lib/i18n";

export function ShowroomFooter({ locale }: { locale: Locale }) {
  const dict = DICTIONARIES[locale];

  return (
    <footer className="mt-16 w-full text-neutral-300">
      {/* Upper Footer (#262321) */}
      <div className="bg-seetech-nav py-12">
        <div className="mx-auto grid max-w-7xl gap-10 px-4 md:grid-cols-3">
          <div>
            <h3 className="mb-4 border-b border-neutral-700 pb-2 text-sm font-bold uppercase tracking-wider text-seetech-amber">
              {dict.footer.contactTitle}
            </h3>
            <p className="font-semibold text-white">{dict.companyName}</p>
            <p className="mt-2 text-sm text-neutral-300">{dict.footer.address}</p>
            <p className="mt-2 text-sm">
              Email:{" "}
              <a href="mailto:support@seetech.com.vn" className="font-medium text-seetech-amber hover:underline">
                support@seetech.com.vn
              </a>
            </p>
            <p className="mt-1 text-sm text-neutral-200">Hotline: 0937 668 993 — 0938 637 063</p>
          </div>

          <div>
            <h3 className="mb-4 border-b border-neutral-700 pb-2 text-sm font-bold uppercase tracking-wider text-seetech-amber">
              {dict.footer.policiesTitle}
            </h3>
            <ul className="space-y-2 text-sm">
              {dict.footer.policies.map((policy) => (
                <li key={policy}>
                  <a href="#policies" className="transition hover:text-seetech-amber">
                    {policy}
                  </a>
                </li>
              ))}
            </ul>
          </div>

          <div>
            <h3 className="mb-4 border-b border-neutral-700 pb-2 text-sm font-bold uppercase tracking-wider text-seetech-amber">
              {dict.footer.newsletterTitle}
            </h3>
            <p className="mb-3 text-sm text-neutral-300">{dict.tagline}</p>
            <div className="flex overflow-hidden rounded border border-neutral-700 bg-seetech-search">
              <input
                type="email"
                placeholder={dict.footer.newsletterPlaceholder}
                className="w-full bg-transparent px-3 py-2 text-sm text-white placeholder-neutral-400 focus:outline-none"
              />
              <button
                type="button"
                className="bg-seetech-amber px-4 text-xs font-bold uppercase text-seetech-header transition hover:bg-seetech-gold"
              >
                {dict.footer.newsletterCta}
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Bottom Copyright Bar (#1E1B1A) */}
      <div className="bg-seetech-copyright py-4 text-xs text-neutral-400">
        <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-2 px-4 sm:flex-row">
          <span>{dict.footer.copyright}</span>
          <span>https://www.seetech.com.vn</span>
        </div>
      </div>
    </footer>
  );
}
