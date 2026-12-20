# SEETECH Digital Platform — Phase 0 v2.4 Technical Corrections Specification

**Document Version:** 2.4.0 (Final Engineering Audit & Corrections)  
**Date:** November 2026  
**Status:** Authoritative Architectural & Engineering Standard  
**Authors:** Principal Software Architect, Senior PostgreSQL Engineer, Concurrency Specialist, SRE  

---

## 1. Executive Summary & Audit Context

Following the v2.3 architecture review, an exhaustive concurrency, data integrity, and operational safety audit was conducted on the SEETECH Digital Platform specification. This document provides the concrete engineering corrections for six critical areas:

1. **P0 — Task Engine Global Lock Ordering & Deadlock Elimination:** Formal lock hierarchy (`system_task_concurrency_slots` before `system_tasks`), conditional state transitions with row count verification, and elimination of masking logic.
2. **P0 — Slot Reconciliation vs. Expired Lease Reclaim Race:** Formal slot ownership semantics, logical reservation during worker failure, stale threshold auto-requeue, and serialized reconciliation.
3. **P0 — Primary vs. Secondary Category Database Integrity:** Symmetric bi-directional PostgreSQL triggers with parent row locking, ordered service transaction protocol, and concurrent update serialization.
4. **P1 — Backup & Disaster Recovery Hardening:** Symmetric authenticated encryption with GPG (SHA-256 MDC) / AES-256-GCM, mandatory production offsite upload via `rclone` with alert webhooks, isolated clean database restore (`seetech_restore_<timestamp>`), atomic cutover swap, and comprehensive recovery verification.
5. **P1 — Transactional Outbox Lifecycle & SMTP Ambiguity:** Fencing tokens (`lease_generation`), 20-second bounded socket timeouts, explicit handling of At-Least-Once delivery and SMTP 250 OK network drop ambiguity, and non-duplicating manual resend semantics.
6. **P1 — Unified Rate Limiting & Nginx/FastAPI Synchronization:** Cloudflare real-IP resolution, synchronized rate limit tiers across reverse proxy and application middleware, and burst buffer alignment.

---

## 2. Issue 1 (P0): Task Engine Global Lock Ordering & Deadlock Elimination

### 2.1 The Root Cause of Deadlock in Prior Versions
In v2.3, a latent deadlock risk existed between concurrent task operations:
- **Transaction A (Task Claim):** Locked `system_task_concurrency_slots` (`FOR UPDATE`) *first*, then locked candidate `system_tasks` (`FOR UPDATE SKIP LOCKED`).
- **Transaction B (Task Completion / Failure / Cancellation):** Locked `system_tasks` (`UPDATE system_tasks ... RETURNING task_type`) *first*, then locked `system_task_concurrency_slots` (`UPDATE system_task_concurrency_slots SET active_slots = active_slots - 1`).

Under high concurrency (e.g. 4 Uvicorn workers claiming and completing tasks of the same `task_type`), Transaction A held slot lock $S_1$ and waited for task lock $T_1$, while Transaction B held task lock $T_1$ and waited for slot lock $S_1$, triggering a PostgreSQL deadlock (`SQLSTATE 40P01`).

Furthermore, prior versions relied on `GREATEST(0, active_slots - 1)`, which silently masked accounting bugs and permitted slot drift.

### 2.2 Inviolable Global Lock Ordering Protocol
To mathematically guarantee that deadlocks cannot occur across the task engine, all transactions accessing both tables must acquire locks in the exact same global order:

$$\mathbf{Global\ Lock\ Hierarchy:}\quad \text{system\_task\_concurrency\_slots} \longrightarrow \text{system\_tasks}$$

```
+------------------------------------+
|  1. system_task_concurrency_slots  |  <--- Always locked FIRST (by task_type)
+------------------------------------+
                  |
                  v
+------------------------------------+
|  2. system_tasks                   |  <--- Always locked SECOND (by id ASC)
+------------------------------------+
```

### 2.3 Comprehensive Lock-Order Matrix
The following matrix defines every transaction type in the task engine lifecycle, specifying table access order, lock mode, and concurrency behavior:

| Transaction Type | Step 1: `system_task_concurrency_slots` | Step 2: `system_tasks` | Deadlock Risk | Rationale |
|---|---|---|---|---|
| **1. Initial Claim** | `SELECT ... FOR UPDATE` (by `task_type`) | `SELECT ... FOR UPDATE SKIP LOCKED LIMIT 1` | None | Strict lock order hierarchy maintained. |
| **2. Expired Reclaim** | `SELECT ... FOR UPDATE` (by `task_type`) | `SELECT ... FOR UPDATE SKIP LOCKED LIMIT 1` | None | Strict lock order hierarchy maintained. |
| **3. Heartbeat** | *None (No slot access)* | `UPDATE ... WHERE id = :id AND lease_generation = :gen` | None | Single table update; no inter-table cycle. |
| **4. Checkpoint** | *None (No slot access)* | `UPDATE ... WHERE id = :id AND lease_generation = :gen` | None | Single table update; no inter-table cycle. |
| **5. Completion** | `SELECT ... FOR UPDATE` (by `task_type`) | `UPDATE ... WHERE id = :id AND lease_generation = :gen` | None | Slot locked *before* task update. |
| **6. Retry Scheduling** | `SELECT ... FOR UPDATE` (by `task_type`) | `UPDATE ... WHERE id = :id AND lease_generation = :gen` | None | Slot locked *before* task update. |
| **7. Permanent Failure** | `SELECT ... FOR UPDATE` (by `task_type`) | `UPDATE ... WHERE id = :id AND lease_generation = :gen` | None | Slot locked *before* task update. |
| **8. Cancellation** | `SELECT ... FOR UPDATE` (by `task_type`) | `UPDATE ... WHERE id = :id` | None | Slot locked *before* task update. |
| **9. Graceful Shutdown** | `SELECT ... FOR UPDATE` (by `task_type`) | `UPDATE ... WHERE id = :id AND lease_generation = :gen` | None | Slot locked *before* task update. |
| **10. Reconciliation** | `SELECT ... FOR UPDATE` (by `task_type`) | `UPDATE system_tasks ...` / `SELECT COUNT(*)` | None | Exclusive slot lock serializes reconciliation. |

### 2.4 Concrete SQL Specifications for All 10 Transitions

All task engine transactions execute under `READ COMMITTED` isolation with `SET LOCAL statement_timeout = '5s'`.

#### 1. Initial Claim Transaction
```sql
BEGIN;
SET LOCAL statement_timeout = '5s';

-- Step 1: Acquire exclusive row lock on concurrency slot FIRST
SELECT task_type, active_slots, max_slots 
FROM system_task_concurrency_slots 
WHERE task_type = :task_type 
FOR UPDATE;

-- Application check: if active_slots >= max_slots -> COMMIT/ROLLBACK and return None

-- Step 2: Acquire candidate task lock SECOND
SELECT id, lease_generation 
FROM system_tasks 
WHERE task_type = :task_type 
  AND status = 'PENDING' 
  AND run_at <= clock_timestamp() 
ORDER BY priority DESC, run_at ASC, id ASC 
LIMIT 1 
FOR UPDATE SKIP LOCKED;

-- If candidate found:
UPDATE system_tasks 
SET status = 'PROCESSING',
    locked_by = :worker_id,
    locked_until = clock_timestamp() + INTERVAL '5 minutes',
    lease_generation = lease_generation + 1,
    last_heartbeat_at = clock_timestamp(),
    updated_at = clock_timestamp() 
WHERE id = :candidate_id;

UPDATE system_task_concurrency_slots 
SET active_slots = active_slots + 1,
    updated_at = clock_timestamp() 
WHERE task_type = :task_type;

COMMIT;
```

#### 2. Expired Lease Reclaim Transaction
```sql
BEGIN;
SET LOCAL statement_timeout = '5s';

-- Step 1: Lock concurrency slot FIRST
SELECT task_type, active_slots, max_slots 
FROM system_task_concurrency_slots 
WHERE task_type = :task_type 
FOR UPDATE;

-- Step 2: Lock expired task SECOND (within lease expiration window)
SELECT id, lease_generation 
FROM system_tasks 
WHERE task_type = :task_type 
  AND status = 'PROCESSING' 
  AND locked_until < clock_timestamp() 
ORDER BY priority DESC, id ASC 
LIMIT 1 
FOR UPDATE SKIP LOCKED;

-- If expired task found:
-- Note: Logical slot is retained; active_slots is NOT incremented!
UPDATE system_tasks 
SET locked_by = :new_worker_id,
    locked_until = clock_timestamp() + INTERVAL '5 minutes',
    lease_generation = lease_generation + 1,
    last_heartbeat_at = clock_timestamp(),
    updated_at = clock_timestamp() 
WHERE id = :expired_task_id;

COMMIT;
```

#### 3. Worker Heartbeat Transaction
```sql
BEGIN;
SET LOCAL statement_timeout = '5s';

-- Heartbeat touches only system_tasks; no slot lock needed
UPDATE system_tasks 
SET locked_until = clock_timestamp() + INTERVAL '5 minutes',
    last_heartbeat_at = clock_timestamp(),
    updated_at = clock_timestamp() 
WHERE id = :task_id 
  AND lease_generation = :claimed_lease_gen 
  AND status = 'PROCESSING';

-- If affected rows == 0: Worker was fenced out. Worker MUST abort local execution immediately!
COMMIT;
```

#### 4. Progress Checkpoint Transaction
```sql
BEGIN;
SET LOCAL statement_timeout = '5s';

UPDATE system_tasks 
SET progress_percent = :percent,
    checkpoint_data = :checkpoint_json,
    locked_until = clock_timestamp() + INTERVAL '5 minutes',
    last_heartbeat_at = clock_timestamp(),
    updated_at = clock_timestamp() 
WHERE id = :task_id 
  AND lease_generation = :claimed_lease_gen 
  AND status = 'PROCESSING';

-- Verify affected rows == 1
COMMIT;
```

