import json
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.catalog import (
    Brand,
    BrandTranslation,
    Category,
    CategoryTranslation,
    ExtractionMethod,
    MediaFile,
    Product,
    ProductCategory,
    ProductDocument,
    ProductImage,
    ProductSpecification,
    ProductSpecificationSource,
    ProductStatus,
    ProductTranslation,
    SpecVerificationStatus,
)
from app.models.editorial import Article, ArticleStatus, ArticleTranslation, Page, PageTranslation, Redirect
from app.models.rfq import Banner, BannerTranslation
from app.models.tasks import SystemTask, TaskStatus


def slugify(value: str) -> str:
    text_val = value.lower().strip()
    replacements = {
        "à": "a", "á": "a", "ả": "a", "ã": "a", "ạ": "a",
        "ă": "a", "ằ": "a", "ắ": "a", "ẳ": "a", "ẵ": "a", "ặ": "a",
        "â": "a", "ầ": "a", "ấ": "a", "ẩ": "a", "ẫ": "a", "ậ": "a",
        "đ": "d",
        "è": "e", "é": "e", "ẻ": "e", "ẽ": "e", "ẹ": "e",
        "ê": "e", "ề": "e", "ế": "e", "ể": "e", "ễ": "e", "ệ": "e",
        "ì": "i", "í": "i", "ỉ": "i", "ĩ": "i", "ị": "i",
        "ò": "o", "ó": "o", "ỏ": "o", "õ": "o", "ọ": "o",
        "ô": "o", "ồ": "o", "ố": "o", "ổ": "o", "ỗ": "o", "ộ": "o",
        "ơ": "o", "ờ": "o", "ớ": "o", "ở": "o", "ỡ": "o", "ợ": "o",
        "ù": "u", "ú": "u", "ủ": "u", "ũ": "u", "ụ": "u",
        "ư": "u", "ừ": "u", "ứ": "u", "ử": "u", "ữ": "u", "ự": "u",
        "ỳ": "y", "ý": "y", "ỷ": "y", "ỹ": "y", "ỵ": "y",
    }
    for k, v in replacements.items():
        text_val = text_val.replace(k, v)
    text_val = re.sub(r"[^a-z0-9]+", "-", text_val).strip("-")
    return text_val or "item"


@dataclass
class ParsedLegacyDataset:
    categories: list[dict[str, Any]]
    brands: list[dict[str, Any]]
    products: list[dict[str, Any]]
    articles: list[dict[str, Any]]
    static_pages: list[dict[str, Any]]
    banners: list[dict[str, Any]]
    redirects: list[dict[str, Any]]


def load_legacy_dataset(archive_dir: Path | None = None) -> ParsedLegacyDataset:
    """
    Load the normalized production-ready legacy seed from legacy_backup/exports/normalized_database_seed.json
    (falling back to raw structured_json if custom archive_dir is provided).
    """
    base_backup = archive_dir or (Path(__file__).resolve().parents[3] / "legacy_backup")
    norm_file = base_backup / "exports" / "normalized_database_seed.json"
    if norm_file.exists():
        data = json.loads(norm_file.read_text(encoding="utf-8"))
        return ParsedLegacyDataset(
            categories=data["categories"],
            brands=data["brands"],
            products=data["products"],
            articles=data["articles"],
            static_pages=data["static_pages"],
            banners=data.get("banners", []),
            redirects=data["redirects"],
        )

    json_dir = base_backup / "structured_json" if (base_backup / "structured_json").exists() else base_backup
    if not json_dir.exists():
        raise FileNotFoundError(f"Legacy backup directory not found: {base_backup}")
    return ParsedLegacyDataset(
        categories=json.loads((json_dir / "categories.json").read_text(encoding="utf-8")),
        brands=[],
        products=json.loads((json_dir / "products.json").read_text(encoding="utf-8")),
        articles=json.loads((json_dir / "articles.json").read_text(encoding="utf-8")),
        static_pages=json.loads((json_dir / "static_pages.json").read_text(encoding="utf-8")),
        banners=[],
        redirects=json.loads((json_dir / "url_inventory.json").read_text(encoding="utf-8")),
    )


def _guess_mime(path_str: str) -> str:
    low = path_str.lower()
    if low.endswith(".png"):
        return "image/png"
    if low.endswith(".webp"):
        return "image/webp"
    if low.endswith(".pdf"):
        return "application/pdf"
    return "image/jpeg"


