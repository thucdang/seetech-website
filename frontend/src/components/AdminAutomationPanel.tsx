"use client";

import { useState } from "react";
import { Bot, CalendarClock, Database, UploadCloud } from "lucide-react";
import { useAdminAuth } from "@/components/AdminAuthContext";

export function AdminAutomationPanel() {
  const { adminFetch } = useAdminAuth();
  const [productUrl, setProductUrl] = useState("");
  const [productNotes, setProductNotes] = useState("");
  const [articleTopic, setArticleTopic] = useState("");
  const [scheduleAt, setScheduleAt] = useState("");
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  async function callAutomation(endpoint: string, payload: Record<string, unknown>) {
    setStatusMessage("Sending request to backend automation engine...");
    try {
      const res = await adminFetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Requested-With": "XMLHttpRequest" },
        body: JSON.stringify(payload),
      });
      const json = await res.json();
      if (!res.ok) {
        setStatusMessage(
          `Backend response (${res.status}): ${json?.error?.message || "Requires Admin JWT login and running Docker PostgreSQL"}`
        );
        return;
      }
      setStatusMessage(`Success: ${JSON.stringify(json.data)}`);
    } catch {
      setStatusMessage("Backend server is not running yet. Run Docker Compose (scripts/setup_local.ps1) first.");
    }
  }

  return (
    <div className="mt-6 space-y-6">
      {statusMessage && (
        <div className="rounded border border-seetech-amber bg-seetech-amber/10 px-4 py-3 text-sm font-medium text-seetech-ink">
          {statusMessage}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Card 1: 1-Click Legacy Import */}
        <div className="flex flex-col justify-between rounded border border-seetech-border bg-white p-5">
          <div>
            <div className="inline-flex items-center gap-2 text-xs font-bold uppercase text-seetech-orange">
              <Database className="h-4 w-4" />
              Legacy Migration
            </div>
            <h2 className="mt-2 text-base font-bold text-seetech-ink">1-Click Import (65 SP &amp; 7 Tin tức)</h2>
            <p className="mt-2 text-xs leading-relaxed text-seetech-body">
              Tự động nạp toàn bộ 65 sản phẩm, 79 bảng thông số kỹ thuật, 23 danh mục, 7 bài viết và 107 URL 301 Redirect từ thư mục <code>legacy_backup/</code> vào PostgreSQL.
            </p>
          </div>
          <button
            type="button"
            onClick={() => callAutomation("/admin/automation/import-legacy", { publish_imported: true })}
            className="mt-4 inline-flex items-center justify-center gap-2 rounded bg-seetech-amber px-4 py-2 text-xs font-bold text-seetech-header transition hover:bg-seetech-gold"
          >
            <UploadCloud className="h-4 w-4" />
            Import Legacy Data Now
          </button>
        </div>

        {/* Card 2: AI Auto-Draft Product */}
        <div className="flex flex-col justify-between rounded border border-seetech-border bg-white p-5">
          <div>
            <div className="inline-flex items-center gap-2 text-xs font-bold uppercase text-seetech-orange">
              <Bot className="h-4 w-4" />
              AI Product Auto-Draft
            </div>
            <h2 className="mt-2 text-base font-bold text-seetech-ink">Tự động lấy thông số Sản phẩm mới</h2>
            <p className="mt-1 text-xs text-seetech-body">
              Dán link hãng sản xuất (Lumantek, Libec, Sony, Canon). AI tách thông số ở trạng thái <strong>REQUIRES_VERIFICATION</strong> để duyệt 1-click trước khi đăng.
            </p>
            <input
              type="url"
              value={productUrl}
              onChange={(e) => setProductUrl(e.target.value)}
              placeholder="https://manufacturer.com/product-page"
              className="mt-3 w-full rounded border border-seetech-border px-3 py-2 text-xs focus:border-seetech-amber focus:outline-none"
            />
            <textarea
              rows={2}
              value={productNotes}
              onChange={(e) => setProductNotes(e.target.value)}
              placeholder="Ghi chú kỹ thuật bổ sung (nếu có)..."
              className="mt-2 w-full rounded border border-seetech-border px-3 py-2 text-xs focus:border-seetech-amber focus:outline-none"
            />
          </div>
          <button
            type="button"
            onClick={() =>
              callAutomation("/admin/automation/ai-product-draft", {
                source_url: productUrl || null,
                manufacturer_notes: productNotes || null,
              })
            }
            className="mt-4 rounded bg-seetech-nav px-4 py-2 text-xs font-bold text-white transition hover:bg-seetech-header"
          >
            Queue AI Product Extraction
          </button>
        </div>

        {/* Card 3: AI Article Writer & Scheduler */}
        <div className="flex flex-col justify-between rounded border border-seetech-border bg-white p-5">
          <div>
            <div className="inline-flex items-center gap-2 text-xs font-bold uppercase text-seetech-orange">
              <CalendarClock className="h-4 w-4" />
              AI News &amp; Scheduled Publish
            </div>
            <h2 className="mt-2 text-base font-bold text-seetech-ink">Tự động viết Tin tức &amp; Hẹn giờ đăng</h2>
            <p className="mt-1 text-xs text-seetech-body">
              Tạo nháp bài viết song ngữ VI/EN chuẩn SEO và hẹn lịch tự động đăng sau khi biên tập viên bấm duyệt.
            </p>
            <input
              type="text"
              value={articleTopic}
              onChange={(e) => setArticleTopic(e.target.value)}
              placeholder="Chủ đề bài viết (VD: Giải pháp Livestream 12G-SDI)..."
              className="mt-3 w-full rounded border border-seetech-border px-3 py-2 text-xs focus:border-seetech-amber focus:outline-none"
            />
            <input
              type="datetime-local"
              value={scheduleAt}
              onChange={(e) => setScheduleAt(e.target.value)}
              className="mt-2 w-full rounded border border-seetech-border px-3 py-2 text-xs focus:border-seetech-amber focus:outline-none"
            />
          </div>
          <button
            type="button"
            onClick={() =>
              callAutomation("/admin/automation/ai-article-draft", {
                topic: articleTopic || "Broadcast Livestream Solution",
                scheduled_publish_at: scheduleAt ? new Date(scheduleAt).toISOString() : null,
              })
            }
            className="mt-4 rounded bg-seetech-nav px-4 py-2 text-xs font-bold text-white transition hover:bg-seetech-header"
          >
            Queue AI Article Draft
          </button>
        </div>
      </div>
    </div>
  );
}