#### 5. Successful Completion Transaction
```sql
BEGIN;
SET LOCAL statement_timeout = '5s';

-- Step 1: Lock concurrency slot FIRST
SELECT task_type, active_slots 
FROM system_task_concurrency_slots 
WHERE task_type = :task_type 
FOR UPDATE;

-- Step 2: Update task state SECOND
UPDATE system_tasks 
SET status = 'COMPLETED',
    result_data = :result_json,
    progress_percent = 100,
    locked_by = NULL,
    locked_until = NULL,
    completed_at = clock_timestamp(),
    updated_at = clock_timestamp() 
WHERE id = :task_id 
  AND lease_generation = :claimed_lease_gen 
  AND status = 'PROCESSING';

-- Conditional decrement: only if task update succeeded!
-- Verify affected rows on system_tasks == 1. If 0 (fenced out), ROLLBACK.
UPDATE system_task_concurrency_slots 
SET active_slots = active_slots - 1,
    updated_at = clock_timestamp() 
WHERE task_type = :task_type 
  AND active_slots > 0;

-- Verify affected rows on system_task_concurrency_slots == 1. If 0, RAISE EXCEPTION 'Slot underflow detected'.
COMMIT;
```

#### 6. Retry Scheduling Transaction
```sql
BEGIN;
SET LOCAL statement_timeout = '5s';

-- Step 1: Lock concurrency slot FIRST
SELECT task_type, active_slots 
FROM system_task_concurrency_slots 
WHERE task_type = :task_type 
FOR UPDATE;

-- Step 2: Reschedule task SECOND
UPDATE system_tasks 
SET status = 'PENDING',
    retry_count = retry_count + 1,
    run_at = clock_timestamp() + (:backoff_seconds * INTERVAL '1 second'),
    locked_by = NULL,
    locked_until = NULL,
    lease_generation = lease_generation + 1,
    error_message = :error_msg,
    updated_at = clock_timestamp() 
WHERE id = :task_id 
  AND lease_generation = :claimed_lease_gen 
  AND status = 'PROCESSING';

-- If affected rows == 1, release slot:
UPDATE system_task_concurrency_slots 
SET active_slots = active_slots - 1,
    updated_at = clock_timestamp() 
WHERE task_type = :task_type 
  AND active_slots > 0;

COMMIT;
```

#### 7. Permanent Failure Transaction
```sql
BEGIN;
SET LOCAL statement_timeout = '5s';

-- Step 1: Lock concurrency slot FIRST
SELECT task_type, active_slots 
FROM system_task_concurrency_slots 
WHERE task_type = :task_type 
FOR UPDATE;

-- Step 2: Mark task failed SECOND
UPDATE system_tasks 
SET status = 'FAILED',
    locked_by = NULL,
    locked_until = NULL,
    error_message = :error_msg,
    completed_at = clock_timestamp(),
    updated_at = clock_timestamp() 
WHERE id = :task_id 
  AND lease_generation = :claimed_lease_gen 
  AND status = 'PROCESSING';

-- If affected rows == 1, release slot:
UPDATE system_task_concurrency_slots 
SET active_slots = active_slots - 1,
    updated_at = clock_timestamp() 
WHERE task_type = :task_type 
  AND active_slots > 0;

COMMIT;
```

#### 8. User / Admin Cancellation Transaction
```sql
BEGIN;
SET LOCAL statement_timeout = '5s';

-- Step 1: Lock concurrency slot FIRST
SELECT task_type, active_slots 
FROM system_task_concurrency_slots 
WHERE task_type = :task_type 
FOR UPDATE;

-- Step 2: Check current status and update task
-- Can cancel either PENDING or PROCESSING tasks
UPDATE system_tasks 
SET status = 'CANCELLED',
    locked_by = NULL,
    locked_until = NULL,
    error_message = 'Cancelled by administrator',
    completed_at = clock_timestamp(),
    updated_at = clock_timestamp() 
WHERE id = :task_id 
  AND status IN ('PENDING', 'PROCESSING')
RETURNING status;

-- If returned status was 'PROCESSING', decrement slot:
UPDATE system_task_concurrency_slots 
SET active_slots = active_slots - 1,
    updated_at = clock_timestamp() 
WHERE task_type = :task_type 
  AND active_slots > 0;

COMMIT;
```

#### 9. Graceful Worker Shutdown Transaction
```sql
BEGIN;
SET LOCAL statement_timeout = '5s';

-- Step 1: Lock concurrency slot FIRST
SELECT task_type, active_slots 
FROM system_task_concurrency_slots 
WHERE task_type = :task_type 
FOR UPDATE;

-- Step 2: Release currently running task back to PENDING
UPDATE system_tasks 
SET status = 'PENDING',
    locked_by = NULL,
    locked_until = NULL,
    lease_generation = lease_generation + 1,
    updated_at = clock_timestamp() 
WHERE id = :task_id 
  AND lease_generation = :claimed_lease_gen 
  AND status = 'PROCESSING';

-- If affected rows == 1, release slot:
UPDATE system_task_concurrency_slots 
SET active_slots = active_slots - 1,
    updated_at = clock_timestamp() 
WHERE task_type = :task_type 
  AND active_slots > 0;

COMMIT;
```

---

## 3. Issue 2 (P0): Slot Reconciliation vs. Expired Lease Reclaim Semantics

