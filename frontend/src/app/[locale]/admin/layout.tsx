import Link from "next/link";
import { LayoutDashboard, Layers, Cpu, FileSpreadsheet, Image as ImageIcon, ArrowLeft } from "lucide-react";
import { AdminAuthProvider } from "@/components/AdminAuthContext";
import { AdminTopBar } from "@/components/AdminTopBar";

export default async function AdminLayout({
  children,
  params,
}: {
  children: React.ReactNode;
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;

  const navItems = [
    { label: "Dashboard", icon: LayoutDashboard, href: `/${locale}/admin` },
    { label: "Products & Specs", icon: Layers, href: `/${locale}/admin/products` },
    { label: "AI Content Studio", icon: Cpu, href: `/${locale}/admin/ai-studio` },
    { label: "RFQ & Outbox", icon: FileSpreadsheet, href: `/${locale}/admin/rfqs` },
    { label: "Public News", icon: ImageIcon, href: `/${locale}/news` },
  ];

  return (
    <AdminAuthProvider>
      <div className="flex min-h-screen bg-seetech-surface/50">
        <aside className="hidden w-64 flex-col bg-seetech-header text-neutral-200 md:flex">
          <div className="border-b border-neutral-800 px-5 py-4">
            <div className="text-lg font-extrabold italic text-seetech-wordmark">
              See<span className="text-white">Tech</span>{" "}
              <span className="text-xs not-italic text-seetech-amber">CMS</span>
            </div>
          </div>
          <nav className="flex-1 space-y-1 p-3">
            {navItems.map((item) => (
              <Link
                key={item.label}
                href={item.href}
                className="flex items-center gap-3 rounded px-3 py-2.5 text-sm font-medium transition hover:bg-seetech-nav hover:text-seetech-amber"
              >
                <item.icon className="h-4 w-4 text-seetech-amber" />
                {item.label}
              </Link>
            ))}
          </nav>
          <div className="border-t border-neutral-800 p-4">
            <Link
              href={`/${locale}`}
              className="inline-flex items-center gap-2 text-xs font-semibold text-neutral-400 transition hover:text-seetech-amber"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to Public Showroom
            </Link>
          </div>
        </aside>

        <div className="flex flex-1 flex-col">
          <AdminTopBar locale={locale} />
          <main className="flex-1 p-6">{children}</main>
        </div>
      </div>
    </AdminAuthProvider>
  );
}
