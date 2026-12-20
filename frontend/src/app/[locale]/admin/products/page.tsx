"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  AlertTriangle,
  CheckCircle2,
  FileText,
  Layers,
  RefreshCw,
  Save,
  Search,
} from "lucide-react";
import { useAdminAuth } from "@/components/AdminAuthContext";

interface AdminProductRow {
  id: string;
  model: string;
  sku?: string | null;
  name: string;
  slug: string;
  brand_name: string;
  category_name: string;
  status: string;
  price_vnd?: number | null;
  is_contact_price: boolean;
  stock_status?: string | null;
  is_featured: boolean;
}

interface AdminSpecSource {
  id: string;
  source_page_number?: number | null;
  source_url?: string | null;
  original_source_text: string;
  extracted_value: string;
  extraction_method: string;
}

interface AdminProductSpec {
  id: string;
  group_name: string;
  spec_key: string;
  spec_value: string;
  unit?: string | null;
  verification_status: string;
  conflict_detected: boolean;
  sources: AdminSpecSource[];
}

interface AdminProductDetail {
  id: string;
  model: string;
  sku?: string | null;
  status: string;
  price_vnd?: number | null;
  is_contact_price: boolean;
  stock_status?: string | null;
  is_featured: boolean;
  translations: Record<string, { name: string; slug: string; short_description?: string | null }>;
  specifications: AdminProductSpec[];
}

const PRODUCT_STATUSES = ["DRAFT", "IN_REVIEW", "PUBLISHED", "ARCHIVED", "DISCONTINUED"] as const;

