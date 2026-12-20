# SEETECH Digital Platform — REST API Specification

**Document Version:** 2.4.1 (Critical SQL & Concurrency Corrections Revision)  
**Date:** November 2026  
**Status:** Authoritative API Contract  
**Protocol:** RESTful over HTTPS / JSON  
**Base Path:** `/api/v1`  

---

## 1. Global Standards & Envelope Structure

### 1.1 Standard Response Envelope
All API endpoints conform to a standardized JSON response envelope:

#### Successful Response (`HTTP 200 / 201 / 202`)
```json
{
  "success": true,
  "data": { ... },
  "error": null,
  "meta": {
    "page": 1,
    "page_size": 20,
    "total_items": 142,
    "total_pages": 8,
    "timestamp": "2026-11-22T10:00:00Z"
  }
}
```

#### Error Response (`HTTP 400 / 401 / 403 / 404 / 409 / 422 / 500 / 503`)
```json
{
  "success": false,
  "data": null,
  "error": {
    "code": "VALIDATION_FAILED",
    "message": "The request payload failed schema validation.",
    "details": [
      {
        "field": "primary_category_id",
        "issue": "Primary category is required and cannot be empty."
      }
    ]
  },
  "meta": {
    "timestamp": "2026-11-22T10:00:00Z"
  }
}
```

### 1.2 Authentication & Authorization Headers
- **Public API:** Open access. Protected by Cloudflare real-IP rate-limiting zones in Nginx and silent honeypot verification.
- **Admin CMS API:** Authenticated via Bearer Token:
  ```http
  Authorization: Bearer <jwt_access_token>
  ```
  Access tokens expire in 15 minutes. Refresh tokens are stored in an `HttpOnly`, `SameSite=Lax`, `Secure` cookie and rotate upon use with automatic reuse detection.

---

## 2. Health & Operational Diagnostics (`/api/v1/health`)

#### `GET /api/v1/health/liveness`
- **Description:** Verifies that the Python Uvicorn server is running and responding to HTTP requests.
- **Response:** `{"status": "UP", "timestamp": "2026-11-22T10:00:00Z"}` (`HTTP 200`).

#### `GET /api/v1/health/readiness`
- **Description:** Validates database connection pool health, writable media volume, and task queue loop status.
- **Response:**
  ```json
  {
    "status": "READY",
    "components": {
      "database": "UP",
      "media_storage": "UP",
      "task_runner": "ACTIVE"
    },
    "timestamp": "2026-11-22T10:00:00Z"
  }
  ```
  Returns `HTTP 503 Service Unavailable` if database or storage is unavailable.

---

## 3. Public API Surface (`/api/v1/public`)

### 3.1 Catalog & Product Discovery
#### `GET /api/v1/public/catalog/categories`
- **Description:** Retrieve the active category tree with localized names and product counts.
- **Query Parameters:** `lang` (`vi` | `en`, default: `vi`).

#### `GET /api/v1/public/catalog/brands`
- **Description:** Retrieve equipment manufacturers.
- **Query Parameters:** `lang`, `featured_only` (boolean).

#### `GET /api/v1/public/catalog/products`
- **Description:** Paginated catalog query supporting multi-attribute filtering, category navigation, and full-text search.
- **Query Parameters:**
  - `lang` (`vi` | `en`, default: `vi`).
  - `q`: Search keyword (e.g. `12G switcher`, `PTZ 4K`, `PXW-Z280`).
  - `category_slug`: Filter by primary or secondary category.
  - `brand_slug`: Filter by manufacturer brand.
  - `page`: Page number (default: 1).
  - `page_size`: Items per page (default: 20, max: 100).
  - `sort`: `sort_order`, `newest`, `model_asc`, `model_desc`.

#### `GET /api/v1/public/catalog/products/{slug}`
- **Description:** Complete product detail dossier.
- **Path Parameter:** `slug` (localized URL slug).
- **Query Parameter:** `lang` (`vi` | `en`).
- **Response Data:**
  - Header data (name, model, brand, primary category, secondary categories, SKU).
  - Multi-angle image gallery.
  - Verified technical specifications grouped by engineering domain.
  - Downloadable manufacturer assets (datasheet, manual, CAD).
  - Curated accessories, compatible units, and alternative products.

---

