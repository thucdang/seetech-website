# SEETECH Digital Platform — Phase 0 v2.4 Comprehensive Test Matrix

**Document Version:** 2.4.0 (Final Engineering Audit & Test Specification)  
**Date:** November 2026  
**Status:** Mandatory Validation Gate Matrix  
**Target Gate:** Phase 1 Implementation Prerequisites  

---

## 1. Test Matrix Overview & Conventions

This test matrix formalizes all validation scenarios required to verify the technical corrections defined in `PHASE_0_V2_4_TECHNICAL_CORRECTIONS.md`. Every test specifies:
- **Test ID:** Unique identifier (`CAT-xxx`, `TASK-xxx`, `RECON-xxx`, `BAK-xxx`, `OUT-xxx`, `SEC-xxx`, `PERF-xxx`).
- **Risk Addressed:** Concrete architectural vulnerability mitigated.
- **Preconditions:** Initial database, container, or network state.
- **Test Steps:** Exact deterministic execution sequence.
- **Expected Result:** Pass criterion.
- **Failure Condition:** Observable behavior indicating regression or failure.
- **Automation Feasibility:** CI pipeline vs staging vs manual execution.

---

## 2. Domain 1: Category Database Integrity & Concurrent Updates

### Test ID: `CAT-001`
- **Risk Addressed:** Primary category inadvertently assigned as a secondary category via CMS.
- **Preconditions:** Product $P_1$ exists with `primary_category_id = C_1`. Category $C_2$ exists.
- **Test Steps:**
  1. Execute `INSERT INTO product_categories (product_id, category_id, sort_order) VALUES (P_1, C_1, 1);`.
- **Expected Result:** PostgreSQL raises exception `check_violation` with message `"Category ID ... is already assigned as the primary category for product ..."`. Transaction aborts.
- **Failure Condition:** Row inserts successfully into `product_categories`.
- **Automation Feasibility:** Automated (Pytest / Alembic Migration Test).

### Test ID: `CAT-002`
- **Risk Addressed:** Changing product primary category to one of its existing secondary categories creates duplicate assignment.
- **Preconditions:** Product $P_1$ exists with `primary_category_id = C_1`. Row $(P_1, C_2)$ exists in `product_categories`.
- **Test Steps:**
  1. Execute direct SQL: `UPDATE products SET primary_category_id = C_2 WHERE id = P_1;`.
- **Expected Result:** Trigger `trg_check_primary_category` fires BEFORE UPDATE, detects $C_2$ in `product_categories`, raises `check_violation`. Transaction aborts.
- **Failure Condition:** Product primary category updates to $C_2$ while $C_2$ remains in `product_categories`.
- **Automation Feasibility:** Automated (Pytest).

### Test ID: `CAT-003`
- **Risk Addressed:** Application service layer atomically swaps primary and secondary categories without trigger failure.
- **Preconditions:** Product $P_1$ exists with `primary = C_1`, `secondary = [C_2, C_3]`.
- **Test Steps:**
  1. Call service function `update_product_categories(P_1, new_primary=C_2, new_secondaries=[C_1, C_3])`.
- **Expected Result:**
  - Product locked via `FOR UPDATE`.
  - Secondary $C_2$ deleted from `product_categories`.
  - Product updated with `primary_category_id = C_2`.
  - Secondary $C_1$ inserted into `product_categories`.
  - Final state: `primary = C_2`, `secondaries = {C_1, C_3}`. No trigger errors.
- **Failure Condition:** Transaction rolls back or category state is inconsistent.
- **Automation Feasibility:** Automated (Integration Test).

### Test ID: `CAT-004`
- **Risk Addressed:** Concurrent category updates on the same product create race conditions or deadlocks.
- **Preconditions:** Product $P_1$ exists with `primary = C_1`. Worker 1 attempts to change primary to $C_2$. Worker 2 attempts to change primary to $C_3$.
- **Test Steps:**
  1. Session 1 begins transaction, executes `SELECT ... FROM products WHERE id = P_1 FOR UPDATE;`.
  2. Session 2 begins transaction, executes `SELECT ... FROM products WHERE id = P_1 FOR UPDATE;` (blocks).
  3. Session 1 completes update to $C_2$ and commits.
  4. Session 2 unblocks, reads committed primary $C_2$, updates to $C_3$ and commits.
