import { notFound } from "next/navigation";
import { RfqProvider } from "@/components/RfqContext";
import { RfqDrawer } from "@/components/RfqDrawer";
import { isValidLocale } from "@/lib/i18n";

export default async function LocaleLayout({
  children,
  params,
}: {
  children: React.ReactNode;
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  if (!isValidLocale(locale)) {
    notFound();
  }

  return (
    <RfqProvider>
      {children}
      <RfqDrawer locale={locale} />
    </RfqProvider>
  );
}