async def import_legacy_archive(
    db: AsyncSession,
    *,
    archive_dir: Path | None = None,
    publish_imported: bool = True,
) -> dict[str, int]:
    """
    Idempotently import normalized categories (with parent hierarchy), brands,
    deduplicated products, secondary categories, spec tables, media links, articles,
    static pages, banners, and 301 redirects in a single transaction.
    """
    dataset = load_legacy_dataset(archive_dir)
    counts = {
        "categories": 0,
        "brands": 0,
        "products": 0,
        "specs": 0,
        "media_links": 0,
        "articles": 0,
        "pages": 0,
        "banners": 0,
        "redirects": 0,
    }

    async with db.begin():
        # 1. Categories (parents first, then children)
        cat_by_slug: dict[str, uuid.UUID] = {}
        existing_cats = (
            await db.execute(select(CategoryTranslation).where(CategoryTranslation.language == "vi"))
        ).scalars().all()
        for ct in existing_cats:
            cat_by_slug[ct.slug] = ct.category_id

        parent_nodes = [c for c in dataset.categories if not c.get("parent_slug")]
        child_nodes = [c for c in dataset.categories if c.get("parent_slug")]

        for node in parent_nodes + child_nodes:
            c_slug = node["slug"]
            if c_slug in cat_by_slug:
                continue
            parent_id = cat_by_slug.get(node.get("parent_slug")) if node.get("parent_slug") else None
            cat = Category(parent_id=parent_id, sort_order=int(node.get("sort_order", 0)), is_active=True)
            db.add(cat)
            await db.flush()
            cat_by_slug[c_slug] = cat.id
            name_vi = node.get("name_vi") or node.get("title") or c_slug
            name_en = node.get("name_en") or name_vi
            db.add(CategoryTranslation(category_id=cat.id, language="vi", name=name_vi, slug=c_slug))
            db.add(CategoryTranslation(category_id=cat.id, language="en", name=name_en, slug=c_slug))
            counts["categories"] += 1

        default_cat_id = next(iter(cat_by_slug.values()))

        # 2. Brands
        brand_by_slug: dict[str, uuid.UUID] = {}
        existing_brands = (
            await db.execute(select(BrandTranslation).where(BrandTranslation.language == "vi"))
        ).scalars().all()
        for bt in existing_brands:
            brand_by_slug[bt.slug] = bt.brand_id

        for idx, b in enumerate(dataset.brands):
            b_slug = b["slug"]
            if b_slug in brand_by_slug:
                continue
            brand_obj = Brand(is_featured=bool(b.get("is_featured", False)), is_active=True, sort_order=idx)
            db.add(brand_obj)
            await db.flush()
            b_name = b["name"]
            db.add(BrandTranslation(brand_id=brand_obj.id, language="vi", name=b_name, slug=b_slug))
            db.add(BrandTranslation(brand_id=brand_obj.id, language="en", name=b_name, slug=b_slug))
            brand_by_slug[b_slug] = brand_obj.id
            counts["brands"] += 1

        if "seetech-partner" not in brand_by_slug:
            fb_brand = Brand(is_featured=False, is_active=True)
            db.add(fb_brand)
            await db.flush()
            db.add(BrandTranslation(brand_id=fb_brand.id, language="vi", name="SEETECH Partner", slug="seetech-partner"))
            db.add(BrandTranslation(brand_id=fb_brand.id, language="en", name="SEETECH Partner", slug="seetech-partner"))
            brand_by_slug["seetech-partner"] = fb_brand.id
            counts["brands"] += 1

        # Helper for registering MediaFile references (preserves legacy /datafiles/ path cleanly)
        media_by_url: dict[str, uuid.UUID] = {}
        existing_media = (await db.execute(select(MediaFile))).scalars().all()
        for mf in existing_media:
            media_by_url[mf.public_url] = mf.id

        async def _get_or_create_media(url_str: str, alt_text: str, is_public: bool = True) -> uuid.UUID:
            clean_u = url_str.split("?")[0]
            if clean_u in media_by_url:
                return media_by_url[clean_u]
            rel_storage = urlparse(clean_u).path.lstrip("/") or f"legacy/{uuid.uuid4().hex[:8]}.bin"
            fname = Path(rel_storage).name or "asset"
            mf = MediaFile(
                filename=fname[:255],
                original_filename=fname[:255],
                mime_type=_guess_mime(fname),
                file_size_bytes=0,
                storage_path=f"legacy/{rel_storage}"[:500],
                public_url=clean_u[:500],
                is_public=is_public,
                alt_vi=alt_text[:255],
                alt_en=alt_text[:255],
            )
            db.add(mf)
            await db.flush()
            media_by_url[clean_u] = mf.id
            counts["media_links"] += 1
            return mf.id

        # 3. Products, Secondary Categories, Media, and Specification Tables
        existing_prod_slugs = set(
            (await db.execute(select(ProductTranslation.slug).where(ProductTranslation.language == "vi"))).scalars().all()
        )

        for idx, p in enumerate(dataset.products):
            p_slug = p["slug"]
            if p_slug in existing_prod_slugs:
                continue

            b_slug = p.get("brand_slug") or "seetech-partner"
            brand_id = brand_by_slug.get(b_slug, brand_by_slug["seetech-partner"])
            primary_cat_id = cat_by_slug.get(p.get("primary_category_slug") or "", default_cat_id)

            gallery = p.get("gallery_images") or []
            main_img_id = await _get_or_create_media(gallery[0], p["title"]) if gallery else None

            status_val = ProductStatus.PUBLISHED if publish_imported else ProductStatus.DRAFT
            prod = Product(
                brand_id=brand_id,
                primary_category_id=primary_cat_id,
                model=(p.get("model") or p_slug)[:100],
                main_image_id=main_img_id,
                status=status_val,
                price_vnd=p.get("price_vnd"),
                old_price_vnd=p.get("old_price_vnd"),
                is_contact_price=bool(p.get("is_contact_price", True)),
                stock_status=p.get("stock_status") or None,
                published_at=datetime.now(timezone.utc) if publish_imported else None,
                sort_order=idx,
            )
            db.add(prod)
            await db.flush()

            # Secondary categories (strictly excluding primary_category_id)
            for sc_idx, sc_slug in enumerate(p.get("secondary_category_slugs") or []):
                sc_id = cat_by_slug.get(sc_slug)
                if sc_id and sc_id != primary_cat_id:
                    await db.execute(
                        insert(ProductCategory)
                        .values(product_id=prod.id, category_id=sc_id, sort_order=sc_idx)
                        .on_conflict_do_nothing()
                    )

            # Gallery images
            for g_idx, g_url in enumerate(gallery):
                m_id = await _get_or_create_media(g_url, p["title"])
                db.add(ProductImage(product_id=prod.id, media_id=m_id, sort_order=g_idx, is_primary=(g_idx == 0)))

            # PDF Datasheets
            for d_idx, doc in enumerate(p.get("pdf_documents") or []):
                doc_media_id = await _get_or_create_media(doc["legacy_url"], doc["title_vi"], is_public=True)
                db.add(
                    ProductDocument(
                        product_id=prod.id,
                        media_id=doc_media_id,
                        document_type=doc.get("document_type", "DATASHEET"),
                        title_vi=doc["title_vi"][:200],
                        title_en=doc["title_en"][:200],
                        sort_order=d_idx,
                    )
                )

            title = (p.get("title") or p_slug)[:255]
            db.add(
                ProductTranslation(
                    product_id=prod.id,
                    language="vi",
                    name=title,
                    slug=p_slug[:255],
                    short_description=p.get("short_highlights") or None,
                    long_description=p.get("description_html") or None,
                    seo_title=(p.get("meta_title") or title)[:255],
                    seo_description=p.get("meta_description") or None,
                    seo_keywords=(p.get("meta_keywords") or "")[:500] or None,
                )
            )
            db.add(
                ProductTranslation(
                    product_id=prod.id,
                    language="en",
                    name=title,
                    slug=p_slug[:255],
                    short_description=p.get("short_highlights") or None,
                    long_description=p.get("description_html") or None,
                    seo_title=(p.get("meta_title") or title)[:255],
                )
            )

            s_order = 0
            for t_idx, tbl in enumerate(p.get("spec_tables") or [], start=1):
                for row in tbl:
                    if len(row) >= 2 and row[0].strip() and row[1].strip():
                        spec = ProductSpecification(
                            product_id=prod.id,
                            group_name=f"Technical Table {t_idx}",
                            spec_key=row[0].strip()[:150],
                            spec_value=" | ".join(c.strip() for c in row[1:] if c.strip()),
                            sort_order=s_order,
                            verification_status=SpecVerificationStatus.VERIFIED,
                        )
                        db.add(spec)
                        await db.flush()
                        db.add(
                            ProductSpecificationSource(
                                specification_id=spec.id,
                                source_url=p.get("legacy_url"),
                                original_source_text=" : ".join(row),
                                extracted_value=" | ".join(row[1:]),
                                extraction_method=ExtractionMethod.MANUAL_ENTRY,
                                verification_status=SpecVerificationStatus.VERIFIED,
                            )
                        )
                        s_order += 1
                        counts["specs"] += 1

            counts["products"] += 1
            existing_prod_slugs.add(p_slug)

        # 4. Articles
        existing_art_slugs = set(
            (await db.execute(select(ArticleTranslation.slug).where(ArticleTranslation.language == "vi"))).scalars().all()
        )
        for a in dataset.articles:
            a_slug = a["slug"]
            if a_slug in existing_art_slugs:
                continue
            art = Article(
                status=ArticleStatus.PUBLISHED if publish_imported else ArticleStatus.DRAFT,
                published_at=datetime.now(timezone.utc) if publish_imported else None,
            )
            db.add(art)
            await db.flush()
            a_title = (a.get("title") or a_slug)[:255]
            for lang_code in ("vi", "en"):
                db.add(
                    ArticleTranslation(
                        article_id=art.id,
                        language=lang_code,
                        title=a_title,
                        slug=a_slug[:255],
                        excerpt=(a.get("content_text") or "")[:300],
                        content_html=a.get("content_html"),
                        seo_title=(a.get("meta_title") or a_title)[:255],
                    )
                )
            counts["articles"] += 1

        # 5. Static Pages
        existing_page_slugs = set((await db.execute(select(Page.slug))).scalars().all())
        for st in dataset.static_pages:
            st_slug = st["slug"][:100]
            if st_slug in existing_page_slugs:
                continue
            pg = Page(slug=st_slug, is_system=True, is_active=not st.get("is_empty_or_placeholder", False))
            db.add(pg)
            await db.flush()
            pg_title = (st.get("title") or st_slug)[:200]
            for lang_code in ("vi", "en"):
                db.add(PageTranslation(page_id=pg.id, language=lang_code, title=pg_title, content_html=st.get("content_html")))
            counts["pages"] += 1

        # 6. Homepage Banners
        existing_banners = (await db.execute(select(Banner))).scalars().all()
        if not existing_banners and dataset.banners:
            for b in dataset.banners:
                ban = Banner(
                    location=b.get("location", "HOMEPAGE_HERO"),
                    target_url=b.get("target_url"),
                    sort_order=int(b.get("sort_order", 0)),
                    is_active=True,
                )
                db.add(ban)
                await db.flush()
                db.add(
                    BannerTranslation(
                        banner_id=ban.id,
                        language="vi",
                        title=b["title_vi"],
                        subtitle=b.get("subtitle_vi"),
                        cta_text=b.get("cta_vi"),
                    )
                )
                db.add(
                    BannerTranslation(
                        banner_id=ban.id,
                        language="en",
                        title=b["title_en"],
                        subtitle=b.get("subtitle_en"),
                        cta_text=b.get("cta_en"),
                    )
                )
                counts["banners"] += 1

        # 7. 301 Redirects
        for r in dataset.redirects:
            src_path = r.get("source_path") or r.get("old_path") or "/"
            if src_path == "/":
                continue
            target_path = r.get("target_path") or "/vi"
            res = await db.execute(
                insert(Redirect)
                .values(source_path=src_path[:500], target_path=target_path[:500], http_code=301, is_active=True)
                .on_conflict_do_nothing(index_elements=["source_path"])
            )
            if res.rowcount == 1:
                counts["redirects"] += 1

    return counts


