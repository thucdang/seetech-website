# SEETECH Digital Platform — Database Schema & Data Dictionary

**Document Version:** 2.4.1 (Critical SQL & Concurrency Corrections Revision)  
**Date:** November 2026  
**Status:** Authoritative Production-Ready Relational Design  
**Target RDBMS:** PostgreSQL 16+ (Extensions: `uuid-ossp`, `unaccent`, `pg_trgm`)  

---

## 1. Relational Architecture & Entity-Relationship Diagram

The schema enforces strict referential integrity, relational normalization, multi-language isolation via the Translation Table pattern, deep multi-source provenance for technical specifications, atomic transactional outbox notification delivery, and durable task queue state management with cryptographic fencing tokens.

```mermaid
erDiagram
    USERS ||--o{ USER_ROLES : has
    ROLES ||--o{ USER_ROLES : assigned
    ROLES ||--o{ ROLE_PERMISSIONS : grants
    PERMISSIONS ||--o{ ROLE_PERMISSIONS : contains
    USERS ||--o{ AUDIT_LOGS : performs
    USERS ||--o{ RFQS : manages
    USERS ||--o{ RFQ_STATUS_HISTORY : transitions
    USERS ||--o{ PRODUCT_SPECIFICATIONS : verifies
    USERS ||--o{ PRODUCT_SPECIFICATION_SOURCES : audits

    CATEGORIES ||--o{ CATEGORIES : parent_child
    CATEGORIES ||--o{ CATEGORY_TRANSLATIONS : localized
    CATEGORIES ||--o{ PRODUCTS : primary_category_for
    CATEGORIES ||--o{ PRODUCT_CATEGORIES : secondary_category_for
    
    BRANDS ||--o{ BRAND_TRANSLATIONS : localized
    BRANDS ||--o{ PRODUCTS : manufactures
    
    PRODUCTS ||--o{ PRODUCT_TRANSLATIONS : localized
    PRODUCTS ||--o{ PRODUCT_CATEGORIES : secondary_categories
    PRODUCTS ||--o{ PRODUCT_SPECIFICATIONS : has_canonical_specs
    PRODUCTS ||--o{ PRODUCT_IMAGES : displays
    PRODUCTS ||--o{ PRODUCT_DOCUMENTS : attaches
    PRODUCTS ||--o{ PRODUCT_RELATIONS : source_relation
    PRODUCTS ||--o{ RFQ_ITEMS : quoted_in
    
    PRODUCT_SPECIFICATIONS ||--|{ PRODUCT_SPECIFICATION_SOURCES : derived_from
    
    MEDIA_FOLDERS ||--o{ MEDIA_FOLDERS : subfolders
    MEDIA_FOLDERS ||--o{ MEDIA_FILES : stores
    MEDIA_FILES ||--o{ PRODUCT_IMAGES : references
    MEDIA_FILES ||--o{ PRODUCT_DOCUMENTS : references
    MEDIA_FILES ||--o{ PRODUCT_SPECIFICATION_SOURCES : cited_by
    
    RFQS ||--|{ RFQ_ITEMS : contains
    RFQS ||--o{ RFQ_NOTES : internal_notes
    RFQS ||--o{ RFQ_STATUS_HISTORY : tracks_history
    RFQS ||--o{ OUTBOX_NOTIFICATIONS : enqueues_emails
    
    ARTICLES ||--o{ ARTICLE_TRANSLATIONS : localized
    PAGES ||--o{ PAGE_TRANSLATIONS : localized
    BANNERS ||--o{ BANNER_TRANSLATIONS : localized
    
    SYSTEM_TASKS ||--o{ AI_TASK_SOURCES : processes_sources
    SYSTEM_TASKS ||--o{ AI_TASK_RESULTS : outputs_results
```

---

## 2. Core Conventions & Data Integrity Rules

