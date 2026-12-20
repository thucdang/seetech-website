# SEETECH Digital Platform — Phase 0 Version 2.3 Technical Corrections

**Document Version:** 2.3.0  
**Date:** November 2026  
**Status:** Authoritative Engineering Corrections Specification  
**Roles:** Principal Software Architect, PostgreSQL Engineer, Site Reliability Engineer  

---

## 1. Issue 1 (P0): Task Concurrency Slot Accounting Redesign

### 1.1 The Original Flaw
In Version 2.2.0, the task claiming query incremented `system_task_concurrency_slots.active_slots` every time a task was claimed. This created an acute slot leakage bug whenever an expired `PROCESSING` task was reclaimed:
1. **Worker A** claims Task 1 (type `PDF_CHUNK_EXTRACTION`): `active_slots` transitions from 0 to 1.
2. **Worker A** crashes or stalls.
3. The lease expires (`locked_until < clock_timestamp()`).
4. **Worker B** reclaims Task 1: The v2.2 query incremented `active_slots` again! `active_slots` transitions from 1 to 2.
5. **Worker B** completes Task 1: `active_slots` decrements from 2 to 1.
6. **Result:** Zero tasks are running, yet `active_slots = 1`. If `max_concurrent_slots = 2`, half of the system's concurrency capacity is permanently lost. Repeating this once more completely freezes the task queue.

### 1.2 The Corrected Design
A task occupies **exactly one slot throughout its active execution lifecycle**, regardless of how many times it is reclaimed:
- **Initial Claim (`PENDING` $\to$ `PROCESSING`):** Consumes an available slot (`active_slots = active_slots + 1`). Requires `active_slots < max_concurrent_slots`.
- **Expired Reclaim (`PROCESSING` $\to$ `PROCESSING`):** Transfers ownership of the **already-occupied slot** to the new worker. `active_slots` is **NOT incremented**.
- **Exit Transitions (`PROCESSING` $\to$ `COMPLETED` / `FAILED` / `CANCELLED` / `PENDING`):** Releases the slot atomically (`active_slots = GREATEST(0, active_slots - 1)`).
- **Check Constraint:** `CHECK (active_slots >= 0 AND active_slots <= max_concurrent_slots)`.
- **Atomic Slot Reconciliation:** Periodically syncs `active_slots` with the exact count of unexpired `PROCESSING` tasks.

---

### 1.3 Corrected SQL Transaction Examples

#### 1. Initial Claim (PENDING Tasks Only)
Requires an available slot. Atomically increments `active_slots` and claims task:
```sql
WITH available_slot AS (
    SELECT task_type 
    FROM system_task_concurrency_slots
    WHERE active_slots < max_concurrent_slots
    FOR UPDATE
),
candidate_task AS (
    SELECT t.id, t.task_type
    FROM system_tasks t
    JOIN available_slot s ON t.task_type = s.task_type
    WHERE t.status = 'PENDING' AND t.scheduled_at <= clock_timestamp()
    ORDER BY t.scheduled_at ASC
    FOR UPDATE SKIP LOCKED
    LIMIT 1
),
claim_task AS (
    UPDATE system_tasks t
    SET status = 'PROCESSING',
        locked_by_worker = :worker_id,
        lease_generation = t.lease_generation + 1,
        locked_until = clock_timestamp() + INTERVAL '5 minutes',
        last_heartbeat = clock_timestamp(),
        started_at = COALESCE(t.started_at, clock_timestamp()),
        attempts = t.attempts + 1
    FROM candidate_task c
    WHERE t.id = c.id
    RETURNING t.id, t.task_type, t.payload, t.attempts, t.max_attempts, t.checkpoint_data, t.lease_generation
)
UPDATE system_task_concurrency_slots s
SET active_slots = active_slots + 1
FROM claim_task c
WHERE s.task_type = c.task_type
RETURNING c.*;
```