### 3.2 Request for Quotation (`/api/v1/public/rfq`)
#### `POST /api/v1/public/rfq`
- **Description:** Submit a B2B quotation request for multiple products.
- **Rate Limit Policy:** Synchronized edge and app limit: **10 submissions per hour per IP** (burst: 3). Exceeding returns HTTP 429 with `Retry-After: 3600`.
- **Security:** Honeypot verification (`website_hp` must be empty); 5-minute deduplication window on identical payload.
- **Transactional Behavior:** Atoms within a single database transaction:
  1. Creates `rfqs` record with status `NEW`.
  2. Inserts line items into `rfq_items`.
  3. Records initial status in `rfq_status_history`.
  4. Enqueues confirmation email in `outbox_notifications` (channel: `EMAIL_CUSTOMER_CONFIRMATION`).
  5. Enqueues internal alert email in `outbox_notifications` (channel: `EMAIL_STAFF_ALERT`).
- **Request Body:**
  ```json
  {
    "company_name": "Đài Phát thanh và Truyền hình Hải Phòng",
    "contact_person": "Trần Minh Quân",
    "email": "quan.tm@thp.org.vn",
    "phone": "0987654321",
    "country": "Vietnam",
    "address": "Số 2 Nguyễn Tri Phương, Hồng Bàng, Hải Phòng",
    "customer_notes": "Cần báo giá dự án trang bị 3 xe truyền hình lưu động nhỏ.",
    "website_hp": "",
    "items": [
      {
        "product_id": "e4b2d354-95cf-4dfb-91d1-123456789abc",
        "model": "PXW-Z280",
        "quantity": 6,
        "customer_notes": "Kèm theo chân máy Sachtler flowtech 75"
      }
    ]
  }
  ```
- **Response Data:**
  ```json
  {
    "rfq_number": "RFQ-202611-0042",
    "status": "NEW",
    "message": "Yêu cầu báo giá của Quý khách đã được tiếp nhận thành công. Đội ngũ kỹ sư Seetech sẽ liên hệ trong vòng 24 giờ làm việc."
  }
  ```

---

## 4. Administrative CMS API Surface (`/api/v1/admin`)

### 4.1 Authentication & Session
- `POST /api/v1/admin/auth/login`: Admin login returning JWT and setting refresh cookie. Rate limited to 5 requests/minute.
- `POST /api/v1/admin/auth/refresh`: Rotates access and refresh tokens with reuse detection.
- `GET /api/v1/admin/auth/me`: Returns current user identity and permission list.
- `POST /api/v1/admin/auth/logout`: Revokes current refresh token.

### 4.2 Product & Specification Management

#### Products:
- `POST /api/v1/admin/catalog/products`: Create product. Requires `primary_category_id` (UUID), `brand_id` (UUID), `model`, optional `secondary_category_ids` (array of UUIDs), and bilingual names/slugs.
- `PUT /api/v1/admin/catalog/products/{id}`: Update core product details, primary/secondary categories, and translations. Protected by transaction row lock `SELECT id FROM products WHERE id = :id FOR UPDATE;` and executed following the ordered mutation sequence.
- `PATCH /api/v1/admin/catalog/products/{id}/status`: Transition lifecycle status (`DRAFT`, `IN_REVIEW`, `PUBLISHED`, `ARCHIVED`, `DISCONTINUED`).
- `POST /api/v1/admin/catalog/products/{id}/duplicate`: Duplicate product as a new `DRAFT`.
- `DELETE /api/v1/admin/catalog/products/{id}`: Soft delete.

#### Specification Provenance & Verification:
- `GET /api/v1/admin/catalog/products/{id}/specifications`: Retrieve canonical specifications for a product with verification status and conflict flags.
- `GET /api/v1/admin/catalog/specifications/{id}/sources`: Retrieve all supporting evidence sources for a specification (including document versions, page numbers, and verbatim excerpts).
- `POST /api/v1/admin/catalog/specifications/{id}/sources`: Add a manual or alternate evidence source record.
- `PATCH /api/v1/admin/catalog/specifications/sources/{source_id}/verify`: Verify or reject a specific source excerpt.
- `POST /api/v1/admin/catalog/specifications/{id}/resolve-conflict`: Resolve conflicting source values:
  ```json
  {
    "chosen_spec_value": "120W (Typical), 150W (Max)",
    "verification_status": "VERIFIED",
    "notes": "Both values are correct: 120W without accessories, 150W with 12G-SDI optical module attached."
  }
  ```

---

### 4.3 Scalable AI Content Studio & Durable Task Queue with Fencing Tokens