- **Expected Result:** Both transactions serialize cleanly without deadlock (`40P01`) or data corruption.
- **Failure Condition:** Deadlock detected or trigger exception due to uncommitted race.
- **Automation Feasibility:** Automated (Asyncio Concurrency Test).

### Test ID: `CAT-005`
- **Risk Addressed:** Deletion of referenced primary category prevented by foreign key integrity.
- **Preconditions:** Category $C_1$ referenced by product $P_1$ as `primary_category_id`.
- **Test Steps:**
  1. Execute `DELETE FROM categories WHERE id = C_1;`.
- **Expected Result:** Database raises foreign key violation (`SQLSTATE 23503`) due to `ON DELETE RESTRICT`.
- **Failure Condition:** Category deleted and product orphaned, or cascade delete deletes product.
- **Automation Feasibility:** Automated (Pytest).

---

## 3. Domain 2: Task Engine Lock Order, Concurrency & Deadlock Prevention

### Test ID: `TASK-001`
- **Risk Addressed:** Deadlock between concurrent Task Claim and Task Completion transactions.
- **Preconditions:** Concurrency slot for `TASK_AI_EXTRACTION` has `active_slots = 1, max_slots = 4`. Task $T_1$ is `PROCESSING`. Task $T_2$ is `PENDING`.
- **Test Steps:**
  1. Worker A begins Claim Transaction: locks slot row `TASK_AI_EXTRACTION` (`FOR UPDATE`).
  2. Worker B begins Completion Transaction for $T_1$: attempts to lock slot row `TASK_AI_EXTRACTION` (`FOR UPDATE`). Blocks behind Worker A.
  3. Worker A selects $T_2$ (`FOR UPDATE SKIP LOCKED`), updates $T_2$ to `PROCESSING`, increments `active_slots` to 2, and commits.
  4. Worker B unblocks, locks slot row `TASK_AI_EXTRACTION`, updates $T_1$ to `COMPLETED`, decrements `active_slots` to 1, and commits.
- **Expected Result:** Strict lock hierarchy (`system_task_concurrency_slots` $\to$ `system_tasks`) prevents any ABBA deadlock. Both transactions commit successfully in order.
- **Failure Condition:** Deadlock detected (`SQLSTATE 40P01`).
- **Automation Feasibility:** Automated (Multi-Session Async Concurrency Suite).

### Test ID: `TASK-002`
- **Risk Addressed:** Slot over-allocation when concurrent workers claim tasks simultaneously.
- **Preconditions:** Slot `TASK_IMAGE_OPTIMIZATION` has `active_slots = 3, max_slots = 4`. Two tasks ($T_1, T_2$) are `PENDING`.
- **Test Steps:**
  1. 4 Uvicorn workers simultaneously attempt to claim tasks.
- **Expected Result:**
  - Exactly 1 worker acquires the slot and task, advancing `active_slots` from 3 to 4.
  - The remaining 3 workers observe `active_slots >= max_slots` while holding the row lock and return `None`.
  - Final `active_slots` equals exactly 4 (never exceeds `max_slots`).
- **Failure Condition:** `active_slots` reaches 5 or more.
- **Automation Feasibility:** Automated (Load/Stress Test).

### Test ID: `TASK-003`
- **Risk Addressed:** Masking of slot accounting errors via `GREATEST(0, active_slots - 1)`.
- **Preconditions:** An artificial software defect attempts to call slot decrement when `active_slots = 0`.
- **Test Steps:**
  1. Execute `UPDATE system_task_concurrency_slots SET active_slots = active_slots - 1 WHERE task_type = 'TASK_AI_EXTRACTION' AND active_slots > 0;`.
  2. Inspect affected row count.