- **Primary Keys:** UUID v4 (`uuid DEFAULT gen_random_uuid()`) across all entities.
- **Reference Numbers:** Human-readable sequential transaction IDs (`rfq_number` format: `RFQ-YYYYMM-XXXX`).
- **Timestamps:** `TIMESTAMP WITH TIME ZONE` (`TIMESTAMPTZ`) in UTC throughout.
- **Audit Columns:** Every major entity includes `created_at` and `updated_at` defaults using `clock_timestamp()`.
- **Soft Deletion:** Business entities (`products`, `categories`, `brands`, `articles`) utilize `deleted_at TIMESTAMPTZ NULL`. Active queries default to `WHERE deleted_at IS NULL`.
- **Authoritative Primary Category Rule:** `products.primary_category_id` is the **single authoritative source of truth**. Protected by bi-directional triggers and global locking hierarchy (`products` row lock acquired first before modifying `product_categories`).
- **Fencing Token Mechanism:** Background tasks and outbox notifications track a monotonically increasing `lease_generation BIGINT`. Every lease renewal, heartbeat, checkpoint write, and task completion strictly requires matching the current generation to prevent zombie worker overwrites.

---

## 3. Entity Definitions & DDL Specifications

### 3.1 Identity, Access Control & Auditing

#### `users`
System administrators, catalog editors, and sales engineers.
```sql
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) NOT NULL UNIQUE,
    hashed_password VARCHAR(255) NOT NULL,
    full_name VARCHAR(150) NOT NULL,
    phone VARCHAR(50),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    is_superuser BOOLEAN NOT NULL DEFAULT FALSE,
    token_version INT NOT NULL DEFAULT 1, -- Incremented on password reset or token reuse to invalidate refresh families
    last_login_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX idx_users_email ON users(email);
```

#### `roles`, `permissions`, and Join Tables
```sql
CREATE TABLE roles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code VARCHAR(50) NOT NULL UNIQUE, -- 'SUPER_ADMIN', 'CATALOG_EDITOR', 'SALES_ENGINEER', 'CONTENT_WRITER'
    name VARCHAR(100) NOT NULL,
    description TEXT,
    is_system BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE permissions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code VARCHAR(100) NOT NULL UNIQUE, -- 'catalog:create', 'catalog:verify_specs', 'rfq:manage', 'ai_studio:run'
    module VARCHAR(50) NOT NULL,
    description TEXT
);

CREATE TABLE user_roles (
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role_id UUID NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
    PRIMARY KEY (user_id, role_id)
);

CREATE TABLE role_permissions (
    role_id UUID NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
    permission_id UUID NOT NULL REFERENCES permissions(id) ON DELETE CASCADE,
    PRIMARY KEY (role_id, permission_id)
);
```

#### `audit_logs`
Immutable record of all administrative modifications.
```sql
CREATE TABLE audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    action VARCHAR(100) NOT NULL, -- 'PRODUCT_CREATE', 'SPEC_VERIFIED', 'RFQ_STATUS_CHANGE', 'TASK_RETRY'
    entity_type VARCHAR(100) NOT NULL,
    entity_id VARCHAR(100) NOT NULL,
    ip_address VARCHAR(45),
    user_agent TEXT,
    payload_before JSONB,
    payload_after JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX idx_audit_logs_user_action ON audit_logs(user_id, action, created_at DESC);
CREATE INDEX idx_audit_logs_entity ON audit_logs(entity_type, entity_id);
```

---

### 3.2 Media Management & Protection

