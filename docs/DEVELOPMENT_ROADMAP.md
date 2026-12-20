# SEETECH Digital Platform — Development Roadmap & Implementation Milestones

**Document Version:** 2.4.1 (Critical SQL & Concurrency Corrections Revision)  
**Date:** November 2026  
**Status:** Authoritative Implementation Schedule  

---

## 1. Cohesive Delivery Strategy

The revised roadmap unites the **CMS Core**, **AI Content Studio**, and **Durable PostgreSQL Task Engine with Fencing Tokens** from Day 1. Data models for products, technical specifications, multi-source citations, and task leases are designed together, ensuring that human-entered data and AI-extracted data share the exact same verification pipeline, citation tracking, and bilingual localization framework.

Features are delivered in gate-controlled incremental phases with strict acceptance criteria:

```mermaid
flowchart LR
    P0["Phase 0<br/>Validation & Docs"] --> P1["Phase 1<br/>Foundation & Task Engine"]
    P1 --> P2["Phase 2<br/>CMS & Multi-Source Specs"]
    P2 --> P3["Phase 3<br/>Public Showroom & RFQ Basket"]
    P3 --> P4["Phase 4<br/>AI Studio & Chunked Extraction"]
    P4 --> P5["Phase 5<br/>RFQ Outbox & Excel Ops"]
    P5 --> P6["Phase 6<br/>Legacy Migration & SEO"]
    P6 --> P7["Phase 7<br/>Staging Audit & VPS Launch"]
```

---

## 2. Detailed Phase Specifications & Acceptance Criteria

### Phase 0: Project Analysis, Architecture Validation & Planning (Completed)
- **Primary Objective:** Rigorously validate the architecture, eliminate all technical risks, establish global database lock ordering protocol, design durable PostgreSQL background task execution with fencing tokens and atomic slot accounting, establish multi-source specification provenance, enforce bi-directional category data integrity, design the transactional outbox pattern, and specify scalable chunked PDF processing.
- **Key Deliverables:**
  - `docs/ARCHITECTURE_REVIEW.md`
  - `docs/PHASE_0_FINAL_VALIDATION.md`
  - `docs/PHASE_0_REMAINING_RISKS.md`
  - `docs/PHASE_0_V2_4_1_TECHNICAL_CORRECTIONS.md`
  - `docs/PHASE_0_V2_4_1_TEST_MATRIX.md`
  - `docs/PHASE_0_V2_4_1_FINAL_AUDIT_REPORT.md`
  - Fully synchronized documentation suite across all canonical files.
  - Simplified `.env.example` with zero Redis dependencies.
- **Acceptance Criteria:** Architectural sign-off and all review items validated with explicit accepted risks. Gate 0 database concurrency test suite defined.

---

### Phase 1: Foundational Infrastructure, Durable Task Engine & Application Skeleton
- **Primary Objective:** Build the unified containerized skeleton connecting Next.js, FastAPI, PostgreSQL, and the embedded `asyncio` durable task runner with fencing tokens.
- **Key Deliverables:**
  - Streamlined `docker-compose.yml` (Nginx, Next.js, FastAPI with 4 Uvicorn workers, PostgreSQL).
  - Backend project scaffold:
    - FastAPI app initialization, CORS allowlist, global error handling.
    - SQLAlchemy 2.0 async engine and session management (pool size 5+5 per worker).
    - Alembic migration environment with initial RBAC tables (`users`, `roles`, `permissions`, `audit_logs`).
    - Seed script for default Super Admin and standard role matrix.
    - JWT authentication, refresh token rotation, and reuse detection.
    - **Durable Task Engine:** Implementation of `system_tasks`, `system_task_concurrency_slots`, and `TaskRunner` polling loop utilizing `SELECT ... FOR UPDATE SKIP LOCKED`, monotonic `lease_generation`, and 15s heartbeats.
  - Frontend project scaffold:
    - Next.js 15 App Router setup with TypeScript and Tailwind CSS.
    - Bilingual routing middleware (`/vi` and `/en`).
    - Base layout shells: Public Showroom Layout vs. Admin CMS Layout.
  - Health check endpoints (`/api/v1/health/liveness`, `/api/v1/health/readiness`).
- **Acceptance Criteria & Test Gates:**
  - Automated tests pass for password hashing, JWT generation, and refresh token reuse detection.
  - **Fencing Token Test:** Worker A claims task with generation 1; Worker B claims with generation 2; Worker A's subsequent commit is rejected (`0 rows updated`).
  - **Lease Expiration Test:** A task with an expired lease is automatically reclaimed by another worker without data corruption.
  - Database connectivity verified with clean Alembic migration run.
  - Localized routes `/vi` and `/en` render without hydration errors.

---

