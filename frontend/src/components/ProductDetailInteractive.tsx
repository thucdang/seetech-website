"use client";

import { useState } from "react";
import { CheckCircle2, FileDown, Minus, Plus, ShieldCheck, ShoppingBag } from "lucide-react";
import { ProductDetailData } from "@/lib/catalog";
import { Locale } from "@/lib/i18n";
import { useRfq } from "./RfqContext";

function formatVnd(amount: number): string {
  return `${new Intl.NumberFormat("vi-VN").format(amount)} đ`;
}

export function ProductDetailInteractive({
  product,
  locale,
}: {
  product: ProductDetailData;
  locale: Locale;
}) {
  const isVi = locale === "vi";
  const { addItem, openDrawer } = useRfq();
  const [qty, setQty] = useState(1);
  const [activeTab, setActiveTab] = useState<"specs" | "desc" | "docs">(
    product.specTables.length > 0 ? "specs" : "desc"
  );
  const [selectedImageIdx, setSelectedImageIdx] = useState(0);

  const highlightLines = product.shortHighlights
    ? product.shortHighlights.split("|").map((s) => s.trim()).filter(Boolean)
    : [];

  return (
    <div className="space-y-10">
      {/* Top 2-Column Product Hero (Full-Width Option 1, no cramped sidebar) */}
      <div className="grid gap-8 rounded border border-seetech-border bg-white p-6 lg:grid-cols-12">
        {/* Left Gallery */}
        <div className="lg:col-span-5">
          <div className="flex aspect-square items-center justify-center overflow-hidden rounded border border-seetech-border bg-white p-4 text-center">
            {product.galleryImages[selectedImageIdx] ? (
              <img
                src={product.galleryImages[selectedImageIdx]}
                alt={`${product.title} - #${selectedImageIdx + 1}`}
                className="h-full w-full object-contain"
              />
            ) : (
              <div>
                <div className="text-xs font-bold uppercase tracking-widest text-seetech-orange">{product.brand}</div>
                <div className="mt-2 text-lg font-extrabold text-seetech-ink">{product.sku}</div>
              </div>
            )}
          </div>

          {product.galleryImages.length > 1 && (
            <div className="mt-3 flex flex-wrap gap-2">
              {product.galleryImages.slice(0, 6).map((url, idx) => (
                <button
                  key={url}
                  type="button"
                  onClick={() => setSelectedImageIdx(idx)}
                  aria-label={`Image #${idx + 1}`}
                  className={`h-16 w-16 overflow-hidden rounded border bg-white p-1 transition ${
                    selectedImageIdx === idx
                      ? "border-2 border-seetech-amber"
                      : "border-seetech-border hover:border-seetech-amber"
                  }`}
                >
                  <img
                    src={url}
                    alt={`${product.title} thumb #${idx + 1}`}
                    className="h-full w-full object-contain"
                  />
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Right Product Dossier & RFQ CTA */}
        <div className="flex flex-col justify-between lg:col-span-7">
          <div>
            <div className="flex flex-wrap items-center gap-2 text-xs font-bold uppercase">
              <span className="rounded bg-seetech-nav px-2.5 py-1 text-seetech-amber">{product.brand}</span>
              <span className="rounded bg-seetech-surface px-2.5 py-1 text-seetech-body">
                {isVi ? "Mã SP" : "Model"}: {product.sku}
              </span>
              {product.stockStatus && (
                <span className="rounded bg-emerald-50 px-2.5 py-1 text-emerald-700">{product.stockStatus}</span>
              )}
            </div>

            <h1 className="mt-3 text-2xl font-extrabold leading-snug text-seetech-ink md:text-3xl">
              {product.title}
            </h1>

            {/* Pricing or B2B Quote */}
            <div className="mt-4 rounded border border-seetech-border bg-seetech-surface/60 p-4">
              {product.priceVnd ? (
                <div className="flex flex-wrap items-baseline gap-3">
                  <span className="text-2xl font-extrabold text-seetech-orange">
                    {formatVnd(product.priceVnd)}
                  </span>
                  {product.oldPriceVnd && (
                    <span className="text-sm text-seetech-muted line-through">
                      {formatVnd(product.oldPriceVnd)}
                    </span>
                  )}
                </div>
              ) : (
                <div>
                  <span className="text-xl font-extrabold text-seetech-orange">
                    {isVi ? "Liên hệ Báo giá Dự án B2B" : "Contact for B2B Project Quote"}
                  </span>
                  <p className="mt-1 text-xs text-seetech-body">
                    {isVi
                      ? "Hỗ trợ tư vấn kỹ thuật hệ thống và chiết khấu dự án cho đài truyền hình, đơn vị sản xuất."
                      : "Engineering consultation and project pricing available for broadcasters and system integrators."}
                  </p>
                </div>
              )}
            </div>

            {/* Highlights */}
            {highlightLines.length > 0 && (
              <ul className="mt-4 space-y-1.5 text-sm text-seetech-body">
                {highlightLines.map((line, i) => (
                  <li key={i} className="flex items-start gap-2">
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-seetech-amber" />
                    <span>{line}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>

          {/* Quantity + Primary RFQ Conversion Actions (Fixes legacy missing RFQ CTA!) */}
          <div className="mt-6 flex flex-wrap items-center gap-3 border-t border-seetech-border pt-5">
            <div className="inline-flex items-center rounded border border-seetech-border bg-white">
              <button
                type="button"
                onClick={() => setQty((q) => Math.max(1, q - 1))}
                className="px-3 py-2.5 hover:bg-seetech-surface"
                aria-label="Decrease quantity"
              >
                <Minus className="h-4 w-4" />
              </button>
              <span className="px-4 text-sm font-bold">{qty}</span>
              <button
                type="button"
                onClick={() => setQty((q) => q + 1)}
                className="px-3 py-2.5 hover:bg-seetech-surface"
                aria-label="Increase quantity"
              >
                <Plus className="h-4 w-4" />
              </button>
            </div>

            <button
              type="button"
              onClick={() =>
                addItem(
                  {
                    slug: product.slug,
                    productName: product.title,
                    model: product.sku,
                    brand: product.brand,
                  },
                  qty
                )
              }
              className="inline-flex flex-1 items-center justify-center gap-2 rounded bg-seetech-amber px-5 py-3 text-sm font-extrabold uppercase text-seetech-header transition hover:bg-seetech-gold"
            >
              <ShoppingBag className="h-4 w-4" />
              {isVi ? "Thêm vào Giỏ Báo Giá (RFQ)" : "Add to Quotation Basket"}
            </button>

            <button
              type="button"
              onClick={openDrawer}
              className="rounded border border-seetech-orange px-4 py-3 text-xs font-bold uppercase text-seetech-orange transition hover:bg-seetech-orange hover:text-white"
            >
              {isVi ? "Mở Giỏ RFQ" : "Open Basket"}
            </button>
          </div>
        </div>
      </div>

      {/* Bottom Tabbed Specification & Documentation Block */}
      <div className="rounded border border-seetech-border bg-white">
        <div className="flex flex-wrap border-b border-seetech-border bg-seetech-surface">
          <button
            type="button"
            onClick={() => setActiveTab("specs")}
            className={`px-6 py-3.5 text-sm font-extrabold uppercase transition ${
              activeTab === "specs"
                ? "border-b-2 border-seetech-amber bg-white text-seetech-ink"
                : "text-seetech-body hover:text-seetech-orange"
            }`}
          >
            {isVi
              ? `Thông số kỹ thuật (${product.specTables.length})`
              : `Technical Specifications (${product.specTables.length})`}
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("desc")}
            className={`px-6 py-3.5 text-sm font-extrabold uppercase transition ${
              activeTab === "desc"
                ? "border-b-2 border-seetech-amber bg-white text-seetech-ink"
                : "text-seetech-body hover:text-seetech-orange"
            }`}
          >
            {isVi ? "Mô tả chi tiết" : "Detailed Overview"}
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("docs")}
            className={`px-6 py-3.5 text-sm font-extrabold uppercase transition ${
              activeTab === "docs"
                ? "border-b-2 border-seetech-amber bg-white text-seetech-ink"
                : "text-seetech-body hover:text-seetech-orange"
            }`}
          >
            {isVi
              ? `Tài liệu Datasheet (${product.pdfDocuments.length})`
              : `Datasheets & Manuals (${product.pdfDocuments.length})`}
          </button>
        </div>

        <div className="p-6">
          {activeTab === "specs" && (
            <div className="space-y-6">
              <div className="inline-flex items-center gap-2 rounded bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-800">
                <ShieldCheck className="h-4 w-4" />
                {isVi
                  ? "Thông số kỹ thuật được đối chiếu từ tài liệu gốc của hãng / Seetech"
                  : "Specifications verified against manufacturer / Seetech records"}
              </div>

              {product.specTables.length === 0 ? (
                <p className="text-sm text-neutral-500">
                  {isVi
                    ? "Chưa có bảng thông số dạng lưới; vui lòng xem mục Mô tả chi tiết hoặc liên hệ kỹ sư Seetech."
                    : "See Detailed Overview tab or contact Seetech engineering for full datasheet specs."}
                </p>
              ) : (
                product.specTables.map((tbl, tIdx) => (
                  <div key={tIdx} className="overflow-x-auto rounded border border-seetech-border">
                    <table className="w-full border-collapse text-left text-sm">
                      <tbody>
                        {tbl.map((row, rIdx) => (
                          <tr key={rIdx} className={rIdx % 2 === 0 ? "bg-seetech-surface/40" : "bg-white"}>
                            {row.map((cell, cIdx) => (
                              <td
                                key={cIdx}
                                className={`border-b border-seetech-border px-4 py-2.5 ${
                                  cIdx === 0 ? "w-1/3 font-semibold text-seetech-ink" : "text-seetech-body"
                                }`}
                              >
                                {cell}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ))
              )}
            </div>
          )}

          {activeTab === "desc" && (
            <div className="prose max-w-none text-sm leading-relaxed text-seetech-body">
              {product.descriptionHtml ? (
                <div dangerouslySetInnerHTML={{ __html: product.descriptionHtml }} />
              ) : (
                <p>{isVi ? "Chưa có mô tả chi tiết bổ sung." : "No additional description available."}</p>
              )}
            </div>
          )}

          {activeTab === "docs" && (
            <div>
              {product.pdfDocuments.length === 0 ? (
                <p className="text-sm text-neutral-500">
                  {isVi
                    ? "Chưa có file PDF đính kèm. Vui lòng gửi yêu cầu báo giá để nhận tài liệu kỹ thuật từ hãng."
                    : "No PDF attached yet. Submit an RFQ to request manufacturer datasheet."}
                </p>
              ) : (
                <ul className="space-y-3">
                  {product.pdfDocuments.map((doc) => (
                    <li
                      key={doc.legacy_url}
                      className="flex items-center justify-between rounded border border-seetech-border p-4"
                    >
                      <div>
                        <div className="text-xs font-bold uppercase text-seetech-orange">{doc.document_type}</div>
                        <div className="text-sm font-bold text-seetech-ink">
                          {isVi ? doc.title_vi : doc.title_en}
                        </div>
                      </div>
                      <a
                        href={doc.legacy_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1.5 rounded bg-seetech-nav px-3.5 py-2 text-xs font-bold text-white hover:bg-seetech-amber hover:text-seetech-header"
                      >
                        <FileDown className="h-4 w-4" />
                        PDF
                      </a>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