#### `media_folders` & `media_files`
Centralized asset library supporting WebP conversions, dimensions, usage tracking, and access tiers.
```sql
CREATE TABLE media_folders (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    parent_id UUID REFERENCES media_folders(id) ON DELETE CASCADE,
    name VARCHAR(100) NOT NULL,
    path VARCHAR(500) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE media_files (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    folder_id UUID REFERENCES media_folders(id) ON DELETE SET NULL,
    filename VARCHAR(255) NOT NULL,
    original_filename VARCHAR(255) NOT NULL,
    mime_type VARCHAR(100) NOT NULL, -- 'image/webp', 'application/pdf', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    file_size_bytes BIGINT NOT NULL,
    storage_path VARCHAR(500) NOT NULL,
    public_url VARCHAR(500) NOT NULL,
    file_sha256 VARCHAR(64),
    width INT,
    height INT,
    usage_count INT NOT NULL DEFAULT 0,
    is_public BOOLEAN NOT NULL DEFAULT TRUE, -- FALSE for internal datasheets / price lists / quotation drafts
    alt_vi VARCHAR(255),
    alt_en VARCHAR(255),
    caption_vi TEXT,
    caption_en TEXT,
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX idx_media_files_folder ON media_files(folder_id);
CREATE INDEX idx_media_files_mime ON media_files(mime_type);
CREATE INDEX idx_media_files_hash ON media_files(file_sha256);
CREATE INDEX idx_media_files_public ON media_files(is_public);
```

---

### 3.3 Catalog: Categories, Brands & Products (Bi-Directional Integrity)

#### `categories` & `category_translations`
Hierarchical product categories supporting multi-tier navigation.
```sql
CREATE TABLE categories (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    parent_id UUID REFERENCES categories(id) ON DELETE CASCADE,
    image_id UUID REFERENCES media_files(id) ON DELETE SET NULL,
    sort_order INT NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    deleted_at TIMESTAMPTZ
);

CREATE TABLE category_translations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    category_id UUID NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
    language VARCHAR(5) NOT NULL, -- 'vi' or 'en'
    name VARCHAR(200) NOT NULL,
    slug VARCHAR(200) NOT NULL,
    description TEXT,
    seo_title VARCHAR(255),
    seo_description TEXT,
    UNIQUE (category_id, language),
    UNIQUE (language, slug)
);
CREATE INDEX idx_cat_trans_slug ON category_translations(language, slug);
```

#### `brands` & `brand_translations`
Authorized manufacturer partners (Sony, Blackmagic Design, NewTek, Canon, Panasonic, Teradek, Hollyland, etc.).
```sql
CREATE TABLE brands (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    logo_id UUID REFERENCES media_files(id) ON DELETE SET NULL,
    website_url VARCHAR(255),
    country_of_origin VARCHAR(100),
    sort_order INT NOT NULL DEFAULT 0,
    is_featured BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    deleted_at TIMESTAMPTZ
);

CREATE TABLE brand_translations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    brand_id UUID NOT NULL REFERENCES brands(id) ON DELETE CASCADE,
    language VARCHAR(5) NOT NULL,
    name VARCHAR(150) NOT NULL,
    slug VARCHAR(150) NOT NULL,
    description TEXT,
    seo_title VARCHAR(255),
    seo_description TEXT,
    UNIQUE (brand_id, language),
    UNIQUE (language, slug)
);
CREATE INDEX idx_brand_trans_slug ON brand_translations(language, slug);
```

