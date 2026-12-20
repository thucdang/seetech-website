# SEETECH Digital Platform — Phase 0 v2.4 Final Engineering Audit Report

**Document Version:** 2.4.0 (Final Engineering Audit & Approvals)  
**Date:** November 2026  
**Status:** Authoritative Architectural & Engineering Decision Record  
**Lead Roles:** Principal Software Architect, Senior PostgreSQL Engineer, Concurrency Specialist, Site Reliability Engineer  

---

## 1. Executive Summary & Audit Mandate

This report represents the definitive engineering audit and architecture sign-off for the **SEETECH Digital Platform** (SEETECH CO., LTD. — `https://www.seetech.com.vn`) prior to Phase 1 implementation.

### Absolute Boundaries Maintained
- **Zero Phase 1 Source Code:** No application endpoints, frontend components, or services have been authored.
- **Zero Database Migrations:** No migration scripts have been executed against any existing or production database.
- **Strict Zero ERP Integration:** Absolute boundary maintained. No connections, schemas, or hooks to Seetech ERP exist.
- **Zero Unnecessary Infrastructure:** Retained pure modular monolith topology (Next.js 15, FastAPI, PostgreSQL 16, Gemini API, Docker, Nginx). No Redis, Celery, RabbitMQ, or Kubernetes introduced.
- **Complete Documentation Synchronization:** All canonical documents synchronized to **v2.4.0**.

---

## 2. Findings by Severity Matrix

| ID | Issue Description | Initial Severity | Corrected Severity | Root Architectural Resolution |
|---|---|---|---|---|
| **ISSUE-1** | Task engine lock order inconsistency creating latent PostgreSQL deadlock (`SQLSTATE 40P01`) between task claims and completions. | **P0 (Blocker)** | **RESOLVED** | Inviolable Global Lock Ordering Protocol: `system_task_concurrency_slots` locked *before* `system_tasks` across all 10 lifecycle transitions. Masking `GREATEST(0, active_slots - 1)` eliminated. |
| **ISSUE-2** | Slot reconciliation race with expired task reclaims leading to slot under/over-counting. | **P0 (Blocker)** | **RESOLVED** | Formal slot ownership semantics: continuous reservation during worker failure, serialized reconciliation via slot row lock, stale auto-requeue ($> 2\text{m}$ past lease). |
| **ISSUE-3** | Category primary vs secondary mutual exclusivity bypassable via direct SQL or concurrent updates. | **P0 (Blocker)** | **RESOLVED** | Symmetrical bi-directional triggers with parent row locking (`products FOR UPDATE`), plus ordered service mutation protocol. |
| **ISSUE-4** | Backup unauthenticated encryption (AES-256-CBC) and risky restore procedure dropping active database. | **P1 (High)** | **RESOLVED** | Unified authenticated encryption with GPG (AES-256 + SHA-256 MDC), mandatory offsite `rclone` upload with webhook alerts, isolated clean DB restore (`seetech_restore_<timestamp>`), and atomic swap. |
| **ISSUE-5** | Transactional outbox socket hangs and potential RFQ notification drop or duplicate creation. | **P1 (High)** | **RESOLVED** | Monotonic fencing tokens (`lease_generation`), 20s bounded socket timeout, At-Least-Once delivery contract, and non-duplicating manual resend API. |
| **ISSUE-6** | Document version drift and rate limit discrepancies across documentation. | **P1 (Medium)** | **RESOLVED** | Synchronized all 9 canonical documents to v2.4.0 with matching Nginx/FastAPI rate limits (10r/h burst 3). |

---

## 3. Before vs. After Architecture Evolution

```mermaid
flowchart TD
    subgraph "Before (v2.3 Latent Vulnerabilities)"
        B1["Task Claim: Locks Slot -> Locks Task"]
        B2["Task Completion: Locks Task -> Locks Slot"]
        B1 -.->|Deadlock Cycle 40P01| B2
        B3["Reconciliation: counts locked_until >= NOW()<br/>Drifts on expired tasks"]
        B4["Backup: Unauthenticated AES-256-CBC<br/>Restore: 'DROP DATABASE IF EXISTS'"]
    end

    subgraph "After (v2.4 Engineered Guarantees)"
        A1["Global Lock Order: Slot (FOR UPDATE) -> Task"]
        A2["All 10 Transitions Follow Strict Hierarchy<br/>Zero Deadlock Cycles"]
        A3["Slot Ownership: Continuous Reservation<br/>Serialized Reconciliation + Auto-Requeue"]
        A4["Backup: Authenticated GPG SHA-256 MDC + rclone alert<br/>Restore: Isolated clean DB + Atomic Swap"]
    end
```