### Phase 2: CMS Core & Multi-Source Specification Ingestion
- **Primary Objective:** Deliver the product catalog backend, bi-directional category integrity, media library, and the multi-source specification provenance tables.
- **Key Deliverables:**
  - Database migrations for:
    - `categories`, `category_translations`
    - `brands`, `brand_translations`
    - `products`, `product_translations`, `product_categories`
    - `product_specifications` (canonical approved table)
    - `product_specification_sources` (multi-source evidence with verbatim excerpts)
    - `product_images`, `product_documents`, `product_relations`
    - `media_folders`, `media_files`
  - Bi-Directional Database Triggers:
    - `trg_check_secondary_category_not_primary` on `product_categories`.
    - `trg_check_primary_category_not_secondary` on `products`.
    - `ON DELETE RESTRICT` on both foreign key relationships.
  - Backend REST CRUD endpoints with Pydantic v2 schemas and product row locking (`FOR UPDATE`).
  - Media Library module:
    - File upload with magic-byte verification, WebP conversion, and dimension extraction.
    - Folder hierarchy, bilingual alt text, and protected media access via Nginx `X-Accel-Redirect`.
  - Bulk catalog import/export engine (CSV & Excel `.xlsx`).
  - CMS Administrative UI:
    - Data tables with search, multi-column sort, and status badges.
    - Product editor with primary category selector + secondary categories multi-select.
    - Categorized technical specification manager showing canonical values and supporting sources modal.
    - Side-by-side bilingual editor (Vietnamese and English).
    - Lifecycle status workflow (`DRAFT` $\to$ `IN_REVIEW` $\to$ `PUBLISHED` $\to$ `ARCHIVED` $\to$ `DISCONTINUED`).
- **Acceptance Criteria & Test Gates:**
  - **Category Test 1:** Adding a secondary category equal to primary is rejected by trigger.
  - **Category Test 2:** Changing primary category to an existing secondary category is rejected by trigger.
  - **Category Test 3:** Concurrent category updates are serialized via `SELECT ... FOR UPDATE` on product row.
  - **Category Test 4:** Deleting a category referenced as primary or secondary fails with foreign key violation (`RESTRICT`).
  - **Category Test 5:** Atomic replacement of primary and secondary categories within a single transaction succeeds cleanly.
  - Ingesting two differing values for the same specification correctly flags `conflict_detected = TRUE` and status `CONFLICT_DETECTED`.

---

### Phase 3: Public Corporate Website & Quotation Basket
- **Primary Objective:** Deliver the high-impact broadcast technology digital showroom with responsive design and the client-side RFQ quotation assembly drawer.
- **Key Deliverables:**
  - Public Showroom Pages:
    - Homepage: Hero banner, brand marquee, featured broadcast workflows, category tiles.
    - Product Catalog: Multi-faceted filtering (brand, category, specs), full-text search with Vietnamese diacritic tolerance.
    - Product Detail Page: High-res gallery, grouped specifications, downloadable PDFs, accessory/alternative product links.
    - Editorial Pages: About Seetech, Solutions (12G-SDI, NDI, SMPTE ST 2110), Articles, Contact.
  - Client Quotation Basket:
    - Zustand store with local storage persistence.
    - Floating quotation drawer accessible across all catalog pages.
    - Quantity adjusters, item removal, and project scope notes.
- **Acceptance Criteria:**
  - Google Lighthouse score $\ge 90$ across Performance, SEO, and Best Practices.
  - Adding products across multiple pages preserves quotation basket state on page reload.
  - Deep product specification tables render cleanly on mobile devices.

---

### Phase 4: AI Content Studio & Chunked Extraction Pipeline
- **Primary Objective:** Connect Google Gemini API to the scalable chunked extraction pipeline with full multi-source provenance and conflict resolution UI in the CMS.
- **Key Deliverables:**
  - Server-side Gemini API client with configurable model selection (`GEMINI_MODEL_TEXT`, `GEMINI_MODEL_VISION`).
  - Chunked PDF & Document Extraction Engine:
    - Document inspection & page count determination (max 500 pages).
    - Heuristic specification section detector (scores pages by broadcast keyword density).
    - Batch processor extracting 5–8 pages per batch with 512MB RAM cap in isolated worker subprocess.
    - Checkpoint saver persisting progress in `system_tasks.checkpoint_data`.
  - Ingestion across all source types: URL, PDF datasheet, PDF manual, catalog, image, Excel, manual notes.
  - 10-Step AI Ingestion Pipeline with strict zero-fabrication prompt guards.
  - CMS AI Verification Interface:
    - Side-by-side view comparing extracted specs against source datasheet excerpts and page citations.
    - Conflict resolution modal allowing editors to pick or edit verified numbers.
    - "Approve as Draft" action creating a new `DRAFT` product in the catalog with linked sources.
  - Technical Article Writer for broadcast topics (12G-SDI, NDI, ST 2110, IP Video).
