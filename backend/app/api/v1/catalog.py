from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.v1.auth import get_current_admin
from app.core.database import get_db
from app.models.catalog import (
    Brand,
    BrandTranslation,
    Category,
    CategoryTranslation,
    Product,
    ProductSpecification,
    ProductStatus,
    ProductTranslation,
    SpecVerificationStatus,
)
from app.models.editorial import Article, ArticleStatus, ArticleTranslation
from app.schemas.envelope import ResponseMeta, error_response, ok_response
from app.services.catalog_service import (
    NotFoundException,
    ValidationException,
    update_product_categories_ordered,
)

public_router = APIRouter(prefix="/public", tags=["Public Catalog & News"])
admin_router = APIRouter(prefix="/admin", tags=["Admin Catalog & News"])


@public_router.get("/catalog/categories")
async def list_public_categories(lang: str = Query(default="vi", pattern="^(vi|en)$"), db: AsyncSession = Depends(get_db)):
    rows = (
        await db.execute(
            select(Category, CategoryTranslation)
            .join(CategoryTranslation, Category.id == CategoryTranslation.category_id)
            .where(Category.deleted_at.is_(None), Category.is_active.is_(True), CategoryTranslation.language == lang)
            .order_by(Category.sort_order.asc())
        )
    ).all()
    data = [
        {"id": str(cat.id), "parent_id": str(cat.parent_id) if cat.parent_id else None, "name": tr.name, "slug": tr.slug}
        for cat, tr in rows
    ]
    return ok_response(data)