#### `products`, `product_categories` & Bi-Directional Primary Category Integrity
```sql
CREATE TYPE product_status_enum AS ENUM (
    'DRAFT', 
    'IN_REVIEW', 
    'PUBLISHED', 
    'ARCHIVED', 
    'DISCONTINUED'
);

CREATE TABLE products (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    brand_id UUID NOT NULL REFERENCES brands(id) ON DELETE RESTRICT,
    -- Single Authoritative Primary Category (Guaranteed on every product, cannot be silently deleted)
    primary_category_id UUID NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    model VARCHAR(100) NOT NULL, -- e.g. 'PXW-Z280', 'ATEM Constellation 8K'
    sku VARCHAR(100) UNIQUE,
    main_image_id UUID REFERENCES media_files(id) ON DELETE SET NULL,
    status product_status_enum NOT NULL DEFAULT 'DRAFT',
    is_featured BOOLEAN NOT NULL DEFAULT FALSE,
    is_discontinued BOOLEAN NOT NULL DEFAULT FALSE,
    sort_order INT NOT NULL DEFAULT 0,
    views_count BIGINT NOT NULL DEFAULT 0,
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    updated_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    deleted_at TIMESTAMPTZ
);
CREATE INDEX idx_products_brand ON products(brand_id) WHERE deleted_at IS NULL;
CREATE INDEX idx_products_primary_cat ON products(primary_category_id) WHERE deleted_at IS NULL;
CREATE INDEX idx_products_status ON products(status) WHERE deleted_at IS NULL;
CREATE INDEX idx_products_model ON products(model);

-- Secondary / Supplementary Categories Only
CREATE TABLE product_categories (
    product_id UUID NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    category_id UUID NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    sort_order INT NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (product_id, category_id)
);
CREATE INDEX idx_product_categories_cat ON product_categories(category_id);

-- =============================================================================
-- BI-DIRECTIONAL INTEGRITY TRIGGERS FOR CATEGORY RELATIONSHIPS
-- =============================================================================

-- Path 1: Prevent inserting/updating product_categories where category_id == products.primary_category_id
CREATE OR REPLACE FUNCTION check_secondary_category_not_primary()
RETURNS TRIGGER AS $$
BEGIN
    -- Acquire exclusive row lock on product to serialize against concurrent category mutations
    PERFORM 1 FROM products WHERE id = NEW.product_id FOR UPDATE;

    IF EXISTS (
        SELECT 1 FROM products 
        WHERE id = NEW.product_id AND primary_category_id = NEW.category_id
    ) THEN
        RAISE EXCEPTION 'Integrity violation: Category % is already the primary category for product %', NEW.category_id, NEW.product_id
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_check_secondary_category_not_primary
BEFORE INSERT OR UPDATE ON product_categories
FOR EACH ROW EXECUTE FUNCTION check_secondary_category_not_primary();

-- Path 2: Prevent updating products.primary_category_id to a category already in product_categories
CREATE OR REPLACE FUNCTION check_primary_category_not_secondary()
RETURNS TRIGGER AS $$
BEGIN
    -- Only evaluate if primary_category_id has changed
    IF NEW.primary_category_id IS DISTINCT FROM OLD.primary_category_id THEN
        IF EXISTS (
            SELECT 1 FROM product_categories 
            WHERE product_id = NEW.id AND category_id = NEW.primary_category_id
        ) THEN
            RAISE EXCEPTION 'Integrity violation: Cannot set primary category to % because it already exists as a secondary category for product %', NEW.primary_category_id, NEW.id
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_check_primary_category_not_secondary
BEFORE UPDATE OF primary_category_id ON products
FOR EACH ROW EXECUTE FUNCTION check_primary_category_not_secondary();

CREATE TABLE product_translations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    product_id UUID NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    language VARCHAR(5) NOT NULL, -- 'vi' or 'en'
    name VARCHAR(255) NOT NULL,
    slug VARCHAR(255) NOT NULL,
    short_description TEXT,
    long_description TEXT,
    features JSONB,
    applications JSONB,
    package_contents JSONB,
    seo_title VARCHAR(255),
    seo_description TEXT,
    seo_keywords VARCHAR(500),
    tsv TSVECTOR,
    UNIQUE (product_id, language),
    UNIQUE (language, slug)
);
CREATE INDEX idx_prod_trans_slug ON product_translations(language, slug);
CREATE INDEX idx_prod_trans_tsv ON product_translations USING GIN(tsv);
```