#### 2. Expired Task Reclaim (PROCESSING Tasks with Expired Lease)
Reclaims an existing slot without incrementing `active_slots`:
```sql
WITH candidate_stale_task AS (
    SELECT id, task_type
    FROM system_tasks
    WHERE status = 'PROCESSING' AND locked_until < clock_timestamp()
    ORDER BY scheduled_at ASC
    FOR UPDATE SKIP LOCKED
    LIMIT 1
)
UPDATE system_tasks t
SET locked_by_worker = :worker_id,
    lease_generation = t.lease_generation + 1,
    locked_until = clock_timestamp() + INTERVAL '5 minutes',
    last_heartbeat = clock_timestamp(),
    attempts = t.attempts + 1
FROM candidate_stale_task c
WHERE t.id = c.id
RETURNING t.id, t.task_type, t.payload, t.attempts, t.max_attempts, t.checkpoint_data, t.lease_generation;
-- Notice: system_task_concurrency_slots is NOT modified because the slot was already counted!
```

#### 3. Worker Heartbeat
Renews lease while validating fencing token:
```sql
UPDATE system_tasks
SET locked_until = clock_timestamp() + INTERVAL '5 minutes',
    last_heartbeat = clock_timestamp()
WHERE id = :task_id 
  AND lease_generation = :my_generation 
  AND locked_by_worker = :worker_id;
-- If rows_affected == 0, worker has been fenced out and must terminate!
```

#### 4. Successful Completion
Frees slot and writes output:
```sql
WITH finish_task AS (
    UPDATE system_tasks
    SET status = 'COMPLETED',
        result = :result_json,
        finished_at = clock_timestamp(),
        progress_percentage = 100,
        current_stage = 'COMPLETED'
    WHERE id = :task_id 
      AND lease_generation = :my_generation
    RETURNING task_type
)
UPDATE system_task_concurrency_slots s
SET active_slots = GREATEST(0, active_slots - 1)
FROM finish_task f
WHERE s.task_type = f.task_type;
```

#### 5. Retry Scheduling (Backoff)
Returns task to `PENDING` and frees the slot so other tasks can run during backoff:
```sql
WITH retry_task AS (
    UPDATE system_tasks
    SET status = 'PENDING',
        scheduled_at = clock_timestamp() + (:backoff_seconds * INTERVAL '1 second'),
        locked_until = NULL,
        locked_by_worker = NULL,
        last_error = :error_message
    WHERE id = :task_id 
      AND lease_generation = :my_generation
    RETURNING task_type
)
UPDATE system_task_concurrency_slots s
SET active_slots = GREATEST(0, active_slots - 1)
FROM retry_task r
WHERE s.task_type = r.task_type;
```

#### 6. Permanent Failure (Max Attempts Exceeded)
Frees slot and records failure:
```sql
WITH fail_task AS (
    UPDATE system_tasks
    SET status = 'FAILED',
        finished_at = clock_timestamp(),
        last_error = :error_message
    WHERE id = :task_id 
      AND lease_generation = :my_generation
    RETURNING task_type
)
UPDATE system_task_concurrency_slots s
SET active_slots = GREATEST(0, active_slots - 1)
FROM fail_task f
WHERE s.task_type = f.task_type;
```

#### 7. Cancellation
Frees slot upon administrative cancellation:
```sql
WITH cancel_task AS (
    UPDATE system_tasks
    SET status = 'CANCELLED',
        finished_at = clock_timestamp(),
        last_error = 'Cancelled by administrator'
    WHERE id = :task_id 
      AND status IN ('PENDING', 'PROCESSING')
    RETURNING task_type, status
)
UPDATE system_task_concurrency_slots s
SET active_slots = GREATEST(0, active_slots - 1)
FROM cancel_task c
WHERE s.task_type = c.task_type AND c.status = 'PROCESSING';
```

#### 8. Graceful Worker Shutdown
Worker releases uncompleted tasks back to `PENDING` during graceful drain:
```sql
WITH release_task AS (
    UPDATE system_tasks
    SET status = 'PENDING',
        locked_until = NULL,
        locked_by_worker = NULL,
        scheduled_at = clock_timestamp()
    WHERE id = :task_id 
      AND lease_generation = :my_generation
    RETURNING task_type
)
UPDATE system_task_concurrency_slots s
SET active_slots = GREATEST(0, active_slots - 1)
FROM release_task r
WHERE s.task_type = r.task_type;
```

