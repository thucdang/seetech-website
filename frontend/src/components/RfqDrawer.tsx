"use client";

import { useState } from "react";
import { CheckCircle2, Minus, Plus, Send, ShoppingBag, Trash2, X } from "lucide-react";
import { Locale } from "@/lib/i18n";
import { useRfq } from "./RfqContext";

export function RfqDrawer({ locale }: { locale: Locale }) {
  const { items, isOpen, closeDrawer, updateQuantity, updateItemNote, removeItem, clearBasket } = useRfq();
  const [companyName, setCompanyName] = useState("");
  const [contactPerson, setContactPerson] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [address, setAddress] = useState("");
  const [customerNotes, setCustomerNotes] = useState("");
  const [websiteHp, setWebsiteHp] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [receipt, setReceipt] = useState<{ rfqNumber: string; message: string; isOfflinePreview?: boolean } | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  if (!isOpen) return null;

  const isVi = locale === "vi";
  const apiBase = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8001/api/v1";

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (items.length === 0) return;
    setSubmitting(true);
    setErrorMsg(null);

    const payload = {
      company_name: companyName,
      contact_person: contactPerson,
      email,
      phone,
      country: "Vietnam",
      address: address || null,
      customer_notes: customerNotes || null,
      website_hp: websiteHp,
      items: items.map((i) => ({
        product_name: i.productName,
        model: i.model,
        quantity: i.quantity,
        customer_notes: i.customerNotes || null,
      })),
    };

    try {
      const res = await fetch(`${apiBase}/public/rfq`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const json = await res.json();
      if (!res.ok) {
        setErrorMsg(json?.error?.message || (isVi ? "Vui lòng kiểm tra lại thông tin." : "Validation error."));
        setSubmitting(false);
        return;
      }
      setReceipt({ rfqNumber: json.data.rfq_number, message: json.data.message });
      clearBasket();
    } catch {
      setErrorMsg(
        isVi
          ? "Chưa kết nối được Backend PostgreSQL (cần bật Docker qua scripts/setup_local.ps1 để lưu RFQ vào DB)."
          : "Backend PostgreSQL is not running yet (start Docker via scripts/setup_local.ps1)."
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/50 backdrop-blur-xs">
      <div className="flex h-full w-full max-w-lg flex-col bg-white shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between bg-seetech-header px-5 py-4 text-white">
          <div className="flex items-center gap-2.5">
            <ShoppingBag className="h-5 w-5 text-seetech-amber" />
            <h2 className="text-base font-extrabold uppercase tracking-wide">
              {isVi ? "Giỏ Yêu Cầu Báo Giá (RFQ)" : "Request for Quotation Basket"}
            </h2>
          </div>
          <button
            type="button"
            onClick={() => {
              setReceipt(null);
              closeDrawer();
            }}
            aria-label="Close RFQ Drawer"
            className="rounded p-1 text-neutral-300 hover:bg-neutral-800 hover:text-white"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-5">
          {receipt ? (
            <div className="rounded border border-green-300 bg-green-50 p-6 text-center">
              <CheckCircle2 className="mx-auto h-10 w-10 text-green-600" />
              <div className="mt-3 text-lg font-extrabold text-seetech-ink">{receipt.rfqNumber}</div>
              <p className="mt-2 text-sm text-seetech-body">{receipt.message}</p>
              <button
                type="button"
                onClick={() => {
                  setReceipt(null);
                  closeDrawer();
                }}
                className="mt-5 rounded bg-seetech-amber px-5 py-2 text-xs font-bold text-seetech-header"
              >
                {isVi ? "Tiếp tục xem thiết bị" : "Continue Browsing"}
              </button>
            </div>
          ) : items.length === 0 ? (
            <div className="py-12 text-center text-sm text-neutral-500">
              {isVi
                ? "Giỏ báo giá đang trống. Hãy chọn thiết bị cần báo giá dự án từ danh mục sản phẩm."
                : "Your quotation basket is empty. Add equipment from the catalog."}
            </div>
          ) : (
            <div className="space-y-5">
              {/* Items List */}
              <div className="space-y-3">
                {items.map((item) => (
                  <div key={item.slug} className="rounded border border-seetech-border p-3">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="text-[11px] font-bold uppercase text-seetech-orange">
                          {item.brand} • {item.model}
                        </div>
                        <div className="text-sm font-bold text-seetech-ink">{item.productName}</div>
                      </div>
                      <button
                        type="button"
                        onClick={() => removeItem(item.slug)}
                        className="text-neutral-400 hover:text-red-600"
                        aria-label="Remove item"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>

                    <div className="mt-3 flex items-center justify-between gap-3">
                      <div className="inline-flex items-center rounded border border-seetech-border">
                        <button
                          type="button"
                          onClick={() => updateQuantity(item.slug, item.quantity - 1)}
                          className="px-2 py-1 hover:bg-seetech-surface"
                        >
                          <Minus className="h-3.5 w-3.5" />
                        </button>
                        <span className="px-3 text-xs font-bold">{item.quantity}</span>
                        <button
                          type="button"
                          onClick={() => updateQuantity(item.slug, item.quantity + 1)}
                          className="px-2 py-1 hover:bg-seetech-surface"
                        >
                          <Plus className="h-3.5 w-3.5" />
                        </button>
                      </div>
                      <input
                        type="text"
                        value={item.customerNotes}
                        onChange={(e) => updateItemNote(item.slug, e.target.value)}
                        placeholder={isVi ? "Ghi chú cấu hình / phụ kiện..." : "Config or accessory notes..."}
                        className="w-full rounded border border-seetech-border px-2.5 py-1 text-xs focus:border-seetech-amber focus:outline-none"
                      />
                    </div>
                  </div>
                ))}
              </div>

              {/* Submission Form */}
              <form onSubmit={handleSubmit} className="space-y-3 border-t border-seetech-border pt-4">
                <h3 className="text-sm font-extrabold uppercase text-seetech-ink">
                  {isVi ? "Thông tin nhận Báo giá" : "Contact & Project Details"}
                </h3>

                {errorMsg && (
                  <div className="rounded border border-red-300 bg-red-50 px-3 py-2 text-xs text-red-700">
                    {errorMsg}
                  </div>
                )}

                {/* Silent Honeypot */}
                <input
                  type="text"
                  name="website_hp"
                  value={websiteHp}
                  onChange={(e) => setWebsiteHp(e.target.value)}
                  tabIndex={-1}
                  autoComplete="off"
                  className="hidden"
                  aria-hidden="true"
                />

                <input
                  required
                  type="text"
                  value={companyName}
                  onChange={(e) => setCompanyName(e.target.value)}
                  placeholder={isVi ? "Tên công ty / Đài truyền hình *" : "Company / Organization Name *"}
                  className="w-full rounded border border-seetech-border px-3 py-2 text-sm focus:border-seetech-amber focus:outline-none"
                />
                <div className="grid gap-3 sm:grid-cols-2">
                  <input
                    required
                    type="text"
                    value={contactPerson}
                    onChange={(e) => setContactPerson(e.target.value)}
                    placeholder={isVi ? "Người liên hệ *" : "Contact Person *"}
                    className="w-full rounded border border-seetech-border px-3 py-2 text-sm focus:border-seetech-amber focus:outline-none"
                  />
                  <input
                    required
                    type="tel"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    placeholder={isVi ? "Số điện thoại *" : "Phone Number *"}
                    className="w-full rounded border border-seetech-border px-3 py-2 text-sm focus:border-seetech-amber focus:outline-none"
                  />
                </div>
                <input
                  required
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="Email *"
                  className="w-full rounded border border-seetech-border px-3 py-2 text-sm focus:border-seetech-amber focus:outline-none"
                />
                <input
                  type="text"
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  placeholder={isVi ? "Địa chỉ giao hàng / lắp đặt" : "Delivery / Project Address"}
                  className="w-full rounded border border-seetech-border px-3 py-2 text-sm focus:border-seetech-amber focus:outline-none"
                />
                <textarea
                  rows={3}
                  value={customerNotes}
                  onChange={(e) => setCustomerNotes(e.target.value)}
                  placeholder={
                    isVi
                      ? "Mô tả nhu cầu dự án, thời gian cần hàng hoặc yêu cầu kỹ thuật..."
                      : "Project scope, timeline, or technical notes..."
                  }
                  className="w-full rounded border border-seetech-border px-3 py-2 text-sm focus:border-seetech-amber focus:outline-none"
                />

                <button
                  type="submit"
                  disabled={submitting}
                  className="flex w-full items-center justify-center gap-2 rounded bg-seetech-amber px-4 py-3 text-sm font-extrabold uppercase text-seetech-header transition hover:bg-seetech-gold disabled:opacity-50"
                >
                  <Send className="h-4 w-4" />
                  {submitting
                    ? isVi
                      ? "Đang gửi..."
                      : "Submitting..."
                    : isVi
                      ? "Gửi Yêu Cầu Báo Giá"
                      : "Submit Quotation Request"}
                </button>
              </form>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
