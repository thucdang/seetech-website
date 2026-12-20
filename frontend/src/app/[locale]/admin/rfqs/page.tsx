"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  CheckCircle2,
  Download,
  MailCheck,
  MessageSquarePlus,
  RefreshCw,
  RotateCw,
  Search,
} from "lucide-react";
import { useAdminAuth } from "@/components/AdminAuthContext";

interface RfqSummary {
  id: string;
  rfq_number: string;
  company_name: string;
  contact_person: string;
  email: string;
  phone: string;
  status: string;
  items_count: number;
  created_at: string | null;
}

interface RfqDetail {
  id: string;
  rfq_number: string;
  company_name: string;
  contact_person: string;
  email: string;
  phone: string;
  address?: string | null;
  customer_notes?: string | null;
  status: string;
  items: Array<{
    id: string;
    product_name: string;
    model: string;
    quantity: number;
    customer_notes?: string | null;
  }>;
  history: Array<{
    from_status?: string | null;
    to_status: string;
    change_notes?: string | null;
    created_at: string;
  }>;
  notes: Array<{
    id: string;
    note_text: string;
    created_at: string;
  }>;
  notifications: Array<{
    id: string;
    channel: string;
    recipient: string;
    status: string;
    attempts: number;
    lease_generation: number;
    last_error?: string | null;
    sent_at?: string | null;
  }>;
}

const RFQ_STATUSES = [
  "NEW",
  "PROCESSING",
  "WAITING_FOR_INFORMATION",
  "QUOTED",
  "COMPLETED",
  "CANCELLED",
] as const;