#### 9. Atomic Slot Reconciliation (Runs every 60s or on startup)
Recalculates `active_slots` to match actual live unexpired `PROCESSING` tasks, healing any drift caused by unexpected database restarts:
```sql
WITH live_counts AS (
    SELECT task_type, COUNT(*) as live_active
    FROM system_tasks
    WHERE status = 'PROCESSING' AND locked_until >= clock_timestamp()
    GROUP BY task_type
)
UPDATE system_task_concurrency_slots s
SET active_slots = COALESCE(l.live_active, 0)
FROM (SELECT task_type FROM system_task_concurrency_slots FOR UPDATE) locked_slots
LEFT JOIN live_counts l ON locked_slots.task_type = l.task_type
WHERE s.task_type = locked_slots.task_type;
```

---

## 2. Issue 2 (P0): Category Transaction Ordering & Protection Boundaries

### 2.1 The Original Flaw
In Version 2.2.0, the transaction protocol attempted to update `products.primary_category_id` before deleting the matching row from `product_categories`. The trigger `trg_check_primary_category_not_secondary` fires `BEFORE UPDATE OF primary_category_id ON products` and checks if the new category exists in `product_categories`. Because the row had not yet been deleted, the trigger immediately raised an exception and aborted the transaction.

### 2.2 Corrected Transaction Protocol & Locking Order
To prevent deadlock and pass all validation triggers:
1. `BEGIN;`
2. **Lock Product Row Exclusively:** `SELECT id FROM products WHERE id = :product_id FOR UPDATE;` (serializes all category changes for this product across all concurrent workers).
3. **Delete the Candidate Category from `product_categories`:** Remove category `:new_primary_id` from `product_categories` where `product_id = :product_id`.
4. **Update Primary Category:** `UPDATE products SET primary_category_id = :new_primary_id WHERE id = :product_id;` (Trigger executes; passes because category was deleted in step 3).
5. **Insert Secondary Categories:** Insert remaining secondary categories into `product_categories`. (Trigger executes; passes because none equal `:new_primary_id`).
6. `COMMIT;`

### 2.3 Protection Boundary Evaluation
- **Application Boundary:** The FastAPI catalog service strictly executes the 6-step protocol above.
- **Database Boundary:** What if an operator executes raw SQL in `psql` or an Alembic migration runs?
  - Triggers on `product_categories` acquire a row-share lock on `products` via standard foreign key checks.
  - To prevent concurrent write races outside the service layer, the trigger on `product_categories` executes:
    `PERFORM 1 FROM products WHERE id = NEW.product_id FOR UPDATE;`
  - Because both the service layer and database triggers lock `products` first and then mutate `product_categories`, all transactions follow a strict global locking hierarchy:
    $$\text{Lock Order: } \text{products} \longrightarrow \text{product\_categories}$$
  - This eliminates deadlocks and protects data integrity even if queries bypass the application service layer.

---

## 3. Issue 3 (P1): Authenticated Backup Encryption & Mandatory Offsite Delivery

### 3.1 Authenticated Encryption: OpenSSL AES-256-GCM / GPG MDC
- Unauthenticated encryption (AES-256-CBC) is vulnerable to bit-flipping and padding oracle attacks.
- Version 2.3 mandates **AES-256-GCM** with authenticated authentication tags or **GPG with SHA-256 Modification Detection Code (MDC)**.
- Any modification, bit rot, or tampering causes the decryption command to abort immediately with exit code 1 before passing any data to `psql`.

### 3.2 Mandatory Offsite Delivery in Production
- In production, offsite delivery via `rclone` to an isolated cloud vault (S3 / Cloudflare R2 / Remote VPS) is **strictly mandatory**.
- If `rclone` is unconfigured or upload fails, the backup script exits with exit code 1 and dispatches an alert.
- Monitored via Dead Man's Snitch / Healthchecks.io: If a successful backup ping is not received every 25 hours, SRE is alerted to investigate missing backups.