async def enqueue_ai_draft_task(
    db: AsyncSession,
    *,
    task_type: str,
    payload: dict[str, Any],
    created_by: uuid.UUID | None,
    idempotency_key: str | None = None,
) -> SystemTask:
    """
    Queue an AI content/product extraction job in system_tasks.
    Critical Safety Invariant: AI drafts ALWAYS enter as DRAFT with REQUIRES_VERIFICATION.
    """
    async with db.begin():
        task = SystemTask(
            task_type=task_type,
            payload={**payload, "enforce_draft_only": True, "default_spec_status": "REQUIRES_VERIFICATION"},
            status=TaskStatus.PENDING,
            idempotency_key=idempotency_key,
            created_by=created_by,
        )
        db.add(task)
        await db.flush()
        return task


async def run_scheduled_publisher(db: AsyncSession) -> dict[str, int]:
    """Publish ONLY human-approved items whose scheduled_publish_at timestamp has elapsed."""
    async with db.begin():
        prod_res = await db.execute(
            text(
                """
                UPDATE products
                SET status = 'PUBLISHED'::product_status_enum,
                    published_at = COALESCE(published_at, clock_timestamp()),
                    updated_at = clock_timestamp()
                WHERE approved_for_schedule = TRUE
                  AND status IN ('DRAFT', 'IN_REVIEW')
                  AND scheduled_publish_at IS NOT NULL
                  AND scheduled_publish_at <= clock_timestamp()
                  AND deleted_at IS NULL
                """
            )
        )
        art_res = await db.execute(
            text(
                """
                UPDATE articles
                SET status = 'PUBLISHED'::article_status_enum,
                    published_at = COALESCE(published_at, clock_timestamp()),
                    updated_at = clock_timestamp()
                WHERE approved_for_schedule = TRUE
                  AND status IN ('DRAFT', 'IN_REVIEW')
                  AND scheduled_publish_at IS NOT NULL
                  AND scheduled_publish_at <= clock_timestamp()
                  AND deleted_at IS NULL
                """
            )
        )
        return {"published_products": prod_res.rowcount or 0, "published_articles": art_res.rowcount or 0}