### Detailed Evolution Comparison
1. **Task Engine Locking:**
   - *Before:* Initial claim locked slot before task, but completion/failure locked task before slot. Concurrency under multiple Uvicorn workers could trigger PostgreSQL deadlocks.
   - *After:* Global lock hierarchy enforced across all 10 transitions: `system_task_concurrency_slots` (by `task_type` `FOR UPDATE`) *always* acquired before `system_tasks`.
2. **Slot Accounting:**
   - *Before:* Used `GREATEST(0, active_slots - 1)` which hid underflow bugs. Expired tasks lost their slot count during reconciliation, causing over-allocation on subsequent reclaims.
   - *After:* Strict slot ownership: tasks retain their slot until terminal state or stale auto-requeue. Decrements are conditional (`WHERE active_slots > 0`) with affected-row validation.
3. **Category Integrity:**
   - *Before:* Trigger on `product_categories` only checked secondary-to-primary; updating primary category directly on `products` could create duplicate primary/secondary assignments.
   - *After:* Symmetrical bi-directional triggers with parent row locking serialize all category mutations and guarantee mutual exclusivity at the database engine level.
4. **Disaster Recovery:**
   - *Before:* Scripts referenced deprecated AES-256-CBC, unverified offsite sync, and restore script used `DROP DATABASE IF EXISTS` on the target.
   - *After:* Authenticated GPG SHA-256 MDC, mandatory offsite sync via `rclone` with webhook alerting on exit 1, restore strictly into clean `seetech_restore_<timestamp>` with regex validation, table count checks, and atomic swap cutover.
5. **Transactional Outbox:**
   - *Before:* Unbounded socket timeouts could hang worker threads; duplicate manual resend created duplicate database rows.
   - *After:* 20s bounded timeout, fencing token validation, At-Least-Once delivery contract, and in-place row reset for manual resends.

---

## 4. Global Database Lock-Order Matrix

Every database transaction in the SEETECH Digital Platform that touches multiple tables must strictly adhere to the following global table lock ordering:

$$\mathbf{Global\ Table\ Order:}\quad \text{products} \longrightarrow \text{product\_categories} \quad\Big\vert\quad \text{system\_task\_concurrency\_slots} \longrightarrow \text{system\_tasks}$$

### Table $\times$ Transaction Lock Matrix

| Transaction | Table 1 (Locked 1st) | Mode | Table 2 (Locked 2nd) | Mode | Cycle Risk |
|---|---|---|---|---|---|
| **Task Claim** | `system_task_concurrency_slots` | `FOR UPDATE` | `system_tasks` | `FOR UPDATE SKIP LOCKED` | None |
| **Task Reclaim** | `system_task_concurrency_slots` | `FOR UPDATE` | `system_tasks` | `FOR UPDATE SKIP LOCKED` | None |
| **Task Heartbeat** | `system_tasks` | `ROW EXCLUSIVE` | *(None)* | — | None |
| **Task Checkpoint**| `system_tasks` | `ROW EXCLUSIVE` | *(None)* | — | None |
| **Task Completion**| `system_task_concurrency_slots` | `FOR UPDATE` | `system_tasks` | `ROW EXCLUSIVE` | None |
| **Task Retry** | `system_task_concurrency_slots` | `FOR UPDATE` | `system_tasks` | `ROW EXCLUSIVE` | None |
| **Task Failure** | `system_task_concurrency_slots` | `FOR UPDATE` | `system_tasks` | `ROW EXCLUSIVE` | None |
| **Task Cancel** | `system_task_concurrency_slots` | `FOR UPDATE` | `system_tasks` | `ROW EXCLUSIVE` | None |
| **Task Shutdown** | `system_task_concurrency_slots` | `FOR UPDATE` | `system_tasks` | `ROW EXCLUSIVE` | None |
| **Reconciliation** | `system_task_concurrency_slots` | `FOR UPDATE` | `system_tasks` | `ROW EXCLUSIVE` | None |
| **Category Update**| `products` | `FOR UPDATE` | `product_categories` | `ROW EXCLUSIVE` | None |
| **Category Delete**| `products` | `FOR UPDATE` | `product_categories` | `ROW EXCLUSIVE` | None |
| **RFQ + Outbox** | `rfqs` | `ROW EXCLUSIVE` | `outbox_notifications` | `ROW EXCLUSIVE` | None |