#### `product_specifications` & `product_specification_sources` (Multi-Source Provenance)
```sql
CREATE TYPE spec_verification_enum AS ENUM (
    'REQUIRES_VERIFICATION', -- MANDATORY DEFAULT for all AI extracted values
    'VERIFIED',              -- Human editor has audited and signed off
    'REJECTED',              -- Discarded by editor
    'CONFLICT_DETECTED',     -- Discrepancies between multiple sources
    'NOT_SPECIFIED'          -- Verified as omitted by manufacturer
);

CREATE TYPE extraction_method_enum AS ENUM (
    'MANUAL_ENTRY',      -- Entered directly by human editor
    'AI_EXTRACTION',     -- Extracted verbatim from text/table by AI
    'AI_INFERRED'        -- Synthesized/calculated from context
);

CREATE TABLE product_specifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    product_id UUID NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    group_name VARCHAR(100) NOT NULL,
    spec_key VARCHAR(150) NOT NULL,
    spec_value TEXT NOT NULL, -- Canonical approved displayed value
    unit VARCHAR(30),
    sort_order INT NOT NULL DEFAULT 0,
    is_highlight BOOLEAN NOT NULL DEFAULT FALSE,
    verification_status spec_verification_enum NOT NULL DEFAULT 'REQUIRES_VERIFICATION',
    conflict_detected BOOLEAN NOT NULL DEFAULT FALSE,
    verified_by UUID REFERENCES users(id) ON DELETE SET NULL,
    verified_at TIMESTAMPTZ,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX idx_product_specs_prod ON product_specifications(product_id, group_name, sort_order);
CREATE INDEX idx_product_specs_status ON product_specifications(verification_status);
CREATE INDEX idx_product_specs_conflict ON product_specifications(conflict_detected) WHERE conflict_detected = TRUE;

CREATE TABLE product_specification_sources (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    specification_id UUID NOT NULL REFERENCES product_specifications(id) ON DELETE CASCADE,
    source_document_id UUID REFERENCES media_files(id) ON DELETE SET NULL,
    source_url VARCHAR(500),
    source_page_number INT,
    source_section VARCHAR(200),
    original_source_text TEXT NOT NULL, -- Verbatim quote from source document
    extracted_value TEXT NOT NULL,       -- Raw parsed value from this source
    document_version VARCHAR(50),       -- e.g. 'Rev 3.1', 'v1.0.2'
    document_date DATE,
    confidence_score NUMERIC(3, 2),
    extraction_method extraction_method_enum NOT NULL DEFAULT 'AI_EXTRACTION',
    extracted_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    verification_status spec_verification_enum NOT NULL DEFAULT 'REQUIRES_VERIFICATION',
    verified_by UUID REFERENCES users(id) ON DELETE SET NULL,
    verified_at TIMESTAMPTZ,
    review_notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX idx_spec_sources_spec ON product_specification_sources(specification_id);
CREATE INDEX idx_spec_sources_doc ON product_specification_sources(source_document_id);
CREATE INDEX idx_spec_sources_status ON product_specification_sources(verification_status);
```

#### `product_images`, `product_documents` & `product_relations`
```sql
CREATE TABLE product_images (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    product_id UUID NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    media_id UUID NOT NULL REFERENCES media_files(id) ON DELETE CASCADE,
    sort_order INT NOT NULL DEFAULT 0,
    is_primary BOOLEAN NOT NULL DEFAULT FALSE,
    caption_vi VARCHAR(255),
    caption_en VARCHAR(255)
);
CREATE INDEX idx_product_images ON product_images(product_id, sort_order);

CREATE TABLE product_documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    product_id UUID NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    media_id UUID NOT NULL REFERENCES media_files(id) ON DELETE CASCADE,
    document_type VARCHAR(50) NOT NULL, -- 'DATASHEET', 'MANUAL', 'BROCHURE', 'CAD_DRAWING', 'FIRMWARE_NOTES'
    title_vi VARCHAR(200) NOT NULL,
    title_en VARCHAR(200) NOT NULL,
    sort_order INT NOT NULL DEFAULT 0
);
CREATE INDEX idx_product_docs ON product_documents(product_id);

CREATE TYPE product_relation_enum AS ENUM (
    'ACCESSORY',    -- Viewfinder, Battery plate, Lens mount adapter
    'COMPATIBLE',   -- Remote control panel, Matrix switcher, Tally box
    'ALTERNATIVE'   -- Predecessor, successor, or tier variant
);

CREATE TABLE product_relations (
    product_id UUID NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    related_product_id UUID NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    relation_type product_relation_enum NOT NULL DEFAULT 'ACCESSORY',
    notes TEXT,
    PRIMARY KEY (product_id, related_product_id, relation_type)
);
CREATE INDEX idx_product_relations_target ON product_relations(related_product_id);
```

---

