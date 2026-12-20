import { AdminAutomationPanel } from "@/components/AdminAutomationPanel";

export default function AdminDashboardPage() {
  return (
    <div>
      <div className="grid gap-4 md:grid-cols-3">
        <div className="rounded border border-seetech-border bg-white p-5">
          <div className="text-xs font-bold uppercase text-seetech-orange">Phase 1 &amp; 2 Status</div>
          <div className="mt-1 text-xl font-extrabold text-seetech-ink">Foundation &amp; Catalog Ready</div>
          <p className="mt-2 text-sm text-seetech-body">
            RBAC Auth, Durable Task Engine (v2.4.1 CTEs), Catalog Triggers, and Easy Hosting scripts configured.
          </p>
        </div>
        <div className="rounded border border-seetech-border bg-white p-5">
          <div className="text-xs font-bold uppercase text-seetech-orange">Legacy Backup Ready</div>
          <div className="mt-1 text-xl font-extrabold text-seetech-ink">65 Products / 79 Spec Tables</div>
          <p className="mt-2 text-sm text-seetech-body">
            7 news articles, 11 policy pages, and 107 301-redirect URLs archived in <code>legacy_backup/</code>.
          </p>
        </div>
        <div className="rounded border border-seetech-border bg-white p-5">
          <div className="text-xs font-bold uppercase text-seetech-orange">Publishing Safety</div>
          <div className="mt-1 text-xl font-extrabold text-seetech-ink">Human-Approved Automation</div>
          <p className="mt-2 text-sm text-seetech-body">
            AI extracts drafts with <code>REQUIRES_VERIFICATION</code>; scheduled publisher promotes approved items automatically.
          </p>
        </div>
      </div>

      <AdminAutomationPanel />
    </div>
  );
}