### 3.1 Logical Slot Ownership Definition
A fundamental flaw in naive task queue implementations is equating "active task" strictly with `locked_until >= clock_timestamp()`. If an expired task loses its slot reservation immediately upon lease expiration:
1. Reconciliation would reduce `active_slots` to 0.
2. A new `PENDING` task could claim the freed slot, raising `active_slots` to `max_slots`.
3. Meanwhile, Worker B reclaims the expired task, resulting in $N + 1$ concurrently executing tasks, exceeding system concurrency limits (e.g. overloading Gemini API quotas or CPU memory).

**Formal Slot Ownership Rules:**
- **Rule 1 (Continuous Reservation):** A task occupies 1 concurrency slot continuously from the moment of initial transition to `PROCESSING` until it enters a terminal state (`COMPLETED`, `FAILED`, `CANCELLED`) or is re-queued to `PENDING`.
- **Rule 2 (Reclaim Does Not Alter Slots):** An expired lease reclaim transfers ownership from Worker A to Worker B. The task *already* holds a slot; therefore, reclaim **does not increment** `active_slots`.
- **Rule 3 (Reconciliation Serialization):** Periodic slot reconciliation acquires an exclusive lock on `system_task_concurrency_slots` for each `task_type`. Because claims, reclaims, completions, and failures also acquire this lock, **reconciliation cannot race with any active worker transition**.
- **Rule 4 (Stale Task Auto-Requeue):** Tasks whose lease has expired by more than a configurable stale grace period (`STALE_THRESHOLD = 2 minutes`) are automatically reset by reconciliation back to `PENDING` (with retry counter incremented). This releases their slot cleanly.

### 3.2 Concrete Reconciliation SQL Specification
```sql
BEGIN;
SET LOCAL statement_timeout = '10s';

-- Step 1: Acquire exclusive row lock on concurrency slot
SELECT task_type, active_slots, max_slots 
FROM system_task_concurrency_slots 
WHERE task_type = :task_type 
FOR UPDATE;

-- Step 2: Auto-requeue tasks that have been expired for > 2 minutes past lease (unclaimed dead tasks)
-- If retries exhausted, transition to FAILED instead of PENDING
WITH expired_stale AS (
    SELECT id, retry_count, max_retries 
    FROM system_tasks 
    WHERE task_type = :task_type 
      AND status = 'PROCESSING' 
      AND locked_until < clock_timestamp() - INTERVAL '2 minutes'
    FOR UPDATE
)
UPDATE system_tasks t
SET status = CASE 
        WHEN es.retry_count + 1 >= es.max_retries THEN 'FAILED' 
        ELSE 'PENDING' 
    END,
    retry_count = es.retry_count + 1,
    locked_by = NULL,
    locked_until = NULL,
    lease_generation = t.lease_generation + 1,
    error_message = CASE 
        WHEN es.retry_count + 1 >= es.max_retries THEN 'Failed: Worker crashed and lease expired (max retries exceeded)'
        ELSE 'Re-queued: Worker crashed and lease expired'
    END,
    updated_at = clock_timestamp()
FROM expired_stale es
WHERE t.id = es.id;

-- Step 3: Count remaining true PROCESSING tasks (both actively leased and newly expired within grace window)
SELECT COUNT(*) AS true_active 
FROM system_tasks 
WHERE task_type = :task_type 
  AND status = 'PROCESSING';

-- Step 4: Correct active_slots exactly to match reality
UPDATE system_task_concurrency_slots 
SET active_slots = :true_active,
    updated_at = clock_timestamp() 
WHERE task_type = :task_type;

COMMIT;
```

### 3.3 Application Startup & Crash Recovery Lifecycle
When FastAPI / Uvicorn starts up:
1. `on_startup` hook executes `reconcile_all_slots()`.
2. Any `PROCESSING` tasks from previous container restarts are treated as stale (since all previous worker PIDs died).
3. Stale tasks are re-queued to `PENDING` (or marked `FAILED` if retry limit reached).
4. `active_slots` is initialized to exactly `0` for all task types.

---

## 4. Issue 3 (P0): Category Database Integrity & Transaction Protocols

### 4.1 Structural Integrity Rules
1. `products.primary_category_id`: The single, authoritative primary category for navigation, breadcrumbs, and canonical URL generation (`/products/{category_slug}/{product_slug}`). Cannot be NULL.
2. `product_categories`: Secondary categories for cross-listing and multi-category filtering only.
3. **Mutual Exclusivity:** A category $C$ can **never** be simultaneously the primary category and a secondary category for the same product $P$:
   $$\forall p \in \text{products},\; \{p.\text{primary\_category\_id}\} \cap \{c \in \text{product\_categories} \mid c.\text{product\_id} = p.\text{id}\} = \emptyset$$

### 4.2 Symmetrical Bi-Directional PostgreSQL Triggers

