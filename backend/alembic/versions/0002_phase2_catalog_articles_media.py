"""Phase 2: Catalog, Multi-Source Specifications, Bi-Directional Triggers, Articles, Media & Redirects.

Revision ID: 0002_phase2_catalog
Revises: 0001_phase1_foundation
Create Date: 2026-12-06
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0002_phase2_catalog"
down_revision = "0001_phase1_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "DO $$ BEGIN CREATE TYPE product_status_enum AS ENUM ('DRAFT', 'IN_REVIEW', 'PUBLISHED', 'ARCHIVED', 'DISCONTINUED'); "
        "EXCEPTION WHEN duplicate_object THEN NULL; END $$;"
    )
    op.execute(
        "DO $$ BEGIN CREATE TYPE spec_verification_enum AS ENUM ('REQUIRES_VERIFICATION', 'VERIFIED', 'REJECTED', 'CONFLICT_DETECTED', 'NOT_SPECIFIED'); "
        "EXCEPTION WHEN duplicate_object THEN NULL; END $$;"
    )
    op.execute(
        "DO $$ BEGIN CREATE TYPE extraction_method_enum AS ENUM ('MANUAL_ENTRY', 'AI_EXTRACTION', 'AI_INFERRED'); "
        "EXCEPTION WHEN duplicate_object THEN NULL; END $$;"
    )
    op.execute(
        "DO $$ BEGIN CREATE TYPE product_relation_enum AS ENUM ('ACCESSORY', 'COMPATIBLE', 'ALTERNATIVE'); "
        "EXCEPTION WHEN duplicate_object THEN NULL; END $$;"
    )
    op.execute(
        "DO $$ BEGIN CREATE TYPE article_status_enum AS ENUM ('DRAFT', 'IN_REVIEW', 'PUBLISHED', 'ARCHIVED'); "
        "EXCEPTION WHEN duplicate_object THEN NULL; END $$;"
    )

    product_status_enum = postgresql.ENUM("DRAFT", "IN_REVIEW", "PUBLISHED", "ARCHIVED", "DISCONTINUED", name="product_status_enum", create_type=False)
    spec_verif_enum = postgresql.ENUM("REQUIRES_VERIFICATION", "VERIFIED", "REJECTED", "CONFLICT_DETECTED", "NOT_SPECIFIED", name="spec_verification_enum", create_type=False)
    extract_method_enum = postgresql.ENUM("MANUAL_ENTRY", "AI_EXTRACTION", "AI_INFERRED", name="extraction_method_enum", create_type=False)
    relation_enum = postgresql.ENUM("ACCESSORY", "COMPATIBLE", "ALTERNATIVE", name="product_relation_enum", create_type=False)
    article_status_enum = postgresql.ENUM("DRAFT", "IN_REVIEW", "PUBLISHED", "ARCHIVED", name="article_status_enum", create_type=False)

    op.create_table(
        "media_folders",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("parent_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("media_folders.id", ondelete="CASCADE")),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("path", sa.String(500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
    )

    op.create_table(
        "media_files",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("folder_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("media_folders.id", ondelete="SET NULL")),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("mime_type", sa.String(100), nullable=False),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("storage_path", sa.String(500), nullable=False),
        sa.Column("public_url", sa.String(500), nullable=False),
        sa.Column("file_sha256", sa.String(64)),
        sa.Column("width", sa.Integer()),
        sa.Column("height", sa.Integer()),
        sa.Column("usage_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_public", sa.Boolean(), nullable=False, server_default=sa.text("TRUE")),
        sa.Column("alt_vi", sa.String(255)),
        sa.Column("alt_en", sa.String(255)),
        sa.Column("caption_vi", sa.Text()),
        sa.Column("caption_en", sa.Text()),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
    )

    op.create_table(
        "categories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("parent_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("categories.id", ondelete="CASCADE")),
        sa.Column("image_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("media_files.id", ondelete="SET NULL")),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("TRUE")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
    )

    op.create_table(
        "category_translations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("categories.id", ondelete="CASCADE"), nullable=False),
        sa.Column("language", sa.String(5), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("slug", sa.String(200), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("seo_title", sa.String(255)),
        sa.Column("seo_description", sa.Text()),
        sa.UniqueConstraint("category_id", "language"),
        sa.UniqueConstraint("language", "slug"),
    )
    op.create_index("idx_cat_trans_slug", "category_translations", ["language", "slug"])

    op.create_table(
        "brands",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("logo_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("media_files.id", ondelete="SET NULL")),
        sa.Column("website_url", sa.String(255)),
        sa.Column("country_of_origin", sa.String(100)),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_featured", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("TRUE")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
    )

    op.create_table(
        "brand_translations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("brand_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("brands.id", ondelete="CASCADE"), nullable=False),
        sa.Column("language", sa.String(5), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("slug", sa.String(150), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("seo_title", sa.String(255)),
        sa.Column("seo_description", sa.Text()),
        sa.UniqueConstraint("brand_id", "language"),
        sa.UniqueConstraint("language", "slug"),
    )
    op.create_index("idx_brand_trans_slug", "brand_translations", ["language", "slug"])

    op.create_table(
        "products",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("brand_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("brands.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("primary_category_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("model", sa.String(100), nullable=False),
        sa.Column("sku", sa.String(100), unique=True),
        sa.Column("main_image_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("media_files.id", ondelete="SET NULL")),
        sa.Column("status", product_status_enum, nullable=False, server_default=sa.text("'DRAFT'::product_status_enum")),
        sa.Column("price_vnd", sa.BigInteger()),
        sa.Column("old_price_vnd", sa.BigInteger()),
        sa.Column("is_contact_price", sa.Boolean(), nullable=False, server_default=sa.text("TRUE")),
        sa.Column("stock_status", sa.String(50)),
        sa.Column("is_featured", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("is_discontinued", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("approved_for_schedule", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("scheduled_publish_at", sa.DateTime(timezone=True)),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("views_count", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
    )
    op.create_index("idx_products_brand", "products", ["brand_id"], postgresql_where=sa.text("deleted_at IS NULL"))
    op.create_index("idx_products_primary_cat", "products", ["primary_category_id"], postgresql_where=sa.text("deleted_at IS NULL"))
    op.create_index("idx_products_status", "products", ["status"], postgresql_where=sa.text("deleted_at IS NULL"))
    op.create_index("idx_products_model", "products", ["model"])

    op.create_table(
        "product_categories",
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("products.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("categories.id", ondelete="RESTRICT"), primary_key=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
    )
    op.create_index("idx_product_categories_cat", "product_categories", ["category_id"])

    # Bi-directional category mutual exclusivity triggers (v2.4.1)
    op.execute(
        """
        CREATE OR REPLACE FUNCTION check_secondary_category_not_primary()
        RETURNS TRIGGER AS $$
        BEGIN
            PERFORM 1 FROM products WHERE id = NEW.product_id FOR UPDATE;
            IF EXISTS (
                SELECT 1 FROM products
                WHERE id = NEW.product_id AND primary_category_id = NEW.category_id
            ) THEN
                RAISE EXCEPTION 'Integrity violation: Category % is already the primary category for product %',
                    NEW.category_id, NEW.product_id
                    USING ERRCODE = 'check_violation';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;

        CREATE TRIGGER trg_check_secondary_category_not_primary
        BEFORE INSERT OR UPDATE ON product_categories
        FOR EACH ROW EXECUTE FUNCTION check_secondary_category_not_primary();

        CREATE OR REPLACE FUNCTION check_primary_category_not_secondary()
        RETURNS TRIGGER AS $$
        BEGIN
            IF NEW.primary_category_id IS DISTINCT FROM OLD.primary_category_id THEN
                IF EXISTS (
                    SELECT 1 FROM product_categories
                    WHERE product_id = NEW.id AND category_id = NEW.primary_category_id
                ) THEN
                    RAISE EXCEPTION 'Integrity violation: Cannot set primary category to % because it already exists as secondary for product %',
                        NEW.primary_category_id, NEW.id
                        USING ERRCODE = 'check_violation';
                END IF;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;

        CREATE TRIGGER trg_check_primary_category_not_secondary
        BEFORE UPDATE OF primary_category_id ON products
        FOR EACH ROW EXECUTE FUNCTION check_primary_category_not_secondary();
        """
    )

    op.create_table(
        "product_translations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("language", sa.String(5), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("slug", sa.String(255), nullable=False),
        sa.Column("short_description", sa.Text()),
        sa.Column("long_description", sa.Text()),
        sa.Column("features", postgresql.JSONB()),
        sa.Column("applications", postgresql.JSONB()),
        sa.Column("package_contents", postgresql.JSONB()),
        sa.Column("seo_title", sa.String(255)),
        sa.Column("seo_description", sa.Text()),
        sa.Column("seo_keywords", sa.String(500)),
        sa.Column("tsv", postgresql.TSVECTOR()),
        sa.UniqueConstraint("product_id", "language"),
        sa.UniqueConstraint("language", "slug"),
    )
    op.create_index("idx_prod_trans_slug", "product_translations", ["language", "slug"])
    op.create_index("idx_prod_trans_tsv", "product_translations", ["tsv"], postgresql_using="gin")

    op.create_table(
        "product_specifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("group_name", sa.String(100), nullable=False),
        sa.Column("spec_key", sa.String(150), nullable=False),
        sa.Column("spec_value", sa.Text(), nullable=False),
        sa.Column("unit", sa.String(30)),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_highlight", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("verification_status", spec_verif_enum, nullable=False, server_default=sa.text("'REQUIRES_VERIFICATION'::spec_verification_enum")),
        sa.Column("conflict_detected", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("verified_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("verified_at", sa.DateTime(timezone=True)),
        sa.Column("notes", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
    )

    op.create_table(
        "product_specification_sources",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("specification_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("product_specifications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_document_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("media_files.id", ondelete="SET NULL")),
        sa.Column("source_url", sa.String(500)),
        sa.Column("source_page_number", sa.Integer()),
        sa.Column("source_section", sa.String(200)),
        sa.Column("original_source_text", sa.Text(), nullable=False),
        sa.Column("extracted_value", sa.Text(), nullable=False),
        sa.Column("document_version", sa.String(50)),
        sa.Column("document_date", sa.Date()),
        sa.Column("confidence_score", sa.Numeric(3, 2)),
        sa.Column("extraction_method", extract_method_enum, nullable=False, server_default=sa.text("'AI_EXTRACTION'::extraction_method_enum")),
        sa.Column("extracted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
        sa.Column("verification_status", spec_verif_enum, nullable=False, server_default=sa.text("'REQUIRES_VERIFICATION'::spec_verification_enum")),
        sa.Column("verified_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("verified_at", sa.DateTime(timezone=True)),
        sa.Column("review_notes", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
    )

    op.create_table(
        "product_images",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("media_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("media_files.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("caption_vi", sa.String(255)),
        sa.Column("caption_en", sa.String(255)),
    )

    op.create_table(
        "product_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("media_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("media_files.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_type", sa.String(50), nullable=False),
        sa.Column("title_vi", sa.String(200), nullable=False),
        sa.Column("title_en", sa.String(200), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )

    op.create_table(
        "product_relations",
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("products.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("related_product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("products.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("relation_type", relation_enum, primary_key=True, server_default=sa.text("'ACCESSORY'::product_relation_enum")),
        sa.Column("notes", sa.Text()),
    )

    op.create_table(
        "articles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("author_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("featured_image_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("media_files.id", ondelete="SET NULL")),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("categories.id", ondelete="SET NULL")),
        sa.Column("status", article_status_enum, nullable=False, server_default=sa.text("'DRAFT'::article_status_enum")),
        sa.Column("is_featured", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("approved_for_schedule", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("scheduled_publish_at", sa.DateTime(timezone=True)),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("views_count", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
    )

    op.create_table(
        "article_translations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("article_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("articles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("language", sa.String(5), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("slug", sa.String(255), nullable=False),
        sa.Column("excerpt", sa.Text()),
        sa.Column("content_markdown", sa.Text()),
        sa.Column("content_html", sa.Text()),
        sa.Column("seo_title", sa.String(255)),
        sa.Column("seo_description", sa.Text()),
        sa.Column("seo_keywords", sa.String(500)),
        sa.Column("tsv", postgresql.TSVECTOR()),
        sa.UniqueConstraint("article_id", "language"),
        sa.UniqueConstraint("language", "slug"),
    )
    op.create_index("idx_art_trans_slug", "article_translations", ["language", "slug"])
    op.create_index("idx_art_trans_tsv", "article_translations", ["tsv"], postgresql_using="gin")

    op.create_table(
        "pages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("slug", sa.String(100), unique=True, nullable=False),
        sa.Column("is_system", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("TRUE")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
    )

    op.create_table(
        "page_translations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("page_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("pages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("language", sa.String(5), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("content_html", sa.Text()),
        sa.Column("seo_title", sa.String(255)),
        sa.Column("seo_description", sa.Text()),
        sa.UniqueConstraint("page_id", "language"),
    )

    op.create_table(
        "redirects",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("source_path", sa.String(500), unique=True, nullable=False),
        sa.Column("target_path", sa.String(500), nullable=False),
        sa.Column("http_code", sa.Integer(), nullable=False, server_default=sa.text("301")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("TRUE")),
        sa.Column("hit_count", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
        sa.CheckConstraint("http_code IN (301, 302, 307, 308)", name="chk_redirect_http_code"),
    )
    op.create_index("idx_redirects_source", "redirects", ["source_path"], postgresql_where=sa.text("is_active = TRUE"))

    op.execute(
        """
        INSERT INTO system_task_concurrency_slots (task_type, max_concurrent_slots, active_slots) VALUES
        ('ARTICLE_WRITER', 2, 0),
        ('SCHEDULED_PUBLISH', 1, 0)
        ON CONFLICT (task_type) DO NOTHING;
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_check_primary_category_not_secondary ON products;")
    op.execute("DROP FUNCTION IF EXISTS check_primary_category_not_secondary();")
    op.execute("DROP TRIGGER IF EXISTS trg_check_secondary_category_not_primary ON product_categories;")
    op.execute("DROP FUNCTION IF EXISTS check_secondary_category_not_primary();")

    op.drop_table("redirects")
    op.drop_table("page_translations")
    op.drop_table("pages")
    op.drop_table("article_translations")
    op.drop_table("articles")
    op.drop_table("product_relations")
    op.drop_table("product_documents")
    op.drop_table("product_images")
    op.drop_table("product_specification_sources")
    op.drop_table("product_specifications")
    op.drop_table("product_translations")
    op.drop_table("product_categories")
    op.drop_table("products")
    op.drop_table("brand_translations")
    op.drop_table("brands")
    op.drop_table("category_translations")
    op.drop_table("categories")
    op.drop_table("media_files")
    op.drop_table("media_folders")

    for enum_name in (
        "article_status_enum",
        "product_relation_enum",
        "extraction_method_enum",
        "spec_verification_enum",
        "product_status_enum",
    ):
        op.execute(f"DROP TYPE IF EXISTS {enum_name};")