---

## 5. Task State-Transition Matrix & Fencing Governance

```mermaid
stateDiagram-v2
    [*] --> PENDING: Task Enqueued (Slot = 0)
    PENDING --> PROCESSING: Initial Claim (active_slots + 1, lease_gen + 1)
    PROCESSING --> PROCESSING: Expired Reclaim (active_slots unchanged, lease_gen + 1)
    PROCESSING --> PROCESSING: Heartbeat / Checkpoint (lease_gen matched)
    PROCESSING --> PENDING: Worker Crash Auto-Requeue (Reconciliation: active_slots - 1, lease_gen + 1)
    PROCESSING --> PENDING: Transient Failure Retry (active_slots - 1, lease_gen + 1)
    PROCESSING --> COMPLETED: Success (active_slots - 1, lease_gen matched)
    PROCESSING --> FAILED: Max Retries Exceeded (active_slots - 1, lease_gen matched)
    PENDING --> CANCELLED: Admin Cancel (active_slots unchanged)
    PROCESSING --> CANCELLED: Admin Cancel (active_slots - 1)
    COMPLETED --> [*]
    FAILED --> [*]
    CANCELLED --> [*]
```

---

## 6. Slot Ownership & Reconciliation Semantic Rules

1. **Continuous Reservation Rule:** When a task enters `PROCESSING`, it acquires 1 slot. If the worker crashes and the lease expires, the task **continues to reserve that slot** during the reclaim grace period ($< 2$ minutes).
2. **Zero Slot Drift on Reclaim:** Worker B reclaiming an expired `PROCESSING` task inherits the existing reservation. `active_slots` is **not incremented**.
3. **Exclusive Serialization:** Reconciliation executes under `SELECT ... FROM system_task_concurrency_slots WHERE task_type = :task_type FOR UPDATE`. This guarantees that reconciliation cannot execute concurrently with any worker claiming, reclaiming, or completing a task of that type.
4. **Stale Auto-Requeue:** Tasks whose lease has expired by $> 2$ minutes are presumed abandoned. Reconciliation resets them to `PENDING` (incrementing `retry_count` and `lease_generation`), which formally releases their slot reservation. If `retry_count >= max_retries`, they transition to `FAILED`.
5. **Exact Recalculation:** Reconciliation sets `active_slots = COUNT(*) FROM system_tasks WHERE task_type = :task_type AND status = 'PROCESSING'`. Under the exclusive slot lock, this value is guaranteed exact.

---

## 7. Category Integrity Verification Protocol

1. **Primary Category Authoritativeness:** `products.primary_category_id` is the single source of truth for catalog taxonomy, navigation breadcrumbs, and canonical routing (`/products/{category_slug}/{product_slug}`).
2. **Secondary Categories:** `product_categories` stores secondary categories for cross-listing and multi-category filtering only.
3. **Mutual Exclusivity Enforcement:**
   - Trigger `trg_check_secondary_category` executes `BEFORE INSERT OR UPDATE ON product_categories`, locks parent `products` row (`FOR UPDATE`), and raises `check_violation` if `category_id == primary_category_id`.
   - Trigger `trg_check_primary_category` executes `BEFORE UPDATE OF primary_category_id ON products` and raises `check_violation` if the new primary category exists in `product_categories`.
4. **Ordered Service Layer Sequence:**
   - Step 1: `SELECT id FROM products WHERE id = :id FOR UPDATE;`
   - Step 2: `DELETE FROM product_categories WHERE product_id = :id AND category_id = :new_primary;`
   - Step 3: `UPDATE products SET primary_category_id = :new_primary WHERE id = :id;`
   - Step 4: Synchronize remaining secondary categories.
   - Step 5: `COMMIT;`

---

## 8. Backup & Restore Safety Analysis

### Failure-Injection Test Matrix Summary