export default function AdminProductsPage() {
  const params = useParams<{ locale: string }>();
  const locale = params?.locale === "en" ? "en" : "vi";
  const { user, loading: authLoading, adminFetch } = useAdminAuth();

  const [products, setProducts] = useState<AdminProductRow[]>([]);
  const [selected, setSelected] = useState<AdminProductDetail | null>(null);
  const [statusFilter, setStatusFilter] = useState("");
  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  // Editable form state for selected product
  const [editStatus, setEditStatus] = useState("PUBLISHED");
  const [editNameVi, setEditNameVi] = useState("");
  const [editNameEn, setEditNameEn] = useState("");
  const [editPriceVnd, setEditPriceVnd] = useState("");
  const [editContactPrice, setEditContactPrice] = useState(true);
  const [editStock, setEditStock] = useState("IN_STOCK");
  const [editFeatured, setEditFeatured] = useState(false);
  const [specDraftValues, setSpecDraftValues] = useState<Record<string, string>>({});

  const loadDetail = useCallback(
    async (productId: string) => {
      try {
        const res = await adminFetch(`/admin/catalog/products/${productId}`);
        if (!res.ok) return;
        const json = await res.json();
        const detail = json?.data as AdminProductDetail;
        setSelected(detail);
        setEditStatus(detail.status);
        setEditNameVi(detail.translations?.vi?.name || "");
        setEditNameEn(detail.translations?.en?.name || "");
        setEditPriceVnd(detail.price_vnd ? String(detail.price_vnd) : "");
        setEditContactPrice(detail.is_contact_price);
        setEditStock(detail.stock_status || "IN_STOCK");
        setEditFeatured(detail.is_featured);
        const vals: Record<string, string> = {};
        for (const sp of detail.specifications || []) {
          vals[sp.id] = sp.spec_value;
        }
        setSpecDraftValues(vals);
      } catch {
        // Ignore transient detail error
      }
    },
    [adminFetch]
  );

  const loadProducts = useCallback(async () => {
    setBusy(true);
    try {
      const sp = new URLSearchParams({ lang: locale, page_size: "100" });
      if (statusFilter) sp.set("status", statusFilter);
      if (query.trim()) sp.set("q", query.trim());
      const res = await adminFetch(`/admin/catalog/products?${sp.toString()}`);
      const json = await res.json().catch(() => null);
      if (!res.ok) {
        setNotice(json?.error?.message || `HTTP ${res.status}: Vui lòng đăng nhập Admin.`);
        return;
      }
      const list = (json?.data || []) as AdminProductRow[];
      setProducts(list);
      setNotice(`Đã tải ${list.length} thiết bị từ PostgreSQL.`);
      if (list.length > 0 && !selected) {
        await loadDetail(list[0].id);
      }
    } catch {
      setNotice("Không kết nối được backend FastAPI.");
    } finally {
      setBusy(false);
    }
  }, [adminFetch, loadDetail, locale, query, selected, statusFilter]);

  useEffect(() => {
    if (!authLoading && user) {
      loadProducts();
    }
  }, [authLoading, loadProducts, user]);

  async function handleSaveProduct(e: React.FormEvent) {
    e.preventDefault();
    if (!selected) return;
    setBusy(true);
    try {
      const parsedPrice = editPriceVnd.trim() ? Number(editPriceVnd.trim()) : null;
      const res = await adminFetch(`/admin/catalog/products/${selected.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json", "X-Requested-With": "XMLHttpRequest" },
        body: JSON.stringify({
          status: editStatus,
          name_vi: editNameVi,
          name_en: editNameEn,
          price_vnd: Number.isFinite(parsedPrice) ? parsedPrice : null,
          is_contact_price: editContactPrice,
          stock_status: editStock,
          is_featured: editFeatured,
        }),
      });
      if (!res.ok) {
        setNotice(`Lưu thất bại (HTTP ${res.status}).`);
        return;
      }
      setNotice(`Đã cập nhật sản phẩm ${selected.model} (${editStatus}).`);
      await loadProducts();
      await loadDetail(selected.id);
    } finally {
      setBusy(false);
    }
  }

  async function handleVerifySpec(specId: string) {
    const val = specDraftValues[specId] || "";
    setBusy(true);
    try {
      const res = await adminFetch(`/admin/catalog/specifications/${specId}/resolve`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Requested-With": "XMLHttpRequest" },
        body: JSON.stringify({
          chosen_spec_value: val,
          verification_status: "VERIFIED",
        }),
      });
      if (res.ok && selected) {
        setNotice("Đã xác thực thông số kỹ thuật (VERIFIED).");
        await loadDetail(selected.id);
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded border border-seetech-border bg-white p-5">
        <div>
          <h2 className="flex items-center gap-2 text-lg font-extrabold text-seetech-ink">
            <Layers className="h-5 w-5 text-seetech-orange" />
            Quản lý Sản phẩm &amp; Kiểm duyệt Thông số
          </h2>
          <p className="text-xs text-seetech-body">
            Chỉnh sửa tên song ngữ VI/EN, trạng thái tồn kho, duyệt đăng (DRAFT → PUBLISHED) và xác thực thông số từ nguồn AI.
          </p>
        </div>
        <button
          type="button"
          disabled={busy}
          onClick={loadProducts}
          className="inline-flex items-center gap-1.5 rounded bg-seetech-amber px-4 py-2 text-xs font-bold text-seetech-header transition hover:bg-seetech-gold disabled:opacity-50"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Tải danh mục
        </button>
      </div>

      {!authLoading && !user && (
        <div className="flex items-center justify-between rounded border border-amber-300 bg-amber-50 p-4 text-xs text-amber-900">
          <span>Vui lòng đăng nhập Admin để chỉnh sửa danh mục sản phẩm và xác thực thông số.</span>
          <Link
            href={`/${locale}/admin/login`}
            className="rounded bg-seetech-header px-3 py-1.5 font-bold text-seetech-amber"
          >
            Đăng nhập Admin
          </Link>
        </div>
      )}

      {notice && (
        <div className="rounded border border-seetech-amber bg-seetech-amber/10 px-4 py-2.5 text-xs font-medium text-seetech-ink">
          {notice}
        </div>
      )}

      {/* Search & Filter */}
      <div className="flex flex-wrap items-center gap-3 rounded border border-seetech-border bg-white p-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-neutral-400" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Tìm theo tên sản phẩm hoặc Model..."
            className="w-full rounded border border-seetech-border py-1.5 pl-8 pr-3 text-xs focus:border-seetech-amber focus:outline-none"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded border border-seetech-border px-3 py-1.5 text-xs font-medium text-seetech-ink"
        >
          <option value="">Tất cả trạng thái</option>
          {PRODUCT_STATUSES.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
        <button
          type="button"
          onClick={loadProducts}
          className="rounded bg-seetech-header px-4 py-1.5 text-xs font-bold text-white hover:bg-neutral-800"
        >
          Lọc
        </button>
      </div>

      {/* Master-Detail */}
      <div className="grid gap-5 lg:grid-cols-12">
        <div className="max-h-[680px] overflow-y-auto rounded border border-seetech-border bg-white lg:col-span-6">
          <table className="w-full border-collapse text-left text-xs">
            <thead className="sticky top-0 bg-seetech-surface">
              <tr className="border-b border-seetech-border text-[11px] uppercase text-seetech-muted">
                <th className="p-3">Sản phẩm / Model</th>
                <th className="p-3">Hãng / Danh mục</th>
                <th className="p-3">Trạng thái</th>
              </tr>
            </thead>
            <tbody>
              {products.length === 0 ? (
                <tr>
                  <td colSpan={3} className="p-6 text-center text-seetech-muted">
                    Chưa có dữ liệu sản phẩm.
                  </td>
                </tr>
              ) : (
                products.map((p) => (
                  <tr
                    key={p.id}
                    onClick={() => loadDetail(p.id)}
                    className={`cursor-pointer border-b border-seetech-border/60 transition ${
                      selected?.id === p.id ? "bg-seetech-amber/10" : "hover:bg-seetech-surface/60"
                    }`}
                  >
                    <td className="p-3">
                      <div className="font-bold text-seetech-ink">{p.name}</div>
                      <div className="text-[11px] text-seetech-muted">Model: {p.model}</div>
                    </td>
                    <td className="p-3 text-[11px] text-seetech-body">
                      <div>{p.brand_name}</div>
                      <div className="text-seetech-muted">{p.category_name}</div>
                    </td>
                    <td className="p-3">
                      <span
                        className={`rounded px-2 py-0.5 text-[10px] font-bold ${
                          p.status === "PUBLISHED"
                            ? "bg-emerald-100 text-emerald-800"
                            : "bg-amber-100 text-amber-800"
                        }`}
                      >
                        {p.status}
                      </span>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Product Detail & Specs Editor */}
        <div className="rounded border border-seetech-border bg-white p-5 lg:col-span-6">
          {!selected ? (
            <div className="py-12 text-center text-xs text-seetech-muted">
              Chọn 1 sản phẩm bên trái để chỉnh sửa thông tin và kiểm duyệt thông số kỹ thuật.
            </div>
          ) : (
            <div className="space-y-5 text-xs">
              <form onSubmit={handleSaveProduct} className="space-y-3 border-b border-seetech-border pb-4">
                <div className="flex items-center justify-between">
                  <h3 className="text-base font-extrabold text-seetech-ink">{selected.model}</h3>
                  <button
                    type="submit"
                    disabled={busy}
                    className="inline-flex items-center gap-1.5 rounded bg-emerald-600 px-3.5 py-1.5 font-bold text-white hover:bg-emerald-700"
                  >
                    <Save className="h-3.5 w-3.5" /> Lưu thay đổi
                  </button>
                </div>

                <div className="grid gap-3 md:grid-cols-2">
                  <div>
                    <label className="mb-1 block font-bold text-seetech-muted">Tên Tiếng Việt</label>
                    <input
                      type="text"
                      value={editNameVi}
                      onChange={(e) => setEditNameVi(e.target.value)}
                      className="w-full rounded border border-seetech-border px-2.5 py-1.5 text-xs"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block font-bold text-seetech-muted">Tên Tiếng Anh</label>
                    <input
                      type="text"
                      value={editNameEn}
                      onChange={(e) => setEditNameEn(e.target.value)}
                      className="w-full rounded border border-seetech-border px-2.5 py-1.5 text-xs"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block font-bold text-seetech-muted">Trạng thái phát hành</label>
                    <select
                      value={editStatus}
                      onChange={(e) => setEditStatus(e.target.value)}
                      className="w-full rounded border border-seetech-border px-2.5 py-1.5 text-xs font-semibold"
                    >
                      {PRODUCT_STATUSES.map((s) => (
                        <option key={s} value={s}>
                          {s}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block font-bold text-seetech-muted">Tồn kho</label>
                    <select
                      value={editStock}
                      onChange={(e) => setEditStock(e.target.value)}
                      className="w-full rounded border border-seetech-border px-2.5 py-1.5 text-xs font-semibold"
                    >
                      <option value="IN_STOCK">IN_STOCK (Còn hàng)</option>
                      <option value="OUT_OF_STOCK">OUT_OF_STOCK (Hết hàng)</option>
                      <option value="ORDER_LEADTIME">ORDER_LEADTIME (Đặt hàng)</option>
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block font-bold text-seetech-muted">Giá niêm yết (VND)</label>
                    <input
                      type="number"
                      value={editPriceVnd}
                      onChange={(e) => setEditPriceVnd(e.target.value)}
                      placeholder="Để trống nếu Giá liên hệ"
                      className="w-full rounded border border-seetech-border px-2.5 py-1.5 text-xs"
                    />
                  </div>
                  <div className="flex flex-col justify-end gap-1.5">
                    <label className="inline-flex items-center gap-2 font-semibold text-seetech-ink">
                      <input
                        type="checkbox"
                        checked={editContactPrice}
                        onChange={(e) => setEditContactPrice(e.target.checked)}
                      />
                      Hiển thị &ldquo;Giá liên hệ&rdquo; (B2B Quote)
                    </label>
                    <label className="inline-flex items-center gap-2 font-semibold text-seetech-ink">
                      <input
                        type="checkbox"
                        checked={editFeatured}
                        onChange={(e) => setEditFeatured(e.target.checked)}
                      />
                      Sản phẩm Tiêu biểu (Trang chủ)
                    </label>
                  </div>
                </div>
              </form>

              {/* Specifications & Provenance Verification */}
              <div>
                <h4 className="mb-2 font-bold uppercase text-seetech-muted">
                  Thông số kỹ thuật &amp; Kiểm duyệt nguồn ({selected.specifications.length})
                </h4>
                {selected.specifications.length === 0 ? (
                  <p className="py-4 text-seetech-muted">Chưa có dòng thông số nào.</p>
                ) : (
                  <div className="max-h-72 space-y-2 overflow-y-auto pr-1">
                    {selected.specifications.map((sp) => (
                      <div key={sp.id} className="rounded border border-seetech-border p-2.5">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-bold text-seetech-ink">
                            [{sp.group_name}] {sp.spec_key}
                          </span>
                          {sp.conflict_detected ? (
                            <span className="inline-flex items-center gap-1 rounded bg-red-100 px-2 py-0.5 text-[10px] font-bold text-red-700">
                              <AlertTriangle className="h-3 w-3" /> CONFLICT
                            </span>
                          ) : (
                            <span className="rounded bg-seetech-surface px-2 py-0.5 text-[10px] font-bold text-seetech-ink">
                              {sp.verification_status}
                            </span>
                          )}
                        </div>
                        <div className="mt-1.5 flex gap-2">
                          <input
                            type="text"
                            value={specDraftValues[sp.id] ?? sp.spec_value}
                            onChange={(e) =>
                              setSpecDraftValues((prev) => ({ ...prev, [sp.id]: e.target.value }))
                            }
                            className="flex-1 rounded border border-seetech-border px-2 py-1 text-xs"
                          />
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => handleVerifySpec(sp.id)}
                            className="inline-flex items-center gap-1 rounded bg-seetech-amber px-2.5 py-1 text-[11px] font-bold text-seetech-header hover:bg-seetech-gold"
                          >
                            <CheckCircle2 className="h-3 w-3" /> Verify
                          </button>
                        </div>
                        {sp.sources.length > 0 && (
                          <div className="mt-1.5 space-y-1 text-[11px] text-seetech-muted">
                            {sp.sources.map((src) => (
                              <div key={src.id} className="flex items-start gap-1">
                                <FileText className="mt-0.5 h-3 w-3 shrink-0 text-seetech-orange" />
                                <span>
                                  {src.source_page_number ? `[p.${src.source_page_number}] ` : ""}
                                  {src.original_source_text.slice(0, 140)}
                                </span>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
