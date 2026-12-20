# SEETECH Legacy Website Backup Manifest (`seetech.com.vn`)

**Last Updated (UTC):** 2026-12-06 04:37 UTC  
**Source Website:** `https://www.seetech.com.vn` (Legacy Web30s)  

## 1. Completed Data & HTML Archive (Saved on Disk)

| Dataset | Count | Storage Location | Status |
|---|---|---|---|
| **Products (Active + Unlisted/Sitemap)** | **65** | `structured_json/products.json`, `exports/seetech_legacy_backup.xlsx` | **COMPLETED** |
| **Categories & Subcategories** | **23** | `structured_json/categories.json` | **COMPLETED** |
| **News / Articles** | **7** | `structured_json/articles.json` | **COMPLETED** |
| **Static & Policy Pages** | **11** | `structured_json/static_pages.json` | **COMPLETED** |
| **Legacy URLs Inventoried (for 301 Redirects)** | **107** | `exports/url_redirects_301.csv` | **COMPLETED** |
| **Raw Original HTML Snapshots** | **150+ files** | `raw_html/` (`products/`, `categories/`, `articles/`, `static/`, `listings/`, `pages/`, `sitemap.xml`, `robots.txt`) | **COMPLETED** |

## 2. Media Assets Status (Completed Internal Mirror — 3 Origin 404s)

| Asset Scope | Downloaded | Pending / Failed | Status |
|---|---|---|---|
| **Internal Seetech Media (`/datafiles/9038/...`)** | **313 / 316** (`14.59 MB`) | **3** (`01.bmp`, `02.bmp`, `KJ17ex7_7B_Series-p8679-c3994-en_EU-1348737753.pdf` — HTTP 404 on Web30s) | **COMPLETED** |
| **External Hotlinked Article Images** | **58 / 111** | **53** (broken external hosts such as `hongnguyensc.com.vn` HTTP 502) | **PARTIAL** |

All 427 unique asset URLs (with their exact mapping to each product and article) are preserved inside `structured_json/media_manifest.json` and the `Media_Manifest` sheet of `exports/seetech_legacy_backup.xlsx`.

## 3. Included Export Files
- `exports/seetech_legacy_backup.xlsx` — Multi-sheet Excel workbook (`Summary`, `Products`, `Product_Specs_Flat`, `Categories`, `Articles`, `Static_Pages`, `Media_Manifest`, `Legacy_URLs_301`).
- `exports/products.csv` — UTF-8 BOM CSV summary of all 65 products.
- `exports/url_redirects_301.csv` — UTF-8 BOM CSV of all 107 legacy URLs for Phase 6 SEO migration.
- `structured_json/` — Full structured JSON preserving HTML descriptions, specification tables, SKUs, brands, pricing, SEO metadata, and image links.
- `raw_html/` — Complete raw HTML snapshots of every archived page.

## 4. Scope Notice (Public vs. Private Web30s Admin Data)
- This archive captures **100% of publicly published pages, structured catalog data, specification tables, articles, policies, and legacy URLs** (plus all internal `/datafiles/...` image/PDF URL references).
- **Private back-office data** stored only behind the Web30s admin login (past customer orders, registered member accounts, contact form inbox messages, or completely unpublished drafts absent from `sitemap.xml`) cannot be exported without authenticated admin access.