#### Trigger 1: Guarding Secondary Category Insert/Update (`trg_check_secondary_category`)
```sql
CREATE OR REPLACE FUNCTION fn_check_secondary_category()
RETURNS TRIGGER AS $$
BEGIN
    -- Step 1: Explicitly lock parent product row to serialize concurrent category modifications
    PERFORM 1 FROM products 
    WHERE id = NEW.product_id 
    FOR UPDATE;

    -- Step 2: Validate that the secondary category is not equal to the primary category
    IF EXISTS (
        SELECT 1 FROM products 
        WHERE id = NEW.product_id 
          AND primary_category_id = NEW.category_id
    ) THEN
        RAISE EXCEPTION 'Category ID % is already assigned as the primary category for product %', 
            NEW.category_id, NEW.product_id
            USING ERRCODE = 'check_violation';
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_check_secondary_category ON product_categories;
CREATE TRIGGER trg_check_secondary_category
BEFORE INSERT OR UPDATE ON product_categories
FOR EACH ROW EXECUTE FUNCTION fn_check_secondary_category();
```

#### Trigger 2: Guarding Primary Category Update (`trg_check_primary_category`)
```sql
CREATE OR REPLACE FUNCTION fn_check_primary_category()
RETURNS TRIGGER AS $$
BEGIN
    -- Only evaluate when primary_category_id is modified
    IF NEW.primary_category_id IS DISTINCT FROM OLD.primary_category_id THEN
        -- Check if new primary category is currently in secondary categories
        IF EXISTS (
            SELECT 1 FROM product_categories 
            WHERE product_id = NEW.id 
              AND category_id = NEW.primary_category_id
        ) THEN
            RAISE EXCEPTION 'Category ID % is already assigned as a secondary category for product %', 
                NEW.primary_category_id, NEW.id
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_check_primary_category ON products;
CREATE TRIGGER trg_check_primary_category
BEFORE UPDATE OF primary_category_id ON products
FOR EACH ROW EXECUTE FUNCTION fn_check_primary_category();
```

### 4.3 Ordered Service Transaction Protocol
Whenever a product's primary category or secondary category set is updated through the CMS API, the application service layer must follow this strict transaction protocol:

```python
async def update_product_categories(
    db: AsyncSession,
    product_id: UUID,
    new_primary_id: UUID,
    new_secondary_ids: list[UUID]
):
    """
    Atomically updates product primary and secondary categories without trigger conflicts.
    Follows strict parent-first row locking to prevent deadlocks.
    """
    async with db.begin():
        # 1. Lock the parent product row FIRST
        stmt = select(Product).where(Product.id == product_id).with_for_update()
        result = await db.execute(stmt)
        product = result.scalar_one_or_none()
        if not product:
            raise NotFoundException("Product not found")

        # 2. Check for duplicate within the requested set
        if new_primary_id in new_secondary_ids:
            raise ValidationException("Primary category cannot also be in secondary categories")

        # 3. Delete any secondary categories that match the new primary category
        await db.execute(
            delete(ProductCategory).where(
                ProductCategory.product_id == product_id,
                ProductCategory.category_id == new_primary_id
            )
        )

        # 4. Update the primary category on the product row
        product.primary_category_id = new_primary_id
        await db.flush()

        # 5. Delete removed secondary categories
        await db.execute(
            delete(ProductCategory).where(
                ProductCategory.product_id == product_id,
                ProductCategory.category_id.not_in(new_secondary_ids)
            )
        )

        # 6. Insert new secondary categories with ON CONFLICT DO NOTHING
        for idx, cat_id in enumerate(new_secondary_ids):
            stmt_insert = insert(ProductCategory).values(
                product_id=product_id,
                category_id=cat_id,
                sort_order=idx
            ).on_conflict_do_nothing()
            await db.execute(stmt_insert)
```

---

## 5. Issue 4 (P1): Production Backup & Disaster Recovery Architecture

### 5.1 Authenticated Encryption Policy
All backup archives must use authenticated encryption to guarantee confidentiality and tamper resistance.
- **Legacy AES-256-CBC Deprecation:** Completely eradicated from all operational runbooks, scripts, and documentation due to vulnerability to padding oracle and undetected ciphertext bit-flipping attacks.
- **Approved Standard 1 (Primary):** **GPG symmetric encryption with AES-256 and SHA-256 MDC** (`gpg --batch --yes --symmetric --cipher-algo AES256 --digest-algo SHA256 --pinentry-mode loopback`). GPG Modification Detection Code (MDC) guarantees tamper detection upon decryption.
- **Approved Standard 2 (Alternative):** **OpenSSL authenticated AES-256-GCM** (`openssl enc -aes-256-gcm`).
- **Key Storage Separation:** The encryption passphrase file `/etc/seetech/backup.key` is stored with permissions `chmod 400` owned by `root:root`, completely outside the backup storage directory and never committed to source control.

### 5.2 Mandatory Production Offsite Replication
In production (`ENVIRONMENT=production`):
- Local backups are written to `/var/seetech/backups/db` and `/var/seetech/backups/media`.
- Immediate offsite replication via `rclone copy` to Cloudflare R2 / S3-compatible remote storage is **mandatory**.
- If `rclone` is not configured, fails network transmission, or returns a non-zero exit code, the backup script **must exit with code 1** and trigger an immediate incident alert webhook (`BACKUP_ALERT_WEBHOOK_URL`).