### 3.4 Request for Quotation (RFQ) & Transactional Outbox Subsystem

```sql
CREATE TYPE rfq_status_enum AS ENUM (
    'NEW', 
    'PROCESSING', 
    'WAITING_FOR_INFORMATION', 
    'QUOTED', 
    'COMPLETED', 
    'CANCELLED'
);

CREATE TABLE rfqs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    rfq_number VARCHAR(50) NOT NULL UNIQUE, -- 'RFQ-202611-0042'
    company_name VARCHAR(200) NOT NULL,
    contact_person VARCHAR(150) NOT NULL,
    email VARCHAR(255) NOT NULL,
    phone VARCHAR(50) NOT NULL,
    country VARCHAR(100) NOT NULL DEFAULT 'Vietnam',
    address TEXT,
    customer_notes TEXT,
    status rfq_status_enum NOT NULL DEFAULT 'NEW',
    assigned_to_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    source_ip VARCHAR(45),
    user_agent TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX idx_rfqs_status_date ON rfqs(status, created_at DESC);
CREATE INDEX idx_rfqs_email ON rfqs(email);

CREATE TABLE rfq_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    rfq_id UUID NOT NULL REFERENCES rfqs(id) ON DELETE CASCADE,
    product_id UUID REFERENCES products(id) ON DELETE SET NULL,
    product_name VARCHAR(255) NOT NULL,
    model VARCHAR(100) NOT NULL,
    quantity INT NOT NULL DEFAULT 1 CHECK (quantity > 0),
    customer_notes TEXT,
    quoted_unit_price NUMERIC(15, 2),
    quoted_currency VARCHAR(10) DEFAULT 'VND'
);
CREATE INDEX idx_rfq_items_rfq ON rfq_items(rfq_id);

CREATE TABLE rfq_notes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    rfq_id UUID NOT NULL REFERENCES rfqs(id) ON DELETE CASCADE,
    author_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    note_text TEXT NOT NULL,
    is_internal_only BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX idx_rfq_notes_rfq ON rfq_notes(rfq_id, created_at);

CREATE TABLE rfq_status_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    rfq_id UUID NOT NULL REFERENCES rfqs(id) ON DELETE CASCADE,
    from_status rfq_status_enum,
    to_status rfq_status_enum NOT NULL,
    changed_by UUID REFERENCES users(id) ON DELETE SET NULL,
    change_notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX idx_rfq_history_rfq ON rfq_status_history(rfq_id, created_at);

-- Transactional Outbox Table for Bulletproof Notification Delivery
CREATE TYPE outbox_status_enum AS ENUM (
    'PENDING', 
    'PROCESSING', 
    'SENT', 
    'FAILED', 
    'CANCELLED'
);

CREATE TABLE outbox_notifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    rfq_id UUID NOT NULL REFERENCES rfqs(id) ON DELETE CASCADE,
    channel VARCHAR(50) NOT NULL, -- 'EMAIL_CUSTOMER_CONFIRMATION', 'EMAIL_STAFF_ALERT'
    recipient VARCHAR(255) NOT NULL,
    subject VARCHAR(255) NOT NULL,
    body_html TEXT NOT NULL,
    status outbox_status_enum NOT NULL DEFAULT 'PENDING',
    attempts INT NOT NULL DEFAULT 0,
    max_attempts INT NOT NULL DEFAULT 5,
    lease_generation BIGINT NOT NULL DEFAULT 0, -- Fencing token
    locked_until TIMESTAMPTZ,
    locked_by_worker VARCHAR(100),
    last_attempt_at TIMESTAMPTZ,
    last_error TEXT,
    scheduled_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    sent_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (rfq_id, channel)
);
CREATE INDEX idx_outbox_claim ON outbox_notifications(status, scheduled_at) 
WHERE status IN ('PENDING', 'PROCESSING');
```

---

### 3.5 Durable PostgreSQL Background Task Engine with Fencing Tokens (`system_tasks`)

