# SEETECH Digital Platform — Phase 0 v2.4.1 Comprehensive Test Matrix

**Document Version:** 2.4.1 (Critical Test Specifications)  
**Date:** November 2026  
**Status:** Mandatory Validation Gate Matrix  
**Target Gate:** Phase 1 Implementation Prerequisites  

---

## 1. Test Matrix Overview & Standards

This document establishes the executable test specifications required to validate the v2.4.1 critical corrections. Every test specifies:
- **Test ID:** Structured identifier.
- **Risk Addressed:** Specific architectural or concurrency flaw.
- **Preconditions:** Initial database, container, or network state.
- **Test Steps:** Exact deterministic execution sequence with concrete SQL or shell commands.
- **Expected Result:** Pass criterion.
- **Failure Condition:** Observable behavior indicating defect.
- **Automation Method:** CI / Isolated Staging Test.

---

## 2. P0 Domain: Task Engine Concurrency, Fencing & Slot Accounting

### Test ID: `TASK-005` (P0-1: Stale Worker Retry Must Not Decrement Slot)
- **Risk Addressed:** Stale worker attempting retry after lease expiration decrements concurrency slot, causing underflow.
- **Preconditions:** Slot `TASK_AI_EXTRACTION` has `active_slots = 1`. Task $T_1$ claimed by Worker A (`lease_generation = 1`). Worker A pauses (network drop). Lease expires. Worker B reclaims $T_1$ (`lease_generation = 2`).
- **Test Steps:**
  1. Worker A unpauses and executes Retry CTE:
     ```sql
     WITH slot_lock AS (
         SELECT task_type, active_slots FROM system_task_concurrency_slots 
         WHERE task_type = 'TASK_AI_EXTRACTION' FOR UPDATE
     ),
     task_transition AS (
         UPDATE system_tasks 
         SET status = 'PENDING', retry_count = retry_count + 1, lease_generation = lease_generation + 1
         WHERE id = 'T_1' AND lease_generation = 1 AND status = 'PROCESSING'
         RETURNING task_type
     )
     UPDATE system_task_concurrency_slots s
     SET active_slots = s.active_slots - 1
     FROM task_transition t
     WHERE s.task_type = t.task_type AND s.active_slots > 0
     RETURNING s.active_slots;
     ```
  2. Inspect query return rows and `active_slots` in database.
- **Expected Result:** Query returns 0 rows. Task $T_1$ remains in `PROCESSING` under Worker B. `active_slots` remains 1. Zero slot decrement occurs.
- **Failure Condition:** Query returns a row, or `active_slots` decrements to 0.
- **Automation Method:** Automated (Pytest Async Session Test).

---

### Test ID: `TASK-006` (P0-1: Stale Worker Permanent Failure Must Not Decrement Slot)
- **Risk Addressed:** Stale worker reporting permanent failure after lease expiration decrements concurrency slot.
- **Preconditions:** Slot `TASK_AI_EXTRACTION` has `active_slots = 1`. Task $T_1$ claimed by Worker A (`lease_generation = 1`). Worker A crashes. Worker B reclaims $T_1$ (`lease_generation = 2`).
- **Test Steps:**
  1. Worker A revives and executes Permanent Failure CTE using stale `my_generation = 1`:
     ```sql
     WITH slot_lock AS (
         SELECT task_type, active_slots FROM system_task_concurrency_slots 
         WHERE task_type = 'TASK_AI_EXTRACTION' FOR UPDATE
     ),
     task_transition AS (
         UPDATE system_tasks 
         SET status = 'FAILED', last_error = 'OOM', finished_at = clock_timestamp()
         WHERE id = 'T_1' AND lease_generation = 1 AND status = 'PROCESSING'
         RETURNING task_type
     )
     UPDATE system_task_concurrency_slots s
     SET active_slots = s.active_slots - 1
     FROM task_transition t
     WHERE s.task_type = t.task_type AND s.active_slots > 0
     RETURNING s.active_slots;
     ```
