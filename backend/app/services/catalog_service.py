from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.catalog import (
    ExtractionMethod,
    Product,
    ProductCategory,
    ProductSpecification,
    ProductSpecificationSource,
    SpecVerificationStatus,
)


class ValidationException(ValueError):
    pass


class NotFoundException(LookupError):
    pass


async def update_product_categories_ordered(
    db: AsyncSession,
    *,
    product_id: UUID,
    new_primary_id: UUID,
    new_secondary_ids: list[UUID],
) -> Product:
    """
    Ordered Category Mutation Protocol (v2.4.1):
      1. Lock parent product row FIRST (FOR UPDATE).
      2. Reject if primary category is present in secondary list.
      3. Delete conflicting secondary row matching new_primary_id.
      4. Update products.primary_category_id & flush.
      5. Delete removed secondary rows.
      6. Insert new secondary rows with ON CONFLICT DO NOTHING.
    """
    if new_primary_id in new_secondary_ids:
        raise ValidationException("Primary category cannot also be in secondary categories")

    async with db.begin():
        product = (
            await db.execute(select(Product).where(Product.id == product_id).with_for_update())
        ).scalar_one_or_none()
        if not product:
            raise NotFoundException(f"Product {product_id} not found")

        await db.execute(
            delete(ProductCategory).where(
                ProductCategory.product_id == product_id,
                ProductCategory.category_id == new_primary_id,
            )
        )

        product.primary_category_id = new_primary_id
        product.updated_at = datetime.now(timezone.utc)
        await db.flush()

        if new_secondary_ids:
            await db.execute(
                delete(ProductCategory).where(
                    ProductCategory.product_id == product_id,
                    ProductCategory.category_id.not_in(new_secondary_ids),
                )
            )
        else:
            await db.execute(delete(ProductCategory).where(ProductCategory.product_id == product_id))

        for idx, cat_id in enumerate(new_secondary_ids):
            await db.execute(
                insert(ProductCategory)
                .values(product_id=product_id, category_id=cat_id, sort_order=idx)
                .on_conflict_do_nothing()
            )
        return product


async def add_specification_source(
    db: AsyncSession,
    *,
    product_id: UUID,
    group_name: str,
    spec_key: str,
    extracted_value: str,
    original_source_text: str,
    source_url: str | None = None,
    source_page_number: int | None = None,
    extraction_method: ExtractionMethod = ExtractionMethod.AI_EXTRACTION,
    unit: str | None = None,
) -> ProductSpecification:
    """
    Ingest a technical specification with multi-source provenance.
    AI-extracted values STRICTLY default to REQUIRES_VERIFICATION and never VERIFIED.
    """
    spec = (
        await db.execute(
            select(ProductSpecification).where(
                ProductSpecification.product_id == product_id,
                ProductSpecification.group_name == group_name,
                ProductSpecification.spec_key == spec_key,
            )
        )
    ).scalar_one_or_none()

    if not spec:
        spec = ProductSpecification(
            product_id=product_id,
            group_name=group_name,
            spec_key=spec_key,
            spec_value=extracted_value,
            unit=unit,
            verification_status=SpecVerificationStatus.REQUIRES_VERIFICATION,
            conflict_detected=False,
        )
        db.add(spec)
        await db.flush()
    else:
        if spec.spec_value.strip().lower() != extracted_value.strip().lower():
            spec.conflict_detected = True
            spec.verification_status = SpecVerificationStatus.CONFLICT_DETECTED

    source = ProductSpecificationSource(
        specification_id=spec.id,
        source_url=source_url,
        source_page_number=source_page_number,
        original_source_text=original_source_text,
        extracted_value=extracted_value,
        extraction_method=extraction_method,
        verification_status=SpecVerificationStatus.REQUIRES_VERIFICATION,
    )
    db.add(source)
    await db.flush()
    return spec