### 3.3 Key Separation & Plaintext Secret Hygiene
- Encryption keys are stored in `/opt/seetech/keys/backup_enc.key` with `chmod 400`, owned by `root`.
- The decryption key is **never backed up to the same destination as the backup archive**.
- Configuration backups (`.env.prod`) are encrypted individually before transfer. Plaintext secrets are never archived.

---

## 4. Issue 4 (P1): Clean Target Database Restoration Procedure

### 4.1 The Original Flaw
The previous script restored dumps directly into the active container database. If the restore failed halfway, the production database was left corrupted.

### 4.2 The Corrected Procedure
1. Decrypt and verify authentication tag of backup file into a temporary staging path.
2. Verify gzip stream validity: `gzip -t`.
3. Provision a **clean target database**: `CREATE DATABASE seetech_restore_<timestamp>;`.
4. Restore SQL dump into the clean target database.
5. Run automated verification suite:
   - Check table counts against expected thresholds (`products > 0`, `categories > 0`).
   - Validate foreign key consistency.
   - Cross-check `media_files.storage_path` against physical files on the restored media volume.
6. **Zero-Downtime Atomic Swap (if restoring production):**
   ```sql
   ALTER DATABASE seetech_db RENAME TO seetech_db_old_<timestamp>;
   ALTER DATABASE seetech_restore_<timestamp> RENAME TO seetech_db;
   ```
7. Destruction safety: Target defaults to staging. Production restore requires `CONFIRM_OVERWRITE_RESTORE=true` and explicit CLI typing `RESTORE-CONFIRM`.

---

## 5. Issue 5 (P1): Transactional Outbox Lifecycle & SMTP Ambiguity

### 5.1 Fencing Governance on Every State Transition
Every outbox claim increments `lease_generation = lease_generation + 1`. Every update (`SENT`, `FAILED`, `PENDING` retry) requires matching `lease_generation`, eliminating zombie dispatcher overwrites.

### 5.2 Explicit Acknowledgement of At-Least-Once Delivery
- Network partitions between application and SMTP relay can result in the relay transmitting an email while the network drops before sending `250 OK`.
- The platform explicitly operates under **At-Least-Once Delivery**. Possible duplicate emails are accepted as an inevitable property of distributed SMTP relays.
- RFQ leads are committed to PostgreSQL prior to and independently of SMTP availability.

### 5.3 Manual Resend Without Duplicate Rows
Calling CMS manual resend resets the **existing** row in `outbox_notifications`:
```sql
UPDATE outbox_notifications
SET status = 'PENDING',
    attempts = 0,
    scheduled_at = clock_timestamp(),
    lease_generation = lease_generation + 1,
    last_error = NULL
WHERE id = :notification_id AND rfq_id = :rfq_id;
```
This avoids creating orphan or duplicate notification rows.

---

## 6. Issue 6 (P1): Rate Limit Synchronization Across Nginx & FastAPI

### 6.1 Unified Multi-Tier Rate Limiting Policy
The contradiction between Nginx (5r/m) and API docs (5r/h) has been resolved into a synchronized multi-tier policy:

| Traffic Tier | Target Endpoint | Nginx Edge Limit | FastAPI Application Limit | Behavior on Limit Exceeded |
|---|---|---|---|---|
| **Public B2B RFQ** | `POST /api/v1/public/rfq` | **10 requests/hour/IP** (burst=3 nodelay) | 10 submissions/hour/IP + 5-min deduplication | HTTP 429 Too Many Requests with `Retry-After: 3600` |
| **Admin Login** | `POST /api/v1/admin/auth/login` | **5 requests/minute/IP** (burst=2 nodelay) | 5 failed attempts per 15 mins per IP/user | HTTP 429 on Nginx; HTTP 423 Locked on FastAPI |
| **General Public API** | `GET /api/v1/public/*` | **30 requests/second/IP** (burst=50 nodelay) | Global token bucket limiter | HTTP 429 Too Many Requests |

### 6.2 Cloudflare Real-IP & Direct VPS Fallback
- Production Nginx restores real visitor IP from `CF-Connecting-IP` across Cloudflare CIDR blocks.
- If traffic accesses the VPS directly (e.g. staging or emergency DNS bypass), Nginx safely falls back to `$remote_addr`.

