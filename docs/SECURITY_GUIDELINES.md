# SEETECH Digital Platform — Security Guidelines & Threat Mitigation

**Document Version:** 2.4.1 (Critical SQL & Concurrency Corrections Revision)  
**Date:** November 2026  
**Status:** Authoritative Security Specification  

---

## 1. Security Philosophy & Threat Model

The SEETECH Digital Platform handles proprietary broadcast equipment intelligence, client quotation requests containing sensitive project bills of materials, and automated AI ingestion pipelines. The system operates under a **Zero-Trust Defense-in-Depth** model:
1. **Confidentiality:** Client quotation details, internal staff notes, and unreleased product drafts must remain strictly confidential.
2. **Integrity:** Product specifications, prices (internal), and technical articles must be immune to unauthorized alteration.
3. **Availability:** The public catalog, RFQ engine, and task runner must withstand volumetric attacks, malformed PDFs, and traffic spikes on a single VPS.
4. **Isolation:** The staging environment and AI sandbox must never cross-contaminate the production environment.

---

## 2. Secrets Management & Logging Hygiene

### 2.1 The Zero-Commit Rule
- **Strictly Prohibited:** Hardcoding database credentials, JWT secret keys, API tokens, or SMTP passwords into any source file, test fixture, or docker configuration.
- **Git Hygiene:** A strict `.gitignore` is enforced across all repositories, ignoring all `.env`, `.env.*` (except `.env.example`), `.pem`, `.key`, and credential stores.
- **Encrypted Backups Only:** Plaintext `.env.prod` is never stored unencrypted in backups or git repositories; configuration and database backups are encrypted using authenticated GPG symmetric encryption with AES-256 and SHA-256 Modification Detection Code (MDC) using an offsite key stored in `/etc/seetech/backup.key` with `chmod 400`.

### 2.2 Google Gemini API Key Protection
- The Google Gemini API key is **strictly confined to the backend server environment**.
- Frontend clients (browsers) never receive, store, or proxy calls with the Gemini API key.
- All AI operations are brokered through authenticated internal API endpoints (`/api/v1/admin/ai/...`) requiring `ai_studio:run` permissions.

### 2.3 Sensitive Data Redaction in Application Logs
To prevent credential leaks in logging aggregators or error reports, an asynchronous logging filter automatically redacts sensitive fields:
- Redacted Headers: `Authorization`, `Cookie`, `Set-Cookie`, `X-Api-Key`.
- Redacted Request Body Fields: `password`, `token`, `refresh_token`, `secret`, `api_key`.
- Masked PII in Error Traces: Customer `email` (e.g., `q***@thp.org.vn`) and `phone` (e.g., `0987***321`).

---

## 3. Authentication & Access Control (RBAC)

### 3.1 Password Security
- Passwords are hashed using **Argon2id** (preferred) or **bcrypt** with a minimum work factor of 12.
- Minimum password policy for administrative accounts:
  - Minimum length: 12 characters.
  - Mandatory combination of uppercase, lowercase, numbers, and special symbols.
  - Checked against common compromised password dictionaries.
- Rate limiting on login attempts: Maximum 5 failed attempts per IP/username pair within 15 minutes before an exponential lockout occurs (enforced via Nginx `login_limit` zone and backend lockouts).

### 3.2 Token Architecture, Rotation & Reuse Detection
- **Access Tokens:** Short-lived JWTs (15 minutes lifespan) signed with HMAC-SHA256.
- **Refresh Tokens:** Long-lived tokens (7 days lifespan) stored in `HttpOnly`, `Secure`, `SameSite=Lax` browser cookies.
- **Token Rotation:** Every call to `/api/v1/admin/auth/refresh` invalidates the presented refresh token and issues a new pair.
- **Automatic Reuse Detection:** If an invalidated or previously used refresh token is presented, the system detects a token replay attack, immediately revokes the entire token family, and increments `users.token_version` to terminate all active sessions for that user.

### 3.3 CSRF Protection for Cookie-Authenticated Requests
- Refresh token cookies use `SameSite=Lax`, preventing cross-site transmission on standard foreign-origin POST requests.
- All administrative POST/PUT/DELETE API endpoints require custom non-standard headers (`X-Requested-With: XMLHttpRequest` or `Authorization: Bearer`), which browsers block cross-origin under standard CORS preflight checks.

### 3.4 Strict CORS Allowlist
Wildcard origins (`*`) combined with credentials (`Access-Control-Allow-Credentials: true`) are strictly prohibited:
```python
# Allowed Origins Specification
ALLOWED_CORS_ORIGINS = [
    "https://www.seetech.com.vn",
    "https://admin.seetech.com.vn",
]
```

### 3.5 Role-Based Access Control (RBAC)
- All administrative endpoints require explicit permission checks (e.g. `dependencies.require_permission("catalog:edit")`).
- Granular permission matrix:
  - `SUPER_ADMIN`: Full system access, user management, audit logs, and settings.
  - `CATALOG_EDITOR`: Manage products, categories, brands, specifications, and media.
  - `SALES_ENGINEER`: View and process RFQs, add internal quotation notes, export Excel.
  - `CONTENT_WRITER`: Author articles, knowledge base guides, and landing pages.

---

## 4. Input Validation & Injection Defenses

### 4.1 SQL Injection Prevention
- All database queries are executed via **SQLAlchemy 2.0 ORM** or parameterized statements.
- Direct string concatenation or raw string formatting in SQL queries is strictly banned.