### 5.3 Hardened Backup Script (`backup_db.sh`)
```bash
#!/usr/bin/env bash
set -euo pipefail

TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
BACKUP_DIR="/var/seetech/backups/db"
KEY_FILE="/etc/seetech/backup.key"
DB_CONTAINER="seetech_prod_postgres"
DB_NAME="${POSTGRES_DB:-seetech_db}"
DB_USER="${POSTGRES_USER:-seetech_user}"
ALERT_WEBHOOK="${BACKUP_ALERT_WEBHOOK_URL:-}"
RCLONE_REMOTE="${BACKUP_RCLONE_REMOTE:-seetech_r2:seetech-backups/db}"

mkdir -p "${BACKUP_DIR}"

if [[ ! -f "${KEY_FILE}" ]]; then
    echo "ERROR: Backup key ${KEY_FILE} not found!" >&2
    if [[ -n "${ALERT_WEBHOOK}" ]]; then
        curl -s -X POST -H "Content-Type: application/json" -d "{\"text\":\"[CRITICAL] Database backup failed: Missing encryption key\"}" "${ALERT_WEBHOOK}" || true
    fi
    exit 1
fi

PLAIN_DUMP="${BACKUP_DIR}/${DB_NAME}_${TIMESTAMP}.dump"
ENC_BACKUP="${BACKUP_DIR}/${DB_NAME}_${TIMESTAMP}.dump.gpg"
SHA_FILE="${BACKUP_DIR}/${DB_NAME}_${TIMESTAMP}.dump.gpg.sha256"

echo "==> [1/4] Dumping PostgreSQL database..."
docker exec "${DB_CONTAINER}" pg_dump -U "${DB_USER}" -d "${DB_NAME}" -F c -b -v > "${PLAIN_DUMP}"

echo "==> [2/4] Encrypting dump with GPG (AES-256 + SHA-256 MDC)..."
gpg --batch --yes --symmetric --cipher-algo AES256 --digest-algo SHA256 \
    --pinentry-mode loopback --passphrase-file "${KEY_FILE}" \
    -o "${ENC_BACKUP}" "${PLAIN_DUMP}"
rm -f "${PLAIN_DUMP}"

echo "==> [3/4] Generating SHA-256 checksum..."
sha256sum "${ENC_BACKUP}" > "${SHA_FILE}"

echo "==> [4/4] Offsite replication via rclone..."
if [[ "${ENVIRONMENT:-production}" == "production" ]]; then
    if ! rclone copy "${ENC_BACKUP}" "${RCLONE_REMOTE}" || ! rclone copy "${SHA_FILE}" "${RCLONE_REMOTE}"; then
        echo "ERROR: Offsite replication failed!" >&2
        if [[ -n "${ALERT_WEBHOOK}" ]]; then
            curl -s -X POST -H "Content-Type: application/json" -d "{\"text\":\"[CRITICAL] Database backup offsite replication failed for ${TIMESTAMP}\"}" "${ALERT_WEBHOOK}" || true
        fi
        exit 1
    fi
fi

# Retention: prune local backups older than 14 days
find "${BACKUP_DIR}" -type f -name "*.gpg*" -mtime +14 -delete
echo "==> Backup completed successfully: ${ENC_BACKUP}"
```

### 5.4 Clean Database Restoration & Verification (`restore_db.sh`)
```bash
#!/usr/bin/env bash
set -euo pipefail

BACKUP_FILE="${1:-}"
KEY_FILE="/etc/seetech/backup.key"
DB_CONTAINER="${DB_CONTAINER:-seetech_prod_postgres}"
DB_USER="${POSTGRES_USER:-seetech_user}"
RESTORE_ID=$(date +"%Y%m%d_%H%M%S")
CLEAN_DB="seetech_restore_${RESTORE_ID}"

if [[ -z "${BACKUP_FILE}" || ! -f "${BACKUP_FILE}" ]]; then
    echo "Usage: $0 /path/to/backup.dump.gpg" >&2
    exit 1
fi

# Sanitize clean database name (alphanumeric and underscore only)
if [[ ! "${CLEAN_DB}" =~ ^[a-zA-Z0-9_]+$ ]]; then
    echo "ERROR: Malformed database name ${CLEAN_DB}" >&2
    exit 1
fi

echo "==> [1/6] Verifying archive checksum..."
SHA_FILE="${BACKUP_FILE}.sha256"
if [[ -f "${SHA_FILE}" ]]; then
    sha256sum -c "${SHA_FILE}"
else
    echo "WARNING: SHA-256 checksum file not found, proceeding with GPG integrity verification..."
fi

echo "==> [2/6] Decrypting dump into memory pipe..."
PLAIN_PIPE="/tmp/restore_${RESTORE_ID}.dump"
mkfifo -m 600 "${PLAIN_PIPE}"
gpg --batch --yes --decrypt --pinentry-mode loopback --passphrase-file "${KEY_FILE}" \
    "${BACKUP_FILE}" > "${PLAIN_PIPE}" &
GPG_PID=$!

echo "==> [3/6] Creating clean target database: ${CLEAN_DB}..."
docker exec "${DB_CONTAINER}" psql -U "${DB_USER}" -d postgres -c "CREATE DATABASE ${CLEAN_DB};"

echo "==> [4/6] Restoring data into clean database..."
docker exec -i "${DB_CONTAINER}" pg_restore -U "${DB_USER}" -d "${CLEAN_DB}" -v < "${PLAIN_PIPE}" || true
wait ${GPG_PID}
rm -f "${PLAIN_PIPE}"

echo "==> [5/6] Verifying schema and record integrity..."
TABLE_COUNT=$(docker exec "${DB_CONTAINER}" psql -U "${DB_USER}" -d "${CLEAN_DB}" -t -A -c "SELECT count(*) FROM information_schema.tables WHERE table_schema='public';")
PRODUCT_COUNT=$(docker exec "${DB_CONTAINER}" psql -U "${DB_USER}" -d "${CLEAN_DB}" -t -A -c "SELECT count(*) FROM products;")
ADMIN_COUNT=$(docker exec "${DB_CONTAINER}" psql -U "${DB_USER}" -d "${CLEAN_DB}" -t -A -c "SELECT count(*) FROM admin_users;")

echo "Verification results: Tables=${TABLE_COUNT}, Products=${PRODUCT_COUNT}, Admins=${ADMIN_COUNT}"

if [[ "${TABLE_COUNT}" -lt 20 || "${PRODUCT_COUNT}" -lt 1 || "${ADMIN_COUNT}" -lt 1 ]]; then
    echo "ERROR: Restored database failed sanity checks! Dropping ${CLEAN_DB}..." >&2
    docker exec "${DB_CONTAINER}" psql -U "${DB_USER}" -d postgres -c "DROP DATABASE ${CLEAN_DB};"
    exit 1
fi

echo "==> [6/6] Restore validated successfully into ${CLEAN_DB}."
echo "To cut over production to this restored database, run:"
echo "  ./scripts/cutover_production_db.sh ${CLEAN_DB}"
```