- **Expected Result:** 0 rows returned. Task $T_1$ status unchanged on Worker B. `active_slots` remains 1.
- **Failure Condition:** `active_slots` decrements to 0 or task marked `FAILED`.
- **Automation Method:** Automated (Pytest Async Session Test).

---

### Test ID: `TASK-007` (P0-2: Cancelling PENDING Task Must NOT Decrement Slot)
- **Risk Addressed:** Admin cancelling a queued task incorrectly decrements active slot counter.
- **Preconditions:** Slot `TASK_AI_EXTRACTION` has `active_slots = 1` (occupied by another task). Task $T_2$ is in queue with `status = 'PENDING'`.
- **Test Steps:**
  1. Admin invokes cancellation CTE for Task $T_2$:
     ```sql
     WITH slot_lock AS (
         SELECT task_type, active_slots FROM system_task_concurrency_slots 
         WHERE task_type = 'TASK_AI_EXTRACTION' FOR UPDATE
     ),
     target_task AS (
         SELECT id, status, task_type FROM system_tasks 
         WHERE id = 'T_2' AND status IN ('PENDING', 'PROCESSING') FOR UPDATE
     ),
     update_task AS (
         UPDATE system_tasks t
         SET status = 'CANCELLED', finished_at = clock_timestamp()
         FROM target_task tt WHERE t.id = tt.id
         RETURNING tt.status AS previous_status, t.task_type
     )
     UPDATE system_task_concurrency_slots s
     SET active_slots = s.active_slots - 1
     FROM update_task u
     WHERE s.task_type = u.task_type AND u.previous_status = 'PROCESSING' AND s.active_slots > 0
     RETURNING s.active_slots, u.previous_status;
     ```
  2. Inspect returned `previous_status` and final `active_slots`.
- **Expected Result:** Task $T_2$ transitions to `CANCELLED`. Query returns `(NULL, 'PENDING')` for slot update. `active_slots` remains **1**. Zero slot decrement.
- **Failure Condition:** `active_slots` decrements to 0.
- **Automation Method:** Automated (Pytest API Integration Test).

---

### Test ID: `TASK-008` (P0-2: Cancelling PROCESSING Task Must Decrement Exactly Once)
- **Risk Addressed:** Admin cancelling an actively executing task fails to release its slot, causing slot leak.
- **Preconditions:** Slot `TASK_AI_EXTRACTION` has `active_slots = 1`. Task $T_1$ is `PROCESSING` leased to Worker A.
- **Test Steps:**
  1. Admin executes cancellation CTE for Task $T_1$.
  2. Inspect returned values and database state.
- **Expected Result:** Task $T_1$ transitions to `CANCELLED`. Query returns `(0, 'PROCESSING')`. `active_slots` decrements from **1 to 0**.
- **Failure Condition:** `active_slots` remains 1 or decrements below 0.
- **Automation Method:** Automated (Pytest API Integration Test).

---

### Test ID: `TASK-009` (P0-2: Concurrent Admin Cancellation and Worker Completion)
- **Risk Addressed:** Race condition between Admin Cancellation and Worker Completion causes double slot decrement (underflow).
- **Preconditions:** Slot has `active_slots = 1`. Task $T_1$ is `PROCESSING`.
- **Test Steps:**
  1. Session 1 (Admin Cancellation) and Session 2 (Worker Completion) simultaneously initiate their transactions for $T_1$.
  2. Both attempt `SELECT ... FROM system_task_concurrency_slots WHERE task_type = 'TASK_AI_EXTRACTION' FOR UPDATE`.
- **Expected Result:**
  - One session acquires the slot lock first and commits (either transitioning $T_1$ to `CANCELLED` or `COMPLETED`, decrementing `active_slots` from 1 to 0).
  - The second session unblocks. Its `target_task` / `task_transition` evaluates `WHERE status = 'PROCESSING'` and returns **0 rows**.
  - Second session modifies 0 task rows and performs **zero slot decrements**.
  - Final `active_slots` is exactly **0** (never $-1$).