- **Expected Result:** Affected row count is 0. Application detects row count mismatch and raises `SlotAccountingException`. `CHECK (active_slots >= 0)` constraint remains unbroken.
- **Failure Condition:** Statement executes unconditionally and produces negative slot count or hides error silently.
- **Automation Feasibility:** Automated (Pytest Unit Test).

### Test ID: `TASK-004`
- **Risk Addressed:** Stale worker completing a task after lease expired and task was reclaimed by another worker.
- **Preconditions:** Task $T_1$ claimed by Worker A with `lease_generation = 1`. Worker A freezes (GC pause / network delay). Lease expires. Worker B reclaims $T_1$, incrementing `lease_generation = 2`.
- **Test Steps:**
  1. Worker A unfreezes and attempts to commit completion with `lease_generation = 1`.
- **Expected Result:**
  - Conditional update `WHERE id = T_1 AND lease_generation = 1 AND status = 'PROCESSING'` returns 0 affected rows.
  - Worker A observes fencing error, performs ROLLBACK, and does NOT decrement `active_slots`.
  - Task $T_1$ remains safely owned by Worker B.
- **Failure Condition:** Worker A overwrites Task $T_1$ or decrements `active_slots`, causing slot underflow.
- **Automation Feasibility:** Automated (Fencing Concurrency Test).

---

## 4. Domain 3: Slot Reconciliation vs. Expired Lease Reclaim

### Test ID: `RECON-001`
- **Risk Addressed:** Concurrency slot leak when worker crashes and task lease expires.
- **Preconditions:** Worker A claims Task $T_1$ (`active_slots = 1`). Worker A crashes immediately.
- **Test Steps:**
  1. Time advances past `locked_until` (lease expires).
  2. Periodic reconciliation runs.
  3. Worker B inspects queue and reclaims Task $T_1$.
  4. Worker B successfully completes Task $T_1$.
- **Expected Result:**
  - Step 1: $T_1$ is expired but still logically reserves 1 slot.
  - Step 3: Worker B reclaims $T_1$ without altering `active_slots` (`active_slots` remains 1).
  - Step 4: Worker B completes $T_1$; `active_slots` decrements to 0.
  - Final state: `active_slots = 0`, $T_1$ is `COMPLETED`. No slot leak.
- **Failure Condition:** `active_slots` remains at 1 after completion, or reaches 2 during reclaim.
- **Automation Feasibility:** Automated (Time-Mocked Integration Test).

### Test ID: `RECON-002`
- **Risk Addressed:** Race condition between Reconciliation Auto-Requeue and Expired Task Reclaim.
- **Preconditions:** Task $T_1$ is `PROCESSING` with `locked_until` expired by 3 minutes ($> \text{STALE\_THRESHOLD}$).
- **Test Steps:**
  1. Reconciliation and Worker B simultaneously attempt to process $T_1$.
  2. Both transactions attempt `SELECT ... FROM system_task_concurrency_slots WHERE task_type = :type FOR UPDATE;`.
- **Expected Result:**
  - Whichever transaction acquires the slot lock first completes cleanly.
  - If Reconciliation locks first: $T_1$ is re-queued to `PENDING` and `active_slots` updated to 0. Worker B then unblocks, finds no expired `PROCESSING` task, and claims $T_1$ as a fresh `PENDING` task, advancing `active_slots` to 1.
  - If Worker B locks first: Worker B reclaims $T_1$ and updates `locked_until`. Reconciliation unblocks, counts $T_1$ as active `PROCESSING`, and preserves `active_slots = 1`.
  - Under no circumstances does slot count drift or task become orphaned.
- **Failure Condition:** Race causes double-claiming or inconsistent slot count.
- **Automation Feasibility:** Automated (Concurrent Session Test).

---

## 5. Domain 4: Production Backup, Restore Safety & Disaster Recovery