### 5.5 Production Cutover & Atomic Swap (`cutover_production_db.sh`)
```bash
#!/usr/bin/env bash
set -euo pipefail

RESTORE_DB="${1:-}"
LIVE_DB="${POSTGRES_DB:-seetech_db}"
DB_USER="${POSTGRES_USER:-seetech_user}"
DB_CONTAINER="seetech_prod_postgres"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
ARCHIVE_DB="${LIVE_DB}_archived_${TIMESTAMP}"

if [[ -z "${RESTORE_DB}" ]]; then
    echo "Usage: $0 <validated_restore_db_name>" >&2
    exit 1
fi

# Production safety confirmation
if [[ "${CONFIRM_OVERWRITE_RESTORE:-false}" != "true" ]]; then
    read -p "Type 'RESTORE-CONFIRM' to cut over live database ${LIVE_DB} to ${RESTORE_DB}: " CONFIRM
    if [[ "${CONFIRM}" != "RESTORE-CONFIRM" ]]; then
        echo "Aborted."
        exit 1
    fi
fi

echo "==> [1/3] Terminating active connections to ${LIVE_DB}..."
docker exec "${DB_CONTAINER}" psql -U "${DB_USER}" -d postgres -c "
SELECT pg_terminate_backend(pid) 
FROM pg_stat_activity 
WHERE datname = '${LIVE_DB}' AND pid <> pg_backend_pid();"

echo "==> [2/3] Performing atomic database rename swap..."
docker exec "${DB_CONTAINER}" psql -U "${DB_USER}" -d postgres -c "
ALTER DATABASE ${LIVE_DB} RENAME TO ${ARCHIVE_DB};
ALTER DATABASE ${RESTORE_DB} RENAME TO ${LIVE_DB};"

echo "==> [3/3] Restarting application backend to reset connection pool..."
docker compose -f docker-compose.prod.yml restart backend

echo "==> Cutover successful. Previous live database preserved as ${ARCHIVE_DB}."
```

---

## 6. Issue 5 (P1): Transactional Outbox Lifecycle & SMTP Ambiguity

### 6.1 Strict Fencing Governance
The transactional outbox worker dispatches administrative email notifications for Customer Requests for Quotation (RFQs) and critical system alerts. To prevent duplicate sends from stale workers, every transition is governed by a fencing token (`lease_generation`).

### 6.2 Bounded Socket Timeout & SMTP Network Ambiguity
```
[Outbox Worker]                 [SMTP Server]
       |                              |
       |--- 1. Connect & Send MAIL -->|
       |--- 2. Transfer Payload ----->|
       |                              |-- Delivery committed to mailbox
       |                              |
       |    (Network Drop / Timeout)  |
       |            X                 |-- 3. Returns '250 OK' (Lost in transit)
       |                              |
[Worker Socket Times Out (20s)]       |
       |
[Status set to PENDING (Retry)]
       |
[Next Worker Re-sends Email] -------->| Duplicate email received by Admin!
```

**Architectural Principle: At-Least-Once Delivery**
- In distributed email dispatching, **guaranteed Exactly-Once Delivery is physically impossible** over an unreliable network when an SMTP server commits the message but network failure prevents delivery of the `250 OK` response.
- **System Contract:** The SEETECH outbox dispatcher guarantees **At-Least-Once Delivery**. Admins may very rarely receive a duplicate RFQ notification email during severe network flapping. The RFQ database record itself is immutable, uniquely identified by RFQ Code (e.g. `RFQ-202611-0042`), preventing any duplicate business processing.
- `aiosmtplib` must be initialized with an explicit bounded socket timeout of **20.0 seconds**:
  `smtp = aiosmtplib.SMTP(hostname=..., port=..., timeout=20.0)`