### 4.2 Cross-Site Scripting (XSS) & Content Sanitization
- Public user inputs (e.g. RFQ customer notes) are treated as untrusted text, HTML-escaped by default during rendering.
- Rich text content for articles submitted by CMS editors is sanitized on the server using **Bleach** (Python) with a strict whitelist of allowed HTML tags (`<p>`, `<h3>`, `<h4>`, `<ul>`, `<li>`, `<strong>`, `<em>`, `<img>`, `<a>`, `<table>`, `<thead>`, `<tbody>`, `<tr>`, `<td>`, `<th>`, `<code>`, `<pre>`).
- Script tags, `onload`/`onerror` attributes, and `javascript:` URIs are strictly stripped.

---

## 5. Secure File Upload & Protected Media Access Architecture

### 5.1 Upload Validation Protocol
1. **Magic Bytes Inspection:** Verify file headers against binary magic numbers (not relying on user-provided file extensions or MIME headers):
   - JPEG: `\xFF\xD8\xFF`
   - PNG: `\x89\x50\x4E\x47\x0D\x0A\x1A\x0A`
   - WebP: `RIFF....WEBP`
   - PDF: `%PDF-`
   - Excel: `\x50\x4B\x03\x04` (ZIP container for `.xlsx`)
2. **SVG Sanitization:** If SVG uploads are enabled for brand logos, they are processed through an XML sanitizer stripping embedded `<script>`, `CDATA`, and external entity declarations (`XXE` defense).
3. **Randomized File Names:** Uploaded files are renamed using UUID v4 strings (e.g., `uploads/2026/11/4a8c2d9e-1234-4567-89ab-cdef01234567.webp`). The original user filename is stored only as a display label in the database.
4. **Path Traversal Defense:** Storage paths are resolved using canonicalized absolute path verification to prevent `../` traversal attacks.
5. **Execution Prevention:** The static media upload directory is mounted with `noexec` flags, and Nginx explicitly disables script execution in media folders.

### 5.2 Protected Media Access Architecture (`X-Accel-Redirect`)
Broadcast distributors handle sensitive pre-release datasheets, supplier pricing agreements, and confidential customer quotations that must never be publicly exposed.
- Public images & brochures (`is_public = TRUE`): Stored in `/var/seetech/media/public/` and cached by Nginx directly.
- Protected documents (`is_public = FALSE`): Stored in `/var/seetech/media/protected/`.
- Access Flow:
  1. Client requests `GET /api/v1/admin/media/download/{id}` with JWT Bearer header.
  2. FastAPI validates authentication, role permissions, and asset ownership.
  3. FastAPI responds with HTTP 200 and header: `X-Accel-Redirect: /internal-protected/{filename}`.
  4. Nginx intercepts this internal header and streams the file directly from disk.
  5. Any direct external attempt to access `/internal-protected/` returns `404 Not Found` or `403 Forbidden`.

---

## 6. RFQ Anti-Spam & Abuse Prevention

B2B quotation forms are common targets for automated bot spam.
1. **Silent Honeypot:** A hidden field (`website_hp`) is included in the quotation form, styled via CSS with `display: none !important;` and `tabindex="-1"`. If a submission contains any value in this field, the request is silently discarded or marked as spam without alerting the bot.
2. **Authoritative Nginx Shared Memory Rate Limiting (P1-4):**
   - The RFQ submission endpoint is throttled by Nginx's `limit_req_zone` (shared memory across all 4 Uvicorn workers):
     - Sustained rate: 10 requests per hour (1 token replenished every 360 seconds).
     - Burst buffer: `burst=3 nodelay` allows up to 3 rapid requests without delay, but does not provide additional sustained capacity.
     - Multi-Worker Note: In-memory counters in FastAPI are isolated per worker process; therefore, Nginx is the single authoritative source of truth for rate enforcement.
   - **Cloudflare Real-IP Trust & Anti-Spoofing:**
     - Nginx evaluates `CF-Connecting-IP` strictly from verified Cloudflare CIDR blocks (`set_real_ip_from`).
     - Requests originating from non-Cloudflare IPs with injected `CF-Connecting-IP` headers are ignored; Nginx uses the physical socket `$remote_addr`. Direct-origin traffic to VPS IP is blocked via UFW firewall and Nginx default server catch-all.
3. **Duplicate Submission Guard:** Submissions with identical email, company name, and product items within a 5-minute window are deduplicated automatically.

---

## 7. HTTP Security Headers & Nginx Hardening

Production Nginx enforces modern HTTP security headers across all responses:
```nginx
# Prevent MIME-type sniffing
add_header X-Content-Type-Options "nosniff" always;

# Prevent clickjacking / iframe embedding
add_header X-Frame-Options "SAMEORIGIN" always;

# Cross-Site Scripting protection filter
add_header X-XSS-Protection "1; mode=block" always;

# Referrer Policy
add_header Referrer-Policy "strict-origin-when-cross-origin" always;

# HTTP Strict Transport Security (HSTS) - 2 years + subdomains
add_header Strict-Transport-Security "max-age=63072000; includeSubDomains; preload" always;

# Content Security Policy (CSP)
add_header Content-Security-Policy "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data: https: blob:; connect-src 'self' https://api.seetech.com.vn; frame-ancestors 'self';" always;
```

---

## 8. Staging Isolation Checklist

To prevent data leaks, accidental edits, and search engine contamination:
- [x] Staging database runs on a distinct network port and distinct PostgreSQL container instance (`seetech_staging_db`).
- [x] Staging uploads directory is physically separated from production storage (`/var/seetech/media/staging/`).
- [x] Nginx on `staging.seetech.com.vn` requires HTTP Basic Authentication for all incoming traffic.
- [x] Every response from staging contains `X-Robots-Tag: noindex, nofollow, noarchive`.
- [x] Staging `robots.txt` contains:
  ```txt
  User-agent: *
  Disallow: /
  ```
- [x] Transactional emails on staging are routed to Mailpit (local sandbox) or discarded; never sent to real customer emails.