- **Failure Condition:** Both transactions decrement slot, causing `active_slots = -1` or `chk_active_slots_bounds` violation.
- **Automation Method:** Automated (Concurrent Async Multi-Session Test).

---

### Test ID: `TASK-010` (P0-3: Multiple Uvicorn Startup Hooks and Shared Slot Reconciliation)
- **Risk Addressed:** 4 Uvicorn workers booting simultaneously execute startup reconciliation concurrently, creating race conditions.
- **Preconditions:** Database has 1 stale `PROCESSING` task from previous container crash.
- **Test Steps:**
  1. Simulate 4 concurrent worker processes starting up and executing `on_startup_lifespan`:
     ```python
     async def worker_start(worker_id):
         async with db.begin():
             leader = await db.scalar("SELECT pg_try_advisory_xact_lock(hashtext('seetech_worker_startup_leader'));")
             if leader:
                 await execute_startup_reconciliation(db)
                 return f"Leader: {worker_id}"
             return f"Follower: {worker_id}"
     ```
  2. Launch all 4 coroutines concurrently via `asyncio.gather`.
- **Expected Result:**
  - Exactly **1 worker** returns `Leader` and executes reconciliation.
  - Exactly **3 workers** return `Follower` and skip reconciliation.
  - Stale task is re-queued to `PENDING` exactly once. `active_slots` is reset to 0 exactly once.
- **Failure Condition:** Multiple workers execute reconciliation, causing duplicate retries or transaction errors.
- **Automation Method:** Automated (Asyncio Concurrency Simulation).

---

## 3. P1 Domain: Backup, Restore & Disaster Recovery Hardening

### Test ID: `BAK-006` (P1-1: Media Backup Failure Alerting)
- **Risk Addressed:** Silent failure of media backup when storage or encryption fails.
- **Preconditions:** `backup_media.sh` executed with invalid encryption key file path.
- **Test Steps:**
  1. Set `KEY_FILE="/nonexistent/key.key"`.
  2. Run `scripts/backup_media.sh`.
- **Expected Result:** Script trap catches error, dispatches failure alert payload to `BACKUP_ALERT_WEBHOOK_URL`, cleans up `/tmp/media_backup_*`, and exits with non-zero exit code (1).
- **Failure Condition:** Script exits with 0 or fails to call webhook.
- **Automation Method:** Automated (Shell / Docker Test).

---

### Test ID: `BAK-007` (P1-2: Backup Healthcheck Monitoring Failure Behavior)
- **Risk Addressed:** Non-critical monitoring timeout improperly marking a successful backup as failed.
- **Preconditions:** Backup tar created, encrypted with GPG SHA-256 MDC, and copied via `rclone` to remote successfully. `HEALTHCHECK_URL` endpoint configured to timeout (blackhole).
- **Test Steps:**
  1. Execute `scripts/backup_media.sh`.
- **Expected Result:**
  - Curl to `HEALTHCHECK_URL` times out after 10s.
  - Script logs `WARNING: Healthcheck ping failed...`.
  - Script **exits with code 0** because all critical backup and offsite replication steps succeeded.
- **Failure Condition:** Script exits with non-zero code or deletes successful backup artifacts.
- **Automation Method:** Automated (Mock HTTP Timeout Test).

---

### Test ID: `BAK-008` (P1-3: Cutover Failure Between Database Configuration Switch Steps)
- **Risk Addressed:** Database rename fails halfway, leaving production without an active database.
- **Preconditions:** Live database `seetech_db` exists. Valid restored database `seetech_restore_test` exists. Simulated PostgreSQL error injected on Command 2 (`ALTER DATABASE seetech_restore_test RENAME TO seetech_db`).
- **Test Steps:**
  1. Execute `scripts/cutover_production_db.sh seetech_restore_test`.