### Test ID: `BAK-001`
- **Risk Addressed:** Unauthenticated ciphertext tampering during backup transmission or storage.
- **Preconditions:** Encrypted backup archive `seetech_db_20261122.dump.gpg` generated with GPG (AES-256 + SHA-256 MDC).
- **Test Steps:**
  1. Flip a single bit in the ciphertext using `dd`.
  2. Attempt decryption: `gpg --batch --decrypt --passphrase-file /etc/seetech/backup.key seetech_db_20261122.dump.gpg`.
- **Expected Result:** GPG terminates with fatal error: `gpg: WARNING: message was modified! gpg: decryption failed: Bad session key / MDC error`. Decryption aborts with non-zero exit code.
- **Failure Condition:** Decryption succeeds silently or outputs corrupted data without error.
- **Automation Feasibility:** Automated (Shell / CI Test).

### Test ID: `BAK-002`
- **Risk Addressed:** Silent failure of offsite cloud backup replication.
- **Preconditions:** Production environment configured. `rclone` remote simulated as unreachable (e.g. invalid endpoint or disconnected network).
- **Test Steps:**
  1. Execute `scripts/backup_db.sh`.
- **Expected Result:** Script detects `rclone` non-zero exit code, dispatches alert payload to `BACKUP_ALERT_WEBHOOK_URL`, and terminates with exit code 1.
- **Failure Condition:** Script exits with 0 or fails to notify monitoring system.
- **Automation Feasibility:** Automated (Mock Network / Docker Test).

### Test ID: `BAK-003`
- **Risk Addressed:** Inadvertent overwrite or destruction of active production database during restore.
- **Preconditions:** Active database `seetech_db` is operating. Valid backup archive provided.
- **Test Steps:**
  1. Execute `scripts/restore_db.sh /var/seetech/backups/db/backup.dump.gpg`.
- **Expected Result:**
  - Script creates a new, isolated database: `seetech_restore_<timestamp>`.
  - Restores dump into `seetech_restore_<timestamp>`.
  - Executes table count and record validation queries.
  - Leaves live `seetech_db` completely untouched and active.
- **Failure Condition:** `restore_db.sh` drops or modifies `seetech_db`.
- **Automation Feasibility:** Automated (Staging Container Test).

### Test ID: `BAK-004`
- **Risk Addressed:** Malformed or malicious database name injection during restore.
- **Preconditions:** Adversary attempts to pass arbitrary database names to restore script.
- **Test Steps:**
  1. Execute restore with injected name: `CLEAN_DB="seetech; DROP DATABASE seetech_db;" ./scripts/restore_db.sh ...`.
- **Expected Result:** Script regex validation (`^[a-zA-Z0-9_]+$`) fails, terminating script with error before executing any SQL.
- **Failure Condition:** Unsanitized string passed to `psql`.
- **Automation Feasibility:** Automated (Security Test).

### Test ID: `BAK-005`
- **Risk Addressed:** Atomic production cutover and fast rollback capability.
- **Preconditions:** Restored database `seetech_restore_test` verified. Live database `seetech_db` active.
- **Test Steps:**
  1. Execute `scripts/cutover_production_db.sh seetech_restore_test` with `RESTORE-CONFIRM`.
  2. Verify live traffic immediately routes to new schema.
  3. Verify original database preserved as `seetech_db_archived_<timestamp>`.
- **Expected Result:** Active connections terminated cleanly, rename swap completes in $< 1$ second, application reconnects without data corruption.
- **Failure Condition:** Swap fails mid-flight or old database is destroyed without backup.
- **Automation Feasibility:** Manual Staging Validation / SRE Drill.

---

## 6. Domain 5: Transactional Outbox Lifecycle & SMTP Ambiguity

### Test ID: `OUT-001`
- **Risk Addressed:** RFQ record created but email notification lost due to unhandled exception.
- **Preconditions:** Customer submits RFQ form on public website.
- **Test Steps:**
  1. Submit RFQ payload via `/api/v1/rfq`.
  2. Force database crash or network disconnect *before* background task runs.