- **Acceptance Criteria & Test Gates:**
  - **Resource Stress Test:** Parsing a 300-page manual processes only targeted specification sections without memory exceeding 512MB RAM.
  - **Subprocess Checkpoint Test:** Simulated failure during batch 3 successfully resumes from batch 3 using `checkpoint_data`.
  - **Encrypted PDF Test:** Password-protected or corrupted PDFs are rejected immediately with `INVALID_PDF_FORMAT`.
  - All AI-extracted specs enter the database with `REQUIRES_VERIFICATION`.

---

### Phase 5: RFQ Lifecycle & Transactional Outbox Subsystem
- **Primary Objective:** Build the complete end-to-end B2B quotation workflow with bulletproof transactional email delivery and sales engineering workspace.
- **Key Deliverables:**
  - Public RFQ submission endpoint with honeypot anti-spam and IP rate limiting.
  - **Transactional Outbox Implementation:**
    - Atomic insertion into `rfqs`, `rfq_items`, `rfq_status_history`, and `outbox_notifications` in a single DB transaction.
    - Outbox dispatcher polling `outbox_notifications` via `FOR UPDATE SKIP LOCKED` with `lease_generation`.
    - Bounded SMTP timeout (20s) and exponential backoff retry handler with jitter (5 attempts max).
  - Admin RFQ Management Workspace:
    - Filterable table/kanban view by status (`NEW`, `PROCESSING`, `WAITING_FOR_INFORMATION`, `QUOTED`, `COMPLETED`, `CANCELLED`).
    - Staff assignment (`assigned_to_user_id`).
    - Internal sales notes (strictly hidden from public view).
    - Status history audit trail (`rfq_status_history`).
    - Outbox notification inspection panel with **"Resend Notification"** button.
    - Excel quotation export (`.xlsx`) pre-formatted as a commercial proposal.
- **Acceptance Criteria & Test Gates:**
  - **SMTP Downtime Test:** When SMTP server is disconnected, RFQ submission succeeds with HTTP 201; lead is safely committed in database; notification remains in `outbox_notifications` as `PENDING`.
  - **At-Least-Once Delivery Test:** When SMTP connectivity restores, outbox worker automatically delivers queued emails and updates status to `SENT`.
  - **Manual Retry Test:** Manual retry button in CMS successfully dispatches failed notification.

---

### Phase 6: Legacy Website Migration, SEO Automation & Quality Assurance
- **Primary Objective:** Execute the comprehensive migration from `seetech.com.vn` to ensure zero lost search traffic, validate 301 redirects, and finalize technical SEO.
- **Key Deliverables:**
  - Legacy website inventory crawl and URL mapping matrix.
  - Automated 301 redirect engine loaded with old-to-new URL pairs.
  - Dynamic bilingual XML Sitemap (`/sitemap.xml`) and `robots.txt`.
  - Automated JSON-LD structured data: `Product`, `TechArticle`, `Organization`, `BreadcrumbList`.
  - OpenGraph & Twitter social preview cards.
  - End-to-end link checker verifying zero 404 errors.
- **Acceptance Criteria:**
  - 100% of crawled legacy URLs successfully return `301 Moved Permanently` to valid new pages.
  - Google Rich Results Test validates all product and article schemas.
  - Zero broken links across the entire public showroom.

---

### Phase 7: Staging Audit, Disaster Recovery & Production Launch
- **Primary Objective:** Deploy and verify the platform on staging, rehearse database backup and restore, execute security audits, and cut over production DNS.
- **Key Deliverables:**
  - Staging environment isolation verification (HTTP Basic Auth, separate DB, noindex headers).
  - Automated backup scripts (`backup_db.sh`, `backup_media.sh`) with AES-256 encryption, gzip verification, offsite sync, and 30-day retention.
  - Disaster recovery rehearsal: test complete database restoration from encrypted backup into staging container using `restore_db.sh`.
  - Alembic bidirectional migration test: verify `upgrade head` $\to$ `downgrade -1` $\to$ `upgrade head`.
  - OWASP Top 10 security penetration audit.
  - Production Docker Compose launch on Vietnam VPS with Nginx and Let's Encrypt SSL.
  - DNS cutover to `www.seetech.com.vn` and Google Search Console submission.
- **Acceptance Criteria:**
  - Staging is completely non-indexable and inaccessible without credentials.
  - **Restore Rehearsal Gate:** Restore script successfully decrypts, restores, and validates table counts on a clean database in under 15 minutes.
  - Production SSL achieves Grade A rating on SSL Labs.
  - Zero downtime during final DNS cutover.