- **Expected Result:**
  - Command 1 renames `seetech_db` to `seetech_db_archived_<timestamp>`.
  - Command 2 fails.
  - Shell `ERR` trap `rollback_rename()` triggers immediately:
  - Executes `ALTER DATABASE seetech_db_archived_<timestamp> RENAME TO seetech_db;`.
  - Restarts backend container and clears maintenance mode flag.
  - Production traffic resumes on original database with $< 15$s disruption.
- **Failure Condition:** Script leaves live database missing or corrupted.
- **Automation Method:** Automated (Fault-Injection Container Script Test).

---

## 4. P1 Domain: Rate Limiting & Proxy Security

### Test ID: `SEC-002` (P1-4: Four-Worker Shared Rate Limiting via Nginx)
- **Risk Addressed:** Rate limit bypass when client requests round-robin across 4 Uvicorn worker processes.
- **Preconditions:** 4 Uvicorn workers running behind Nginx. `limit_req_zone` configured for 10 requests/hour (`burst=3 nodelay`).
- **Test Steps:**
  1. Single client IP sends 15 sequential requests within 10 seconds.
- **Expected Result:**
  - Requests 1, 2, 3, 4 are accepted (initial token + 3 burst tokens).
  - Requests 5 through 15 are **immediately rejected with HTTP 429 Too Many Requests by Nginx**.
  - Total accepted requests across all 4 workers equals exactly 4 (never $4 \times 4 = 16$).
- **Failure Condition:** More than 4 requests accepted within the burst window.
- **Automation Method:** Automated (K6 / Locust Concurrency Suite).

---

### Test ID: `SEC-003` (P1-4: Spoofed CF-Connecting-IP Header Protection)
- **Risk Addressed:** Adversary connects directly to VPS IP with a spoofed `CF-Connecting-IP` header to bypass rate limits.
- **Preconditions:** Client connects from untrusted IP `198.51.100.5` directly to Nginx port 80/443 with header `CF-Connecting-IP: 1.1.1.1`.
- **Test Steps:**
  1. Send request directly to VPS socket without going through Cloudflare edge.
- **Expected Result:**
  - Nginx real-ip module evaluates remote socket address `198.51.100.5`.
  - Because `198.51.100.5` is not in `set_real_ip_from`, the spoofed header is ignored.
  - Nginx rate-limiting tracks the real IP `198.51.100.5`.
- **Failure Condition:** Nginx uses spoofed IP `1.1.1.1` for rate-limiting.
- **Automation Method:** Automated (Curl Raw Socket Test).

---

## 5. Master Test Inventory Summary

| Domain | Test ID Range | Tests | Critical Gate | Target Execution Environment |
|---|---|---|---|---|
| **Category Data Integrity** | `CAT-001` – `CAT-005` | 5 | Phase 1 Gate 0 | PostgreSQL 16 Isolated Container |
| **Task Concurrency & Locking**| `TASK-001` – `TASK-004` | 4 | Phase 1 Gate 0 | Async Multi-Session Suite |
| **v2.4.1 Slot Exit & Cancellation**| `TASK-005` – `TASK-010` | 6 | Phase 1 Gate 0 | Async Multi-Session Suite |
| **Slot Reconciliation** | `RECON-001` – `RECON-002`| 2 | Phase 1 Gate 0 | Time-Mocked Integration Suite |
| **Backup, Encryption & Restore**| `BAK-001` – `BAK-008` | 8 | Phase 1 Gate 0 & Phase 7 | Shell / Docker Failure-Injection |
| **Transactional Outbox** | `OUT-001` – `OUT-003` | 3 | Phase 1 Gate 0 | Mock SMTP & Crash Simulation |
| **Rate Limiting & Security** | `SEC-001` – `SEC-003` | 3 | Phase 1 Gate 0 | Nginx Load / Header Test |
| **Total Test Suite** | — | **31** | **Gate 0** | **100% Automated** |