- **Expected Result:**
  - Both RFQ record and `system_outbox` record were written within the same atomic SQL transaction.
  - When database recovers, `system_outbox` record is present with `status = 'PENDING'`.
  - Background outbox worker claims and dispatches notification cleanly.
- **Failure Condition:** RFQ exists in database without corresponding `system_outbox` record.
- **Automation Feasibility:** Automated (Crash Simulation Test).

### Test ID: `OUT-002`
- **Risk Addressed:** Outbox worker hangs indefinitely on unresponsive SMTP server.
- **Preconditions:** SMTP server configured to blackhole TCP traffic after handshake.
- **Test Steps:**
  1. Outbox worker claims pending email and attempts delivery.
- **Expected Result:** Worker socket raises `asyncio.TimeoutError` after exactly 20.0 seconds. Worker marks task for retry with exponential backoff and releases lease.
- **Failure Condition:** Worker thread hangs indefinitely ($> 60$ seconds).
- **Automation Feasibility:** Automated (Mock SMTP Socket Test).

### Test ID: `OUT-003`
- **Risk Addressed:** Duplicate email generation caused by manual resend API.
- **Preconditions:** Outbox record exists with `status = 'FAILED'`.
- **Test Steps:**
  1. Admin invokes CMS API `POST /api/v1/admin/outbox/{id}/resend`.
- **Expected Result:**
  - Existing outbox row is updated: `status = 'PENDING', attempts = 0, lease_generation = lease_generation + 1`.
  - No new row is inserted into `system_outbox`. Total row count remains unchanged.
- **Failure Condition:** New outbox row inserted, creating duplicate notification records.
- **Automation Feasibility:** Automated (Pytest API Test).

---

## 7. Domain 6: PDF Memory Bounds & Rate Limiting

### Test ID: `PERF-001`
- **Risk Addressed:** OOM crash during large catalog PDF specification download.
- **Preconditions:** Product PDF document is 45 MB in size.
- **Test Steps:**
  1. Concurrently request PDF download via 10 client connections.
- **Expected Result:** Nginx serves file via `X-Accel-Redirect` or FastAPI streams via 64 KB chunked iterator. Total Python worker RSS memory consumption increases by $< 10$ MB.
- **Failure Condition:** Python worker buffers entire 45 MB file in memory per request, triggering container OOM kill.
- **Automation Feasibility:** Automated (Locust / Memory Profiler).

### Test ID: `SEC-001`
- **Risk Addressed:** Abuse of public RFQ endpoint bypassed by Cloudflare proxy.
- **Preconditions:** Nginx configured with `set_real_ip_from` Cloudflare IP ranges.
- **Test Steps:**
  1. Client sends 15 RFQ submissions within 1 minute from IP `203.113.152.1`.
- **Expected Result:**
  - First 10 requests processed (within burst allowance).
  - Subsequent requests return HTTP 429 Too Many Requests from Nginx (`limit_req_zone`).
  - Rate limiting logs client IP as `203.113.152.1` (never Cloudflare edge IP).
- **Failure Condition:** More than 10 requests succeed or client IP misidentified.
- **Automation Feasibility:** Automated (K6 / Curl Test).

---

## 8. Summary of Validation Feasibility

| Domain | Total Tests | Automated CI | Staging Environment | Manual SRE Verification |
|---|---|---|---|---|
| **Category Integrity** | 5 | 5 | 5 | 0 |
| **Task Engine Concurrency** | 4 | 4 | 4 | 0 |
| **Slot Reconciliation** | 2 | 2 | 2 | 0 |
| **Backup & Disaster Recovery** | 5 | 3 | 5 | 1 (Cutover Drill) |
| **Transactional Outbox** | 3 | 3 | 3 | 0 |
| **PDF Memory & Rate Limiting** | 2 | 2 | 2 | 0 |
| **Total** | **21** | **19** | **21** | **1** |