#### `POST /api/v1/admin/ai/tasks`
- **Description:** Submit a durable product research and extraction job supporting chunked processing.
- **Request Form / Body:**
  - `task_type`: `AI_PRODUCT_RESEARCH` | `PDF_CHUNK_EXTRACTION` | `ARTICLE_WRITER`.
  - `source_type`: `URL_CRAWL` | `PDF_DATASHEET` | `PDF_MANUAL` | `CATALOG_PDF` | `EXCEL_INPUT` | `MANUAL_NOTES`.
  - `source_url`: URL string (if URL input).
  - `file`: Uploaded document (if PDF, Excel, or image, max 100MB, max 500 pages).
  - `page_range`: Optional custom range (e.g. `"35-42"` or `"all"`).
  - `auto_detect_specs`: Boolean (default: `true`, uses TOC/keyword heuristic to find spec pages).
  - `chunk_size`: Pages per batch (default: 8).
  - `idempotency_key`: Optional client token to prevent duplicate task enqueuing.
- **Response Data (`HTTP 202 Accepted`):**
  ```json
  {
    "task_id": "b1a2c3d4-...",
    "status": "PENDING",
    "scheduled_at": "2026-11-22T10:00:00Z"
  }
  ```

#### `GET /api/v1/admin/ai/tasks/{id}/progress`
- **Description:** Real-time polling endpoint inspecting durable task state, fencing token, checkpointing, and execution stage.
- **Response Data:**
  ```json
  {
    "task_id": "b1a2c3d4-...",
    "status": "PROCESSING",
    "progress_percentage": 65,
    "current_stage": "EXTRACTING_SPECS_CHUNK_3_OF_5",
    "attempts": 1,
    "lease_generation": 1,
    "locked_until": "2026-11-22T10:05:00Z",
    "checkpoint_data": {
      "processed_pages": [35, 36, 37, 38],
      "specs_found_so_far": 18
    }
  }
  ```

#### `POST /api/v1/admin/ai/tasks/{id}/cancel`
- **Description:** Cooperatively cancel a pending or processing task, freeing concurrency slots.

#### `POST /api/v1/admin/ai/tasks/{id}/retry`
- **Description:** Re-enqueue a failed task, resetting attempts and scheduling immediate retry.

#### `POST /api/v1/admin/ai/tasks/{id}/approve`
- **Description:** Human editor approval. Converts vetted AI output into a new `DRAFT` product in the catalog with linked sources and `REQUIRES_VERIFICATION` defaults.

---

### 4.4 RFQ Administration & Outbox Management
- `GET /api/v1/admin/rfqs`: Filter RFQs by status, date range, search query, or assigned sales engineer.
- `GET /api/v1/admin/rfqs/{id}`: Detailed quotation dossier including line items and audit history.
- `GET /api/v1/admin/rfqs/{id}/history`: Retrieve full status transition history (`rfq_status_history`).
- `PATCH /api/v1/admin/rfqs/{id}/status`: Transition status (`NEW` $\to$ `PROCESSING` $\to$ `QUOTED` $\to$ `COMPLETED`).
- `POST /api/v1/admin/rfqs/{id}/notes`: Add internal notes (strictly hidden from customer).
- `PATCH /api/v1/admin/rfqs/{id}/assign`: Assign to internal sales engineer (`assigned_to_user_id`).
- `GET /api/v1/admin/rfqs/export-excel`: Export filtered quotation batch to formatted Excel worksheet.

#### Outbox Notification Controls:
- `GET /api/v1/admin/rfqs/{id}/notifications`: Retrieve all email dispatch records from `outbox_notifications` for this RFQ.
- `POST /api/v1/admin/rfqs/{id}/notifications/{notification_id}/retry`: Manually re-enqueue a failed notification for immediate delivery attempt, updating existing row without creating duplicates.

---

### 4.5 Protected Media Access
#### `GET /api/v1/admin/media/download/{id}`
- **Description:** Secure download endpoint for non-public media assets (`is_public = FALSE`).
- **Authorization:** Requires valid JWT and `media:read_protected` permission.
- **Mechanism:** Responds with `HTTP 200` and `X-Accel-Redirect: /internal-protected/{storage_path}`, delegating static streaming to Nginx while preventing direct public access.

---

### 4.6 System Diagnostics & Queue Metrics (`/api/v1/admin/system`)
#### `GET /api/v1/admin/system/metrics`
- **Description:** Operational dashboard metrics.
- **Response Data:**
  ```json
  {
    "task_queue": {
      "pending_tasks": 2,
      "processing_tasks": 1,
      "stale_tasks_recovered_24h": 0,
      "failed_tasks_24h": 0,
      "concurrency_slots": {
        "AI_PRODUCT_RESEARCH": {"active": 1, "max": 2},
        "PDF_CHUNK_EXTRACTION": {"active": 1, "max": 2}
      }
    },
    "outbox_notifications": {
      "pending_emails": 0,
      "failed_emails_requiring_attention": 0
    },
    "storage": {
      "media_disk_used_percent": 24.5,
      "database_size_mb": 185.4
    }
  }
  ```
