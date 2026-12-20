"use client";

import Link from "next/link";
import { Locale } from "@/lib/i18n";
import { ShowroomProduct } from "@/lib/catalog";
import { useRfq } from "./RfqContext";

function formatVnd(amount: number): string {
  return `${new Intl.NumberFormat("vi-VN").format(amount)} đ`;
}

export function ProductCard({ item, locale }: { item: ShowroomProduct; locale: Locale }) {
  const { addItem } = useRfq();
  const isVi = locale === "vi";

  return (
    <div className="flex flex-col justify-between rounded border border-seetech-border bg-white p-4 transition hover:border-seetech-amber hover:shadow-sm">
      <div>
        <Link
          href={`/${locale}/products/${item.slug}`}
          className="flex aspect-square items-center justify-center overflow-hidden rounded border border-seetech-border/50 bg-white p-3 text-center text-xs font-semibold text-neutral-500 transition hover:bg-seetech-surface/50"
        >
          {item.primaryImageUrl ? (
            <img
              src={item.primaryImageUrl}
              alt={item.title}
              loading="lazy"
              className="h-full w-full object-contain transition duration-300 hover:scale-105"
            />
          ) : (
            <span>
              {item.brand}
              {item.sku ? ` • ${item.sku}` : ""}
            </span>
          )}
        </Link>
        <div className="mt-3 flex items-center justify-between text-[11px] font-bold uppercase tracking-wider text-seetech-orange">
          <span>{item.brand}</span>
          {item.specsCount > 0 && (
            <span className="rounded bg-seetech-surface px-1.5 py-0.5 text-[10px] text-seetech-body">
              {item.specsCount} {isVi ? "bảng thông số" : "spec tables"}
            </span>
          )}
        </div>
        <Link href={`/${locale}/products/${item.slug}`}>
          <h3 className="mt-1 line-clamp-2 text-sm font-bold text-seetech-ink transition hover:text-seetech-orange">
            {item.title}
          </h3>
        </Link>
      </div>

      <div className="mt-4 border-t border-seetech-border pt-3">
        <div className="flex items-baseline gap-2">
          <span className="text-sm font-extrabold text-seetech-orange">
            {item.priceVnd ? formatVnd(item.priceVnd) : isVi ? "Liên hệ báo giá" : "Request Quote"}
          </span>
          {item.oldPriceVnd && (
            <span className="text-xs text-seetech-muted line-through">{formatVnd(item.oldPriceVnd)}</span>
          )}
        </div>
        <button
          type="button"
          onClick={() =>
            addItem({
              slug: item.slug,
              productName: item.title,
              model: item.sku || item.slug,
              brand: item.brand,
            })
          }
          className="mt-2.5 w-full rounded border border-seetech-gold bg-white px-3 py-1.5 text-xs font-bold text-seetech-ink transition hover:bg-seetech-amber"
        >
          {isVi ? "+ Thêm vào Báo giá (RFQ)" : "+ Add to RFQ"}
        </button>
      </div>
    </div>
  );
}
