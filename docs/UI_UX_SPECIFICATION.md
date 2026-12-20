# SEETECH Digital Platform — UI/UX Design Specification (Option 1: Brand Continuity & Modern Upgrade)

**Document Version:** 2.4.1 (Approved Option 1 Design System)  
**Date:** December 2026  
**Status:** Authoritative UI/UX Specification (Based on live audit of `https://www.seetech.com.vn/`)  

---

## 1. Strategic Design Direction (Approved Option 1)

Following the live browser audit of `https://www.seetech.com.vn/` and owner approval of **Option 1**, the new SEETECH Digital Platform preserves the company's instantly recognizable **industrial dark charcoal + amber-gold + clean white showroom** brand identity while fixing all legacy Web30s layout issues, responsive defects, and B2B RFQ conversion bottlenecks.

### What Is Preserved
- **Brand Color Palette (Exact Hex Continuity):**
  - Top Utility Bar: `#2B2B2B`
  - Main Header Background: `#151515`
  - Navigation Bar & Upper Footer: `#262321`
  - Bottom Copyright Bar: `#1E1B1A`
  - Primary Accent (Amber-Gold): `#FFAA00` / `#F4A137` (CTAs, search button, active borders, badges, section highlights)
  - Secondary Accent (Orange-Red): `#FF5C00` (price highlights, `"Liên hệ báo giá"`, action links)
  - Content Canvas: `#FFFFFF` with `#EFEFEF` section headers and `#EAEAEA` card borders
  - Body Text: `#474747`, Headings: `#1C1C1C`, Muted / Old Price: `#B3B3B3`
- **Navigation & Category Familiarity:**
  - Hotline (`0937 668 993 – 0938 637 063`) and Email (`support@seetech.com.vn`) prominently displayed in top utility bar.
  - 7 core top-level items: `TRANG CHỦ`, `GIỚI THIỆU`, `SẢN PHẨM`, `TIN TỨC`, `DỊCH VỤ`, `TUYỂN DỤNG`, `LIÊN HỆ`.
  - Complete Seetech product taxonomy (`Livestream`, `Chân Camera` [`Gizomos`, `Libec`], `HIFI AUDIO - SOTM`, `Lumantek` [`HD encoder/Stream Analyzer`, `Converters`, `Distributor`, `Video Switcher`], `Ống Kính Chuyên Nghiệp`, `Máy Quay Phim`, `Thiết Bị Lưu Trữ` [`Ổ Cứng`, `Thẻ Nhớ`], `Màn hình - Monitor`, `Cables & Connectors`, `Phần Mềm`, plus `Insta360`).
  - Official Distributor positioning strip (`Insta360`, `Lumantek`, `Libec`, expandable to `Sony`, `Canon`, `Lilliput`).

### Key Upgrades Over Legacy Web30s
1. **Modern Vietnamese-Friendly Typography:** Replace `Arial` with `Plus Jakarta Sans` + `Inter` (loaded via `next/font/google`), ensuring crisp Vietnamese diacritics and clean tabular specification numbers.
2. **Bilingual Routing & Locale Accuracy:** Clean `/vi` and `/en` App Router prefixes, language switcher in top bar, and accurate `<html lang="vi">` / `<html lang="en">`.
3. **Corrected Product Card Hierarchy:**
   - Top: `1:1` high-res product image (with category/brand badge + discount pill if applicable)
   - Middle: Brand label + product title + SKU
   - Bottom: VND Price (or clean `"Liên hệ báo giá"` badge) + direct **`Thêm vào Báo giá (RFQ)`** quick action button.
4. **Full-Width Product Detail Pages:** Remove the cramped left category sidebar on product detail pages to provide a spacious 2-column gallery + summary layout, followed by tabbed `Tổng quan`, `Thông số kỹ thuật` (with verified source badges), `Tài liệu Datasheet`, and `Sản phẩm liên quan`.
5. **Zero Broken/Empty Blocks:** Eliminate the empty testimonial box, blank 4th distributor card, empty Fanpage widget, missing footer MST/copyright, low-contrast footer email (`#FFFFFF` / `#FFAA00` instead of dark red on charcoal), broken `/libec-gimbal` banner URL, and misspelled `"Conectors"` / `"Thế loại"` strings.
6. **B2B Quotation Basket Drawer:** Persistent floating/header RFQ counter (`0` items) opening a slide-over quotation basket on any page.