> [!IMPORTANT]
> **Inviolable Global Lock Ordering Protocol & Atomic Slot Invariants (v2.4.1):**
> 1. **Lock Hierarchy:** All operations accessing both `system_task_concurrency_slots` and `system_tasks` MUST acquire locks in the strict hierarchy:
>    $$\text{system\_task\_concurrency\_slots (FOR UPDATE)} \longrightarrow \text{system\_tasks (id ASC)}$$
> 2. **Atomic Single-Statement Slot Decrement (P0-1):** Exit transitions (Completion, Retry, Failure, Shutdown) execute via a single CTE joining `system_task_concurrency_slots` directly to the `RETURNING` set of `system_tasks`. A slot is released *if and only if* exactly 1 task row was modified under a valid `lease_generation`.
> 3. **State-Differentiating Cancellation (P0-2):** Admin cancellation captures `previous_status`. Decrements slot *only if* `previous_status == 'PROCESSING'`. Cancelling `PENDING` tasks preserves slot counters.
> 4. **Startup Leader Election (P0-3):** 4 Uvicorn workers serialize startup reconciliation via PostgreSQL transaction advisory lock `pg_try_advisory_xact_lock(hashtext('seetech_worker_startup_leader'))`.

```sql
CREATE TYPE task_status_enum AS ENUM (
    'PENDING', 
    'PROCESSING', 
    'COMPLETED', 
    'FAILED', 
    'CANCELLED'
);

CREATE TABLE system_tasks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    task_type VARCHAR(100) NOT NULL, -- 'AI_PRODUCT_RESEARCH', 'PDF_CHUNK_EXTRACTION', 'EXCEL_CATALOG_IMPORT'
    payload JSONB NOT NULL,
    status task_status_enum NOT NULL DEFAULT 'PENDING',
    attempts INT NOT NULL DEFAULT 0,
    max_attempts INT NOT NULL DEFAULT 3,
    backoff_base_seconds INT NOT NULL DEFAULT 30,
    scheduled_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    
    -- Fencing Token & Lease Governance
    lease_generation BIGINT NOT NULL DEFAULT 0, -- Increments monotonically on each claim/renewal
    locked_until TIMESTAMPTZ,                   -- Lease expiration boundary
    locked_by_worker VARCHAR(100),              -- Worker instance identifier
    last_heartbeat TIMESTAMPTZ,                 -- Heartbeat timestamp
    
    -- Execution Progress & Checkpoint State
    progress_percentage INT NOT NULL DEFAULT 0,
    current_stage VARCHAR(100),
    checkpoint_data JSONB,                      -- Checkpoints processed pages/batches
    result JSONB,
    last_error TEXT,
    idempotency_key VARCHAR(255) UNIQUE,
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ
);
CREATE INDEX idx_system_tasks_claim ON system_tasks (status, scheduled_at) 
WHERE status IN ('PENDING', 'PROCESSING');
CREATE INDEX idx_system_tasks_lease ON system_tasks (status, locked_until) 
WHERE status = 'PROCESSING';
CREATE INDEX idx_system_tasks_type_date ON system_tasks (task_type, created_at DESC);

-- Concurrency Slot Governance Table (Enforces global task type limits across all Uvicorn workers)
CREATE TABLE system_task_concurrency_slots (
    task_type VARCHAR(100) PRIMARY KEY,
    max_concurrent_slots INT NOT NULL DEFAULT 2, -- e.g. max 2 PDF extractions simultaneously
    active_slots INT NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT chk_active_slots_bounds CHECK (active_slots >= 0 AND active_slots <= max_concurrent_slots)
);

INSERT INTO system_task_concurrency_slots (task_type, max_concurrent_slots, active_slots) VALUES
('AI_PRODUCT_RESEARCH', 2, 0),
('PDF_CHUNK_EXTRACTION', 2, 0),
('EXCEL_CATALOG_IMPORT', 1, 0)
ON CONFLICT (task_type) DO NOTHING;

CREATE TABLE ai_task_sources (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    task_id UUID NOT NULL REFERENCES system_tasks(id) ON DELETE CASCADE,
    media_id UUID REFERENCES media_files(id) ON DELETE SET NULL,
    source_url VARCHAR(500),
    source_name VARCHAR(255) NOT NULL,
    extracted_text_raw TEXT,
    file_sha256 VARCHAR(64),
    pages_processed JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE ai_task_results (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    task_id UUID NOT NULL UNIQUE REFERENCES system_tasks(id) ON DELETE CASCADE,
    structured_specs JSONB NOT NULL, 
    generated_vi JSONB NOT NULL,     
    generated_en JSONB NOT NULL,
    seo_metadata JSONB,              
    missing_fields JSONB,            
    conflicts_identified JSONB,      
    citations JSONB,                 
    approved_by UUID REFERENCES users(id) ON DELETE SET NULL,
    approved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
```