export default function AdminRfqsPage() {
  const params = useParams<{ locale: string }>();
  const locale = params?.locale === "en" ? "en" : "vi";
  const { user, loading: authLoading, adminFetch } = useAdminAuth();

  const [rfqs, setRfqs] = useState<RfqSummary[]>([]);
  const [selectedRfq, setSelectedRfq] = useState<RfqDetail | null>(null);
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [query, setQuery] = useState<string>("");
  const [newStatus, setNewStatus] = useState<string>("PROCESSING");
  const [statusNote, setStatusNote] = useState<string>("");
  const [internalNote, setInternalNote] = useState<string>("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const loadRfqDetail = useCallback(
    async (rfqId: string) => {
      try {
        const res = await adminFetch(`/admin/rfqs/${rfqId}`);
        if (!res.ok) return;
        const json = await res.json();
        const detail = json?.data as RfqDetail;
        setSelectedRfq(detail);
        setNewStatus(detail.status);
      } catch {
        // Ignore transient detail fetch failure
      }
    },
    [adminFetch]
  );

  const loadRfqs = useCallback(async () => {
    setBusy(true);
    try {
      const sp = new URLSearchParams();
      if (statusFilter) sp.set("status", statusFilter);
      if (query.trim()) sp.set("q", query.trim());
      const res = await adminFetch(`/admin/rfqs?${sp.toString()}`);
      const json = await res.json().catch(() => null);
      if (!res.ok) {
        setNotice(json?.error?.message || `HTTP ${res.status}: Vui lòng đăng nhập Admin.`);
        return;
      }
      const list = (json?.data || []) as RfqSummary[];
      setRfqs(list);
      setNotice(`Đã tải ${list.length} yêu cầu báo giá từ PostgreSQL.`);
      if (list.length > 0 && !selectedRfq) {
        await loadRfqDetail(list[0].id);
      }
    } catch {
      setNotice("Không kết nối được backend FastAPI.");
    } finally {
      setBusy(false);
    }
  }, [adminFetch, loadRfqDetail, query, selectedRfq, statusFilter]);

  useEffect(() => {
    if (!authLoading && user) {
      loadRfqs();
    }
  }, [authLoading, loadRfqs, user]);

  async function handleExportExcel() {
    setBusy(true);
    try {
      const res = await adminFetch("/admin/rfqs/export-excel");
      if (!res.ok) {
        setNotice(`Xuất Excel thất bại (HTTP ${res.status}).`);
        return;
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "seetech_rfqs_export.xlsx";
      a.click();
      URL.revokeObjectURL(url);
      setNotice("Đã tải xuống seetech_rfqs_export.xlsx.");
    } finally {
      setBusy(false);
    }
  }

  async function handleUpdateStatus(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedRfq) return;
    setBusy(true);
    try {
      const res = await adminFetch(`/admin/rfqs/${selectedRfq.id}/status`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json", "X-Requested-With": "XMLHttpRequest" },
        body: JSON.stringify({ status: newStatus, notes: statusNote || null }),
      });
      if (!res.ok) {
        setNotice(`Không cập nhật được trạng thái (HTTP ${res.status}).`);
        return;
      }
      setStatusNote("");
      setNotice(`Đã chuyển ${selectedRfq.rfq_number} sang trạng thái ${newStatus}.`);
      await loadRfqs();
      await loadRfqDetail(selectedRfq.id);
    } finally {
      setBusy(false);
    }
  }

  async function handleAddNote(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedRfq || !internalNote.trim()) return;
    setBusy(true);
    try {
      const res = await adminFetch(`/admin/rfqs/${selectedRfq.id}/notes`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Requested-With": "XMLHttpRequest" },
        body: JSON.stringify({ note_text: internalNote.trim() }),
      });
      if (res.ok) {
        setInternalNote("");
        setNotice("Đã lưu ghi chú nội bộ.");
        await loadRfqDetail(selectedRfq.id);
      }
    } finally {
      setBusy(false);
    }
  }

  async function handleResendOutbox(notifId: string) {
    if (!selectedRfq) return;
    setBusy(true);
    try {
      const res = await adminFetch(`/admin/rfqs/${selectedRfq.id}/notifications/${notifId}/retry`, {
        method: "POST",
        headers: { "X-Requested-With": "XMLHttpRequest" },
      });
      const json = await res.json().catch(() => null);
      if (!res.ok) {
        setNotice(json?.error?.message || `Retry thất bại (HTTP ${res.status}).`);
        return;
      }
      setNotice(`Đã kích hoạt gửi lại Outbox (lease_generation=${json?.data?.lease_generation}).`);
      await loadRfqDetail(selectedRfq.id);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-5">
      {/* Header & Filter Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded border border-seetech-border bg-white p-5">
        <div>
          <h2 className="text-lg font-extrabold text-seetech-ink">RFQ &amp; Transactional Outbox Workspace</h2>
          <p className="text-xs text-seetech-body">
            Quản lý đơn báo giá B2B, cập nhật trạng thái, ghi chú kỹ sư nội bộ, xuất Excel và gửi lại email Outbox.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={busy}
            onClick={loadRfqs}
            className="inline-flex items-center gap-1.5 rounded bg-seetech-amber px-3.5 py-2 text-xs font-bold text-seetech-header transition hover:bg-seetech-gold disabled:opacity-50"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Tải danh sách RFQ
          </button>
          <button
            type="button"
            disabled={busy || !user}
            onClick={handleExportExcel}
            className="inline-flex items-center gap-1.5 rounded border border-seetech-border bg-seetech-surface px-3.5 py-2 text-xs font-bold text-seetech-ink hover:border-seetech-amber disabled:opacity-50"
          >
            <Download className="h-3.5 w-3.5" />
            Export Excel (.xlsx)
          </button>
        </div>
      </div>

      {!authLoading && !user && (
        <div className="flex items-center justify-between rounded border border-amber-300 bg-amber-50 p-4 text-xs text-amber-900">
          <span>Bạn chưa đăng nhập phiên quản trị Admin JWT. Vui lòng đăng nhập để xem và xử lý đơn RFQ.</span>
          <Link
            href={`/${locale}/admin/login`}
            className="rounded bg-seetech-header px-3 py-1.5 font-bold text-seetech-amber"
          >
            Đi tới Đăng nhập Admin
          </Link>
        </div>
      )}

      {notice && (
        <div className="rounded border border-seetech-amber bg-seetech-amber/10 px-4 py-2.5 text-xs font-medium text-seetech-ink">
          {notice}
        </div>
      )}

      {/* Search & Status Filter */}
      <div className="flex flex-wrap items-center gap-3 rounded border border-seetech-border bg-white p-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-neutral-400" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Tìm theo mã RFQ hoặc tên công ty..."
            className="w-full rounded border border-seetech-border py-1.5 pl-8 pr-3 text-xs focus:border-seetech-amber focus:outline-none"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded border border-seetech-border px-3 py-1.5 text-xs font-medium text-seetech-ink"
        >
          <option value="">Tất cả trạng thái</option>
          {RFQ_STATUSES.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
        <button
          type="button"
          onClick={loadRfqs}
          className="rounded bg-seetech-header px-4 py-1.5 text-xs font-bold text-white hover:bg-neutral-800"
        >
          Lọc
        </button>
      </div>

      {/* Master-Detail Split */}
      <div className="grid gap-5 lg:grid-cols-12">
        <div className="overflow-x-auto rounded border border-seetech-border bg-white lg:col-span-6">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-seetech-border bg-seetech-surface text-[11px] uppercase text-seetech-muted">
                <th className="p-3">Mã RFQ</th>
                <th className="p-3">Khách hàng</th>
                <th className="p-3">SL Thiết bị</th>
                <th className="p-3">Trạng thái</th>
              </tr>
            </thead>
            <tbody>
              {rfqs.length === 0 ? (
                <tr>
                  <td colSpan={4} className="p-6 text-center text-seetech-muted">
                    Chưa có yêu cầu báo giá nào khớp bộ lọc.
                  </td>
                </tr>
              ) : (
                rfqs.map((r) => (
                  <tr
                    key={r.id}
                    onClick={() => loadRfqDetail(r.id)}
                    className={`cursor-pointer border-b border-seetech-border/60 transition ${
                      selectedRfq?.id === r.id ? "bg-seetech-amber/10" : "hover:bg-seetech-surface/60"
                    }`}
                  >
                    <td className="p-3 font-bold text-seetech-ink">{r.rfq_number}</td>
                    <td className="p-3">
                      <div className="font-semibold text-seetech-ink">{r.company_name}</div>
                      <div className="text-[11px] text-seetech-muted">
                        {r.contact_person} · {r.phone}
                      </div>
                    </td>
                    <td className="p-3 font-bold">{r.items_count}</td>
                    <td className="p-3">
                      <span className="rounded bg-seetech-surface px-2 py-0.5 text-[10px] font-bold text-seetech-ink">
                        {r.status}
                      </span>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Selected RFQ Inspector */}
        <div className="rounded border border-seetech-border bg-white p-5 lg:col-span-6">
          {!selectedRfq ? (
            <div className="py-12 text-center text-xs text-seetech-muted">
              Chọn 1 đơn RFQ ở bảng bên trái để xem chi tiết thiết bị, đổi trạng thái &amp; kiểm tra Outbox email.
            </div>
          ) : (
            <div className="space-y-5 text-xs">
              <div className="flex flex-wrap items-start justify-between gap-2 border-b border-seetech-border pb-3">
                <div>
                  <h3 className="text-base font-extrabold text-seetech-ink">
                    {selectedRfq.rfq_number} — {selectedRfq.company_name}
                  </h3>
                  <p className="mt-1 text-seetech-body">
                    {selectedRfq.contact_person} · {selectedRfq.email} · {selectedRfq.phone}
                  </p>
                  {selectedRfq.customer_notes && (
                    <p className="mt-1 rounded bg-seetech-surface p-2 text-[11px] text-seetech-ink">
                      Ghi chú khách hàng: {selectedRfq.customer_notes}
                    </p>
                  )}
                </div>
                <span className="rounded bg-seetech-amber px-2.5 py-1 text-[11px] font-bold text-seetech-header">
                  {selectedRfq.status}
                </span>
              </div>

              {/* Requested Items */}
              <div>
                <h4 className="mb-2 font-bold uppercase text-seetech-muted">Thiết bị yêu cầu ({selectedRfq.items.length})</h4>
                <ul className="space-y-1.5">
                  {selectedRfq.items.map((item) => (
                    <li key={item.id} className="flex items-center justify-between rounded border border-seetech-border/70 px-3 py-2">
                      <div>
                        <span className="font-bold text-seetech-ink">{item.product_name}</span>
                        <span className="ml-2 text-[11px] text-seetech-muted">Model: {item.model}</span>
                      </div>
                      <span className="rounded bg-seetech-surface px-2 py-0.5 font-bold">x{item.quantity}</span>
                    </li>
                  ))}
                </ul>
              </div>

              {/* Status Update Form */}
              <form onSubmit={handleUpdateStatus} className="space-y-2 rounded border border-seetech-border bg-seetech-surface/40 p-3">
                <div className="font-bold text-seetech-ink">Cập nhật trạng thái xử lý</div>
                <div className="flex flex-wrap gap-2">
                  <select
                    value={newStatus}
                    onChange={(e) => setNewStatus(e.target.value)}
                    className="rounded border border-seetech-border bg-white px-2.5 py-1.5 text-xs font-semibold"
                  >
                    {RFQ_STATUSES.map((s) => (
                      <option key={s} value={s}>
                        {s}
                      </option>
                    ))}
                  </select>
                  <input
                    type="text"
                    value={statusNote}
                    onChange={(e) => setStatusNote(e.target.value)}
                    placeholder="Lý do chuyển trạng thái..."
                    className="flex-1 rounded border border-seetech-border bg-white px-2.5 py-1.5 text-xs"
                  />
                  <button
                    type="submit"
                    disabled={busy}
                    className="inline-flex items-center gap-1 rounded bg-emerald-600 px-3 py-1.5 font-bold text-white hover:bg-emerald-700"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" /> Lưu
                  </button>
                </div>
              </form>

              {/* Outbox Email Notifications */}
              <div>
                <h4 className="mb-2 flex items-center gap-1.5 font-bold uppercase text-seetech-muted">
                  <MailCheck className="h-3.5 w-3.5 text-seetech-orange" />
                  Transactional Outbox ({selectedRfq.notifications.length})
                </h4>
                <div className="space-y-2">
                  {selectedRfq.notifications.map((n) => (
                    <div key={n.id} className="flex flex-wrap items-center justify-between gap-2 rounded border border-seetech-border p-2.5">
                      <div>
                        <div className="font-bold text-seetech-ink">
                          {n.recipient} ·{" "}
                          <span className={n.status === "SENT" ? "text-emerald-700" : "text-seetech-orange"}>
                            {n.status}
                          </span>
                        </div>
                        <div className="text-[11px] text-seetech-muted">
                          Attempts: {n.attempts} · Gen #{n.lease_generation}
                          {n.last_error ? ` · Err: ${n.last_error.slice(0, 80)}` : ""}
                        </div>
                      </div>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => handleResendOutbox(n.id)}
                        className="inline-flex items-center gap-1 rounded border border-seetech-border px-2.5 py-1 text-[11px] font-bold hover:border-seetech-amber"
                      >
                        <RotateCw className="h-3 w-3" /> Resend Email
                      </button>
                    </div>
                  ))}
                </div>
              </div>

              {/* Internal Engineering Notes */}
              <div>
                <h4 className="mb-2 font-bold uppercase text-seetech-muted">Ghi chú kỹ thuật nội bộ ({selectedRfq.notes.length})</h4>
                <form onSubmit={handleAddNote} className="mb-2 flex gap-2">
                  <input
                    type="text"
                    value={internalNote}
                    onChange={(e) => setInternalNote(e.target.value)}
                    placeholder="Thêm ghi chú nội bộ (ẩn với khách)..."
                    className="flex-1 rounded border border-seetech-border px-2.5 py-1.5 text-xs"
                  />
                  <button
                    type="submit"
                    disabled={busy || !internalNote.trim()}
                    className="inline-flex items-center gap-1 rounded bg-seetech-header px-3 py-1.5 font-bold text-seetech-amber disabled:opacity-50"
                  >
                    <MessageSquarePlus className="h-3.5 w-3.5" /> Thêm
                  </button>
                </form>
                <ul className="space-y-1">
                  {selectedRfq.notes.map((note) => (
                    <li key={note.id} className="rounded bg-seetech-surface/70 px-2.5 py-1.5 text-[11px] text-seetech-body">
                      {note.note_text}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