@public_router.get("/catalog/products")
async def list_public_products(
    lang: str = Query(default="vi", pattern="^(vi|en)$"),
    q: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(Product, ProductTranslation)
        .join(ProductTranslation, Product.id == ProductTranslation.product_id)
        .where(
            Product.deleted_at.is_(None),
            Product.status == ProductStatus.PUBLISHED,
            ProductTranslation.language == lang,
        )
        .order_by(Product.sort_order.asc(), Product.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    if q:
        stmt = stmt.where(ProductTranslation.name.ilike(f"%{q.strip()}%"))
    rows = (await db.execute(stmt)).all()
    items = [
        {
            "id": str(p.id),
            "model": p.model,
            "name": tr.name,
            "slug": tr.slug,
            "price_vnd": p.price_vnd,
            "old_price_vnd": p.old_price_vnd,
            "is_contact_price": p.is_contact_price,
            "stock_status": p.stock_status,
        }
        for p, tr in rows
    ]
    return ok_response(items, meta=ResponseMeta(page=page, page_size=page_size))


@public_router.get("/catalog/products/{slug}")
async def get_public_product_detail(
    slug: str,
    lang: str = Query(default="vi", pattern="^(vi|en)$"),
    db: AsyncSession = Depends(get_db),
):
    tr = (
        await db.execute(
            select(ProductTranslation)
            .join(Product, Product.id == ProductTranslation.product_id)
            .where(
                ProductTranslation.slug == slug,
                ProductTranslation.language == lang,
                Product.deleted_at.is_(None),
                Product.status == ProductStatus.PUBLISHED,
            )
        )
    ).scalar_one_or_none()
    if not tr:
        raise HTTPException(status_code=404, detail=error_response("NOT_FOUND", "Product not found"))

    product = (
        await db.execute(
            select(Product).options(selectinload(Product.specifications)).where(Product.id == tr.product_id)
        )
    ).scalar_one()
    return ok_response(
        {
            "id": str(product.id),
            "model": product.model,
            "name": tr.name,
            "slug": tr.slug,
            "short_description": tr.short_description,
            "long_description": tr.long_description,
            "price_vnd": product.price_vnd,
            "is_contact_price": product.is_contact_price,
            "specifications": [
                {
                    "group": s.group_name,
                    "key": s.spec_key,
                    "value": s.spec_value,
                    "unit": s.unit,
                    "verification_status": s.verification_status.value,
                }
                for s in product.specifications
            ],
        }
    )


@public_router.get("/articles")
async def list_public_articles(
    lang: str = Query(default="vi", pattern="^(vi|en)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(Article, ArticleTranslation)
            .join(ArticleTranslation, Article.id == ArticleTranslation.article_id)
            .where(
                Article.deleted_at.is_(None),
                Article.status == ArticleStatus.PUBLISHED,
                ArticleTranslation.language == lang,
            )
            .order_by(Article.published_at.desc().nullslast())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return ok_response(
        [
            {
                "id": str(a.id),
                "title": tr.title,
                "slug": tr.slug,
                "excerpt": tr.excerpt,
                "published_at": a.published_at.isoformat() if a.published_at else None,
            }
            for a, tr in rows
        ],
        meta=ResponseMeta(page=page, page_size=page_size),
    )


class CategoryUpdateBody(BaseModel):
    primary_category_id: UUID
    secondary_category_ids: list[UUID] = []


@admin_router.put("/catalog/products/{product_id}/categories")
async def admin_update_product_categories(
    product_id: UUID,
    body: CategoryUpdateBody,
    ctx=Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        prod = await update_product_categories_ordered(
            db,
            product_id=product_id,
            new_primary_id=body.primary_category_id,
            new_secondary_ids=body.secondary_category_ids,
        )
        await db.commit()
        return ok_response({"product_id": str(prod.id), "primary_category_id": str(prod.primary_category_id)})
    except ValidationException as exc:
        raise HTTPException(status_code=422, detail=error_response("CATEGORY_CONFLICT", str(exc)))
    except NotFoundException as exc:
        raise HTTPException(status_code=404, detail=error_response("NOT_FOUND", str(exc)))


class ScheduleApprovalBody(BaseModel):
    approved_for_schedule: bool
    scheduled_publish_at: datetime | None = None
    publish_now: bool = False


@admin_router.patch("/articles/{article_id}/publish")
async def admin_publish_or_schedule_article(
    article_id: UUID,
    body: ScheduleApprovalBody,
    ctx=Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    art = (await db.execute(select(Article).where(Article.id == article_id, Article.deleted_at.is_(None)))).scalar_one_or_none()
    if not art:
        raise HTTPException(status_code=404, detail=error_response("NOT_FOUND", "Article not found"))

    if body.publish_now:
        art.status = ArticleStatus.PUBLISHED
        art.published_at = datetime.now(timezone.utc)
        art.approved_for_schedule = True
    else:
        art.approved_for_schedule = body.approved_for_schedule
        art.scheduled_publish_at = body.scheduled_publish_at
        if body.approved_for_schedule:
            art.status = ArticleStatus.IN_REVIEW
    await db.commit()
    return ok_response(
        {
            "id": str(art.id),
            "status": art.status.value,
            "approved_for_schedule": art.approved_for_schedule,
            "scheduled_publish_at": art.scheduled_publish_at.isoformat() if art.scheduled_publish_at else None,
        }
    )


@admin_router.get("/catalog/meta")
async def admin_catalog_meta(
    lang: str = Query(default="vi", pattern="^(vi|en)$"),
    ctx=Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    cat_rows = (
        await db.execute(
            select(Category, CategoryTranslation)
            .join(CategoryTranslation, Category.id == CategoryTranslation.category_id)
            .where(Category.deleted_at.is_(None), CategoryTranslation.language == lang)
            .order_by(Category.sort_order.asc())
        )
    ).all()
    brand_rows = (
        await db.execute(
            select(Brand, BrandTranslation)
            .join(BrandTranslation, Brand.id == BrandTranslation.brand_id)
            .where(Brand.deleted_at.is_(None), BrandTranslation.language == lang)
            .order_by(Brand.sort_order.asc())
        )
    ).all()
    return ok_response(
        {
            "categories": [{"id": str(c.id), "name": tr.name, "slug": tr.slug} for c, tr in cat_rows],
            "brands": [{"id": str(b.id), "name": tr.name, "slug": tr.slug} for b, tr in brand_rows],
        }
    )


@admin_router.get("/catalog/products")
async def admin_list_products(
    lang: str = Query(default="vi", pattern="^(vi|en)$"),
    status_filter: ProductStatus | None = Query(default=None, alias="status"),
    q: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    ctx=Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(Product, ProductTranslation, BrandTranslation.name, CategoryTranslation.name)
        .join(ProductTranslation, (Product.id == ProductTranslation.product_id) & (ProductTranslation.language == lang))
        .outerjoin(BrandTranslation, (Product.brand_id == BrandTranslation.brand_id) & (BrandTranslation.language == lang))
        .outerjoin(
            CategoryTranslation,
            (Product.primary_category_id == CategoryTranslation.category_id) & (CategoryTranslation.language == lang),
        )
        .where(Product.deleted_at.is_(None))
        .order_by(Product.updated_at.desc(), Product.created_at.desc())
    )
    if status_filter:
        stmt = stmt.where(Product.status == status_filter)
    if q:
        term = f"%{q.strip()}%"
        stmt = stmt.where(ProductTranslation.name.ilike(term) | Product.model.ilike(term))

    rows = (await db.execute(stmt.offset((page - 1) * page_size).limit(page_size))).all()
    return ok_response(
        [
            {
                "id": str(p.id),
                "model": p.model,
                "sku": p.sku,
                "name": tr.name,
                "slug": tr.slug,
                "brand_id": str(p.brand_id),
                "brand_name": brand_name or "",
                "primary_category_id": str(p.primary_category_id),
                "category_name": cat_name or "",
                "status": p.status.value,
                "price_vnd": p.price_vnd,
                "is_contact_price": p.is_contact_price,
                "stock_status": p.stock_status,
                "is_featured": p.is_featured,
                "updated_at": p.updated_at.isoformat() if p.updated_at else None,
            }
            for p, tr, brand_name, cat_name in rows
        ],
        meta=ResponseMeta(page=page, page_size=page_size),
    )


@admin_router.get("/catalog/products/{product_id}")
async def admin_get_product_detail(
    product_id: UUID,
    ctx=Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    product = (
        await db.execute(
            select(Product)
            .options(
                selectinload(Product.translations),
                selectinload(Product.specifications).selectinload(ProductSpecification.sources),
            )
            .where(Product.id == product_id, Product.deleted_at.is_(None))
        )
    ).scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=404, detail=error_response("NOT_FOUND", "Product not found"))

    tr_by_lang = {t.language: t for t in product.translations}
    return ok_response(
        {
            "id": str(product.id),
            "model": product.model,
            "sku": product.sku,
            "brand_id": str(product.brand_id),
            "primary_category_id": str(product.primary_category_id),
            "status": product.status.value,
            "price_vnd": product.price_vnd,
            "is_contact_price": product.is_contact_price,
            "stock_status": product.stock_status,
            "is_featured": product.is_featured,
            "translations": {
                lang: {
                    "name": tr.name,
                    "slug": tr.slug,
                    "short_description": tr.short_description,
                }
                for lang, tr in tr_by_lang.items()
            },
            "specifications": [
                {
                    "id": str(sp.id),
                    "group_name": sp.group_name,
                    "spec_key": sp.spec_key,
                    "spec_value": sp.spec_value,
                    "unit": sp.unit,
                    "verification_status": sp.verification_status.value,
                    "conflict_detected": sp.conflict_detected,
                    "sources": [
                        {
                            "id": str(src.id),
                            "source_page_number": src.source_page_number,
                            "source_url": src.source_url,
                            "original_source_text": src.original_source_text,
                            "extracted_value": src.extracted_value,
                            "extraction_method": src.extraction_method.value,
                        }
                        for src in sp.sources
                    ],
                }
                for sp in sorted(product.specifications, key=lambda x: x.sort_order)
            ],
        }
    )


class AdminProductUpdateBody(BaseModel):
    status: ProductStatus | None = None
    price_vnd: int | None = None
    is_contact_price: bool | None = None
    stock_status: str | None = None
    is_featured: bool | None = None
    name_vi: str | None = None
    name_en: str | None = None
    short_description_vi: str | None = None
    short_description_en: str | None = None


@admin_router.patch("/catalog/products/{product_id}")
async def admin_update_product(
    product_id: UUID,
    body: AdminProductUpdateBody,
    ctx=Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    product = (
        await db.execute(
            select(Product)
            .options(selectinload(Product.translations))
            .where(Product.id == product_id, Product.deleted_at.is_(None))
            .with_for_update()
        )
    ).scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=404, detail=error_response("NOT_FOUND", "Product not found"))

    if body.status is not None:
        product.status = body.status
        if body.status == ProductStatus.PUBLISHED and product.published_at is None:
            product.published_at = datetime.now(timezone.utc)
    if body.price_vnd is not None:
        product.price_vnd = body.price_vnd
    if body.is_contact_price is not None:
        product.is_contact_price = body.is_contact_price
    if body.stock_status is not None:
        product.stock_status = body.stock_status.strip() or None
    if body.is_featured is not None:
        product.is_featured = body.is_featured

    tr_map = {t.language: t for t in product.translations}
    if body.name_vi and "vi" in tr_map:
        tr_map["vi"].name = body.name_vi.strip()[:255]
    if body.name_en and "en" in tr_map:
        tr_map["en"].name = body.name_en.strip()[:255]
    if body.short_description_vi is not None and "vi" in tr_map:
        tr_map["vi"].short_description = body.short_description_vi
    if body.short_description_en is not None and "en" in tr_map:
        tr_map["en"].short_description = body.short_description_en

    product.updated_by = ctx["user"].id
    product.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return ok_response({"id": str(product.id), "status": product.status.value})


class ResolveSpecBody(BaseModel):
    chosen_spec_value: str
    verification_status: SpecVerificationStatus = SpecVerificationStatus.VERIFIED
    notes: str | None = None


@admin_router.post("/catalog/specifications/{spec_id}/resolve")
async def admin_resolve_specification(
    spec_id: UUID,
    body: ResolveSpecBody,
    ctx=Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    spec = (
        await db.execute(select(ProductSpecification).where(ProductSpecification.id == spec_id).with_for_update())
    ).scalar_one_or_none()
    if not spec:
        raise HTTPException(status_code=404, detail=error_response("NOT_FOUND", "Specification not found"))
    spec.spec_value = body.chosen_spec_value.strip()
    spec.verification_status = body.verification_status
    spec.conflict_detected = body.verification_status == SpecVerificationStatus.CONFLICT_DETECTED
    spec.verified_by = ctx["user"].id
    spec.verified_at = datetime.now(timezone.utc)
    if body.notes is not None:
        spec.notes = body.notes
    spec.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return ok_response(
        {
            "id": str(spec.id),
            "spec_value": spec.spec_value,
            "verification_status": spec.verification_status.value,
            "conflict_detected": spec.conflict_detected,
        }
    )
