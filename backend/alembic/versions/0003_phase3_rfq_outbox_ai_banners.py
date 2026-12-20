"""Phase 3-5: RFQ Subsystem, Transactional Outbox, AI Task Provenance, Banners & Full-Text Search Triggers.

Revision ID: 0003_phase3_rfq_outbox
Revises: 0002_phase2_catalog
Create Date: 2026-12-06
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0003_phase3_rfq_outbox"
down_revision = "0002_phase2_catalog"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "DO $$ BEGIN CREATE TYPE rfq_status_enum AS ENUM ('NEW', 'PROCESSING', 'WAITING_FOR_INFORMATION', 'QUOTED', 'COMPLETED', 'CANCELLED'); "
        "EXCEPTION WHEN duplicate_object THEN NULL; END $$;"
    )
    op.execute(
        "DO $$ BEGIN CREATE TYPE outbox_status_enum AS ENUM ('PENDING', 'PROCESSING', 'SENT', 'FAILED', 'CANCELLED'); "
        "EXCEPTION WHEN duplicate_object THEN NULL; END $$;"
    )

    rfq_status_enum = postgresql.ENUM(
        "NEW", "PROCESSING", "WAITING_FOR_INFORMATION", "QUOTED", "COMPLETED", "CANCELLED",
        name="rfq_status_enum", create_type=False
    )
    outbox_status_enum = postgresql.ENUM(
        "PENDING", "PROCESSING", "SENT", "FAILED", "CANCELLED",
        name="outbox_status_enum", create_type=False
    )

    op.create_table(
        "rfqs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("rfq_number", sa.String(50), unique=True, nullable=False),
        sa.Column("company_name", sa.String(200), nullable=False),
        sa.Column("contact_person", sa.String(150), nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("phone", sa.String(50), nullable=False),
        sa.Column("country", sa.String(100), nullable=False, server_default=sa.text("'Vietnam'")),
        sa.Column("address", sa.Text()),
        sa.Column("customer_notes", sa.Text()),
        sa.Column("status", rfq_status_enum, nullable=False, server_default=sa.text("'NEW'::rfq_status_enum")),
        sa.Column("assigned_to_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("source_ip", sa.String(45)),
        sa.Column("user_agent", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
    )
    op.create_index("idx_rfqs_status_date", "rfqs", ["status", sa.text("created_at DESC")])
    op.create_index("idx_rfqs_email", "rfqs", ["email"])

    op.create_table(
        "rfq_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("rfq_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("rfqs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("products.id", ondelete="SET NULL")),
        sa.Column("product_name", sa.String(255), nullable=False),
        sa.Column("model", sa.String(100), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("customer_notes", sa.Text()),
        sa.Column("quoted_unit_price", sa.Numeric(15, 2)),
        sa.Column("quoted_currency", sa.String(10), server_default=sa.text("'VND'")),
        sa.CheckConstraint("quantity > 0", name="chk_rfq_item_qty_positive"),
    )
    op.create_index("idx_rfq_items_rfq", "rfq_items", ["rfq_id"])

    op.create_table(
        "rfq_notes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("rfq_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("rfqs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("author_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("note_text", sa.Text(), nullable=False),
        sa.Column("is_internal_only", sa.Boolean(), nullable=False, server_default=sa.text("TRUE")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
    )
    op.create_index("idx_rfq_notes_rfq", "rfq_notes", ["rfq_id", "created_at"])

    op.create_table(
        "rfq_status_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("rfq_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("rfqs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("from_status", rfq_status_enum),
        sa.Column("to_status", rfq_status_enum, nullable=False),
        sa.Column("changed_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("change_notes", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
    )
    op.create_index("idx_rfq_history_rfq", "rfq_status_history", ["rfq_id", "created_at"])

    op.create_table(
        "outbox_notifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("rfq_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("rfqs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("channel", sa.String(50), nullable=False),
        sa.Column("recipient", sa.String(255), nullable=False),
        sa.Column("subject", sa.String(255), nullable=False),
        sa.Column("body_html", sa.Text(), nullable=False),
        sa.Column("status", outbox_status_enum, nullable=False, server_default=sa.text("'PENDING'::outbox_status_enum")),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default=sa.text("5")),
        sa.Column("lease_generation", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("locked_until", sa.DateTime(timezone=True)),
        sa.Column("locked_by_worker", sa.String(100)),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.Text()),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
        sa.UniqueConstraint("rfq_id", "channel"),
    )
    op.create_index(
        "idx_outbox_claim",
        "outbox_notifications",
        ["status", "scheduled_at"],
        postgresql_where=sa.text("status IN ('PENDING', 'PROCESSING')"),
    )

    op.create_table(
        "ai_task_sources",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("task_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("system_tasks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("media_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("media_files.id", ondelete="SET NULL")),
        sa.Column("source_url", sa.String(500)),
        sa.Column("source_name", sa.String(255), nullable=False),
        sa.Column("extracted_text_raw", sa.Text()),
        sa.Column("file_sha256", sa.String(64)),
        sa.Column("pages_processed", postgresql.JSONB()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
    )

    op.create_table(
        "ai_task_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("task_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("system_tasks.id", ondelete="CASCADE"), unique=True, nullable=False),
        sa.Column("structured_specs", postgresql.JSONB(), nullable=False),
        sa.Column("generated_vi", postgresql.JSONB(), nullable=False),
        sa.Column("generated_en", postgresql.JSONB(), nullable=False),
        sa.Column("seo_metadata", postgresql.JSONB()),
        sa.Column("missing_fields", postgresql.JSONB()),
        sa.Column("conflicts_identified", postgresql.JSONB()),
        sa.Column("citations", postgresql.JSONB()),
        sa.Column("approved_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
    )

    op.create_table(
        "banners",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("location", sa.String(50), nullable=False, server_default=sa.text("'HOMEPAGE_HERO'")),
        sa.Column("image_id_vi", postgresql.UUID(as_uuid=True), sa.ForeignKey("media_files.id", ondelete="SET NULL")),
        sa.Column("image_id_en", postgresql.UUID(as_uuid=True), sa.ForeignKey("media_files.id", ondelete="SET NULL")),
        sa.Column("target_url", sa.String(500)),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("TRUE")),
        sa.Column("start_at", sa.DateTime(timezone=True)),
        sa.Column("end_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
    )

    op.create_table(
        "banner_translations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("banner_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("banners.id", ondelete="CASCADE"), nullable=False),
        sa.Column("language", sa.String(5), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("subtitle", sa.Text()),
        sa.Column("cta_text", sa.String(50)),
        sa.UniqueConstraint("banner_id", "language"),
    )

    # Bilingual diacritic-tolerant TSVECTOR search triggers for products & articles
    op.execute(
        """
        CREATE OR REPLACE FUNCTION update_product_translation_tsv()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.tsv := to_tsvector('simple', unaccent(coalesce(NEW.name, '') || ' ' || coalesce(NEW.short_description, '')));
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;

        CREATE TRIGGER trg_product_translations_tsv
        BEFORE INSERT OR UPDATE OF name, short_description ON product_translations
        FOR EACH ROW EXECUTE FUNCTION update_product_translation_tsv();

        CREATE OR REPLACE FUNCTION update_article_translation_tsv()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.tsv := to_tsvector('simple', unaccent(coalesce(NEW.title, '') || ' ' || coalesce(NEW.excerpt, '')));
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;

        CREATE TRIGGER trg_article_translations_tsv
        BEFORE INSERT OR UPDATE OF title, excerpt ON article_translations
        FOR EACH ROW EXECUTE FUNCTION update_article_translation_tsv();
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_article_translations_tsv ON article_translations;")
    op.execute("DROP FUNCTION IF EXISTS update_article_translation_tsv();")
    op.execute("DROP TRIGGER IF EXISTS trg_product_translations_tsv ON product_translations;")
    op.execute("DROP FUNCTION IF EXISTS update_product_translation_tsv();")

    op.drop_table("banner_translations")
    op.drop_table("banners")
    op.drop_table("ai_task_results")
    op.drop_table("ai_task_sources")
    op.drop_index("idx_outbox_claim", table_name="outbox_notifications")
    op.drop_table("outbox_notifications")
    op.drop_index("idx_rfq_history_rfq", table_name="rfq_status_history")
    op.drop_table("rfq_status_history")
    op.drop_index("idx_rfq_notes_rfq", table_name="rfq_notes")
    op.drop_table("rfq_notes")
    op.drop_index("idx_rfq_items_rfq", table_name="rfq_items")
    op.drop_table("rfq_items")
    op.drop_index("idx_rfqs_email", table_name="rfqs")
    op.drop_index("idx_rfqs_status_date", table_name="rfqs")
    op.drop_table("rfqs")

    op.execute("DROP TYPE IF EXISTS outbox_status_enum;")
    op.execute("DROP TYPE IF EXISTS rfq_status_enum;")