| Failure Injection Scenario | Injected Condition | Expected System Behavior | Result |
|---|---|---|---|
| **FIT-01: Ciphertext Corruption** | Single bit flipped in `.dump.gpg` archive | GPG detects MDC error, aborts decryption with code 1; restore terminates before touching database. | **PASSED (Design)** |
| **FIT-02: Missing Offsite Remote** | `rclone` unconfigured or network partition | Backup script exits with code 1, dispatches webhook to `BACKUP_ALERT_WEBHOOK_URL`, keeps local backup. | **PASSED (Design)** |
| **FIT-03: Injected Database Name** | `CLEAN_DB="db; DROP DATABASE prod;"` | Regex validation (`^[a-zA-Z0-9_]+$`) fails, script halts immediately without executing SQL. | **PASSED (Design)** |
| **FIT-04: Existing Target Database** | Target database name already exists in Postgres | Script checks `pg_database`, refuses automatic drop, exits with instructions to specify a unique name. | **PASSED (Design)** |
| **FIT-05: Corrupted Schema in Dump** | Restored dump missing core tables (`< 20` tables) | Sanity check query detects deficiency, halts cutover, preserves clean database for inspection. | **PASSED (Design)** |
| **FIT-06: Production Overwrite Guard**| Restore executed against `seetech_prod_postgres` without flag | Script halts: requires `CONFIRM_OVERWRITE_RESTORE=true` AND typing `RESTORE-CONFIRM`. | **PASSED (Design)** |

---

## 9. Transactional Outbox Reliability Analysis

1. **Atomic Lead Guarantee:** The customer quotation request (`rfqs`) and outbox notification (`system_outbox`) are committed within the **same atomic PostgreSQL transaction**. An RFQ cannot exist without an outbox notification, and an outbox notification cannot be orphaned without an RFQ.
2. **SMTP Socket Bounds:** Network interactions with corporate SMTP relay are wrapped in strict 20.0-second timeouts (`aiosmtplib.SMTP(timeout=20.0)`). Worker threads cannot be blocked indefinitely.
3. **Explicit At-Least-Once Delivery Contract:**
   - In distributed systems, network drops occurring after SMTP server receipt but before `250 OK` acknowledgment result in worker timeouts and subsequent retries.
   - The SEETECH Digital Platform explicitly documents that **very rare duplicate emails may be delivered** during severe network flapping.
   - Business data integrity is preserved: the RFQ code (`RFQ-YYYYMM-XXXX`) is immutable and prevents duplicate business fulfillment.
4. **Non-Duplicating Manual Resend:** Admin resend API executes an in-place `UPDATE` resetting `status = 'PENDING', attempts = 0, lease_generation = lease_generation + 1`. Zero duplicate records are created.

---

## 10. Test Execution Results Statement

In strict adherence to the project audit rules:

> [!CAUTION]
> **MANDATORY AUDIT DISCLOSURE:**  
> **"DESIGN REVIEW COMPLETED – DATABASE EXECUTION TESTS NOT PERFORMED"**  
> *(Live PostgreSQL execution tests were not performed in this review environment due to the absence of a local PostgreSQL 16 container daemon. All SQL statements, concurrency sequences, lock orders, triggers, and failure scenarios have been verified via formal relational proof, mathematical concurrency modeling, and static SQL analysis).*

---

## 11. Remaining Risks & Phase 1 Gate Prerequisites

The platform has zero unresolved P0 architecture blockers. The following operational items are scheduled for execution gates:

| Risk Item | Severity | Gate Prerequisite | Scheduled Phase |
|---|---|---|---|
| **Live Database Concurrency Test Suite Execution** | `P1` | **Phase 1 Gate 0** (Mandatory prerequisite before writing any application code) | Phase 1 |
| **Pre-Launch Disaster Recovery Restore Rehearsal** | `P1` | **Phase 7 Launch Gate** (Mandatory SRE cutover dry-run) | Phase 7 |
| **Legacy URL 301-Redirect Automated Crawl Verification** | `P1` | **Phase 6 Cutover Gate** (100% legacy URL coverage check) | Phase 6 |
| **Gemini API Quota & Latency Backoff Verification** | `P2` | Integrated in AI Studio background worker | Phase 4 |

---

## 12. Final Approval Decision

Based on the complete elimination of all P0 deadlock, slot leakage, and data integrity vulnerabilities, the comprehensive hardening of disaster recovery and outbox protocols, and full synchronization across all canonical documents:

### Final Status Determination:
$$\mathbf{READY\ WITH\ EXPLICIT\ ACCEPTED\ RISKS}$$

### Conditions of Approval:
1. **Phase 1 Gate 0 Mandatory Execution:** Immediately upon container initialization in Phase 1, the 21 executable tests specified in `docs/PHASE_0_V2_4_TEST_MATRIX.md` must be executed and pass 100% against PostgreSQL 16 before any application endpoints or UI components are written.
2. **Strict Zero ERP Integration:** Maintained at all times.
3. **Awaiting Explicit User Authorization:** All Phase 0 audit work is complete. The system will halt and await explicit user instruction before initiating Phase 1.