---

### 3.6 Editorial Articles & Content Pages

```sql
CREATE TYPE article_status_enum AS ENUM (
    'DRAFT', 
    'IN_REVIEW', 
    'PUBLISHED', 
    'ARCHIVED'
);

CREATE TABLE articles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    author_id UUID REFERENCES users(id) ON DELETE SET NULL,
    featured_image_id UUID REFERENCES media_files(id) ON DELETE SET NULL,
    category_id UUID REFERENCES categories(id) ON DELETE SET NULL,
    status article_status_enum NOT NULL DEFAULT 'DRAFT',
    is_featured BOOLEAN NOT NULL DEFAULT FALSE,
    published_at TIMESTAMPTZ,
    views_count BIGINT NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    deleted_at TIMESTAMPTZ
);
CREATE INDEX idx_articles_status ON articles(status) WHERE deleted_at IS NULL;

CREATE TABLE article_translations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    article_id UUID NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    language VARCHAR(5) NOT NULL,
    title VARCHAR(255) NOT NULL,
    slug VARCHAR(255) NOT NULL,
    excerpt TEXT,
    content_markdown TEXT,
    content_html TEXT,
    seo_title VARCHAR(255),
    seo_description TEXT,
    seo_keywords VARCHAR(500),
    tsv TSVECTOR,
    UNIQUE (article_id, language),
    UNIQUE (language, slug)
);
CREATE INDEX idx_art_trans_slug ON article_translations(language, slug);
CREATE INDEX idx_art_trans_tsv ON article_translations USING GIN(tsv);

CREATE TABLE pages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slug VARCHAR(100) NOT NULL UNIQUE,
    is_system BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE page_translations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    page_id UUID NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
    language VARCHAR(5) NOT NULL,
    title VARCHAR(200) NOT NULL,
    content_html TEXT,
    seo_title VARCHAR(255),
    seo_description TEXT,
    UNIQUE (page_id, language)
);

CREATE TABLE banners (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    location VARCHAR(50) NOT NULL DEFAULT 'HOMEPAGE_HERO',
    image_id_vi UUID REFERENCES media_files(id) ON DELETE SET NULL,
    image_id_en UUID REFERENCES media_files(id) ON DELETE SET NULL,
    target_url VARCHAR(500),
    sort_order INT NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    start_at TIMESTAMPTZ,
    end_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE banner_translations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    banner_id UUID NOT NULL REFERENCES banners(id) ON DELETE CASCADE,
    language VARCHAR(5) NOT NULL,
    title VARCHAR(200) NOT NULL,
    subtitle TEXT,
    cta_text VARCHAR(50),
    UNIQUE (banner_id, language)
);
```

---

### 3.7 Legacy Migration Redirects & System Settings

```sql
CREATE TABLE redirects (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_path VARCHAR(500) NOT NULL UNIQUE,
    target_path VARCHAR(500) NOT NULL,
    http_code INT NOT NULL DEFAULT 301 CHECK (http_code IN (301, 302, 307, 308)),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    hit_count BIGINT NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX idx_redirects_source ON redirects(source_path) WHERE is_active = TRUE;

CREATE TABLE system_settings (
    key VARCHAR(100) PRIMARY KEY,
    value JSONB NOT NULL,
    description TEXT,
    is_public BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
```