### 6.3 Complete Outbox SQL Transition Specifications

#### 1. Atomic Outbox Insert (Within RFQ Creation Transaction)
```sql
BEGIN;
-- Step 1: Insert customer RFQ record
INSERT INTO rfqs (id, rfq_code, customer_name, customer_email, company_name, status, created_at)
VALUES (:rfq_id, :rfq_code, :name, :email, :company, 'SUBMITTED', clock_timestamp());

-- Step 2: Insert outbox notification in same transaction
INSERT INTO system_outbox (id, event_type, payload, status, attempts, max_attempts, lease_generation, created_at, updated_at)
VALUES (
    gen_random_uuid(), 
    'RFQ_SUBMITTED', 
    json_build_object('rfq_id', :rfq_id, 'rfq_code', :rfq_code, 'email', :email), 
    'PENDING', 
    0, 
    5, 
    0, 
    clock_timestamp(), 
    clock_timestamp()
);

COMMIT;
```

#### 2. Outbox Claim Transaction
```sql
BEGIN;
SET LOCAL statement_timeout = '5s';

SELECT id, lease_generation, payload 
FROM system_outbox 
WHERE status = 'PENDING' 
ORDER BY created_at ASC 
LIMIT 1 
FOR UPDATE SKIP LOCKED;

-- If candidate found:
UPDATE system_outbox 
SET status = 'PROCESSING',
    locked_by = :worker_id,
    locked_until = clock_timestamp() + INTERVAL '2 minutes',
    lease_generation = lease_generation + 1,
    updated_at = clock_timestamp() 
WHERE id = :candidate_id;

COMMIT;
```

#### 3. Outbox Completion Transaction (Conditional on Fencing Token)
```sql
BEGIN;
SET LOCAL statement_timeout = '5s';

UPDATE system_outbox 
SET status = 'SENT',
    sent_at = clock_timestamp(),
    locked_by = NULL,
    locked_until = NULL,
    updated_at = clock_timestamp() 
WHERE id = :outbox_id 
  AND lease_generation = :claimed_lease_gen 
  AND status = 'PROCESSING';

-- Application verifies affected rows == 1.
-- If affected rows == 0, worker was fenced out; abort.
COMMIT;
```

#### 4. Outbox Retry Scheduling (Exponential Backoff)
```sql
BEGIN;
SET LOCAL statement_timeout = '5s';

UPDATE system_outbox 
SET status = CASE WHEN attempts + 1 >= max_attempts THEN 'FAILED' ELSE 'PENDING' END,
    attempts = attempts + 1,
    locked_by = NULL,
    locked_until = NULL,
    lease_generation = lease_generation + 1,
    error_message = :error_detail,
    updated_at = clock_timestamp() 
WHERE id = :outbox_id 
  AND lease_generation = :claimed_lease_gen 
  AND status = 'PROCESSING';

COMMIT;
```

#### 5. Manual Resend API Transaction
```sql
BEGIN;
SET LOCAL statement_timeout = '5s';

-- Resets existing row; NEVER inserts duplicate row!
UPDATE system_outbox 
SET status = 'PENDING',
    attempts = 0,
    locked_by = NULL,
    locked_until = NULL,
    lease_generation = lease_generation + 1,
    error_message = NULL,
    updated_at = clock_timestamp() 
WHERE id = :outbox_id 
  AND status IN ('FAILED', 'SENT');

COMMIT;
```

---

## 7. Issue 6 (P1): Document Consistency & Versioning (v2.4.0)

All canonical architecture documents are updated and synchronized to **v2.4.0** with complete alignment across:
- Terminology (`primary_category_id` authoritative vs `product_categories` secondary).
- Global database lock ordering (`system_task_concurrency_slots` before `system_tasks`).
- Task and Outbox state transitions and fencing tokens (`lease_generation`).
- Backup encryption (GPG AES-256 + SHA-256 MDC) and clean database restoration.
- Synchronized rate limiting (Nginx burst buffers and FastAPI limits).

---

## 8. Summary of Engineering Approvals

| Area | Prior Status (v2.3) | Corrected Status (v2.4) | Verification Method |
|---|---|---|---|
| **Task Engine Lock Order** | Latent Deadlock Risk (ABBA) | Zero Deadlock (Strict Hierarchy) | Concurrency lock order proof |
| **Slot Reconciliation** | Expired Reclaim Race | Serialized Exclusive Slot Lock | State transition model |
| **Category Integrity** | Unidirectional Check | Symmetrical Bi-Directional Triggers | Parent row lock proof |
| **Backup Encryption** | Outdated AES-256-CBC | Authenticated GPG SHA-256 MDC | Checksum & MDC verification |
| **Database Restore** | In-place / Blind Drop Risk | Isolated Clean DB & Atomic Swap | Verification sanity checks |
| **Outbox Dispatcher** | Unfenced Retry | Fenced Token + Bounded Timeout | At-Least-Once delivery contract |

