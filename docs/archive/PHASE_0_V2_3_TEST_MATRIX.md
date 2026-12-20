# SEETECH Digital Platform — Phase 0 Version 2.3 Executable Test Matrix

**Document Version:** 2.3.0  
**Date:** November 2026  
**Status:** Authoritative Test Specification Matrix  
**Scope:** Phase 0 Architecture Validation Testing across All Risk Domains  

---

## 1. Concurrency Slot Accounting & Task Engine Test Matrix

| Test ID | Risk Addressed | Preconditions | Test Steps | Expected Result | Failure Condition | Automation Feasibility |
|---|---|---|---|---|---|---|
| **TEST-TASK-01** | Slot leakage on expired task reclaim | 1 task in `status='PENDING'`; `active_slots=0`, `max=2`. | 1. Worker A claims task.<br/>2. Worker A ceases heartbeat.<br/>3. Lease expires (`locked_until < NOW()`).<br/>4. Worker B executes Reclaim query.<br/>5. Inspect `active_slots`. | Task ownership transfers to Worker B; `active_slots` remains strictly 1 (NOT 2). | `active_slots` becomes 2 or slot is double-counted. | Automated (Pytest async) |
| **TEST-TASK-02** | Stale worker zombie overwrite (Fencing Token) | Task 1 claimed by Worker A with `lease_generation=1`. | 1. Worker A stalls.<br/>2. Lease expires.<br/>3. Worker B reclaims Task 1 (`lease_generation=2`).<br/>4. Worker A attempts result commit with `generation=1`. | Worker A's commit updates 0 rows; Worker A logs `STALE_WORKER_FENCED` and discards result. Worker B's state preserved. | Worker A overwrites Worker B's result or updates row. | Automated (Pytest async) |
| **TEST-TASK-03** | Concurrency cap enforcement | `active_slots=2`, `max_concurrent_slots=2`. 3 tasks pending. | 1. Worker C attempts initial claim for Task 3.<br/>2. Check query return. | Query returns 0 rows (waits/skips); Task 3 remains `PENDING`. No slot over-allocation. | Task 3 claimed while `active_slots >= max_concurrent_slots`. | Automated (Pytest async) |
| **TEST-TASK-04** | Slot release on retry scheduling | Task running; `active_slots=1`. | 1. Task encounters transient network error.<br/>2. Worker executes retry query (`status='PENDING'`).<br/>3. Inspect `active_slots`. | Task transitions to `PENDING` with backoff; `active_slots` decrements to 0. Slot available for other jobs. | `active_slots` remains 1 while task is waiting in backoff. | Automated (Pytest async) |
| **TEST-TASK-05** | Slot release on cancellation | Task running; `active_slots=1`. | 1. Admin calls `POST /admin/ai/tasks/{id}/cancel`.<br/>2. Cancellation query executes.<br/>3. Inspect `active_slots`. | Task transitions to `CANCELLED`; `active_slots` decrements to 0 immediately. | Slot remains occupied after cancellation. | Automated (Pytest async) |
| **TEST-TASK-06** | Slot reconciliation after ungraceful crash | Database simulated crash leaving `active_slots=2` but zero tasks running. | 1. Execute slot reconciliation query. | `active_slots` atomically resets to 0 matching live unexpired `PROCESSING` tasks. | Drift persists; slots remain occupied when no tasks run. | Automated (Pytest SQL script) |

---

## 2. Category Data Integrity & Concurrency Test Matrix

| Test ID | Risk Addressed | Preconditions | Test Steps | Expected Result | Failure Condition | Automation Feasibility |
|---|---|---|---|---|---|---|
| **TEST-CAT-01** | Adding secondary category equal to primary | Product P has `primary_category_id = C1`. | 1. Attempt `INSERT INTO product_categories (product_id, category_id) VALUES (P, C1);` | Trigger `trg_check_secondary_category_not_primary` raises exception (`check_violation`). | Insertion succeeds. | Automated (Pytest DB) |
| **TEST-CAT-02** | Setting primary category to existing secondary | Product P has `primary_category_id = C1`, secondary `C2`. | 1. Attempt `UPDATE products SET primary_category_id = C2 WHERE id = P;` | Trigger `trg_check_primary_category_not_secondary` raises exception (`check_violation`). | Update succeeds creating duplicate category membership. | Automated (Pytest DB) |
| **TEST-CAT-03** | Atomic category swap protocol | Product P has primary `C1`, secondary `C2`. | 1. `BEGIN;`<br/>2. `SELECT id FROM products WHERE id = P FOR UPDATE;`<br/>3. `DELETE FROM product_categories WHERE product_id=P AND category_id=C2;`<br/>4. `UPDATE products SET primary_category_id = C2 WHERE id = P;`<br/>5. `INSERT INTO product_categories VALUES (P, C1);`<br/>6. `COMMIT;` | Swap completes successfully with zero trigger violations. Primary becomes `C2`, secondary becomes `C1`. | Trigger fails valid atomic swap or transaction aborts. | Automated (Pytest DB) |
| **TEST-CAT-04** | Concurrent conflicting category updates | Product P has primary `C1`. | 1. Tx 1 begins and executes `SELECT ... FOR UPDATE` on P.<br/>2. Tx 2 attempts to update categories for P concurrently. | Tx 2 blocks until Tx 1 commits; evaluates against updated state; no race condition or inconsistency. | Both transactions execute simultaneously producing invalid state. | Automated (Pytest async multi-connection) |
| **TEST-CAT-05** | Category deletion with RESTRICT | Category C1 contains products. | 1. Attempt `DELETE FROM categories WHERE id = C1;` | Database rejects deletion with foreign key violation (`foreign_key_violation`, code `23503`). | Category is deleted, cascading or orphaning products. | Automated (Pytest DB) |

---

## 3. Authenticated Backup & Clean Database Restore Test Matrix

| Test ID | Risk Addressed | Preconditions | Test Steps | Expected Result | Failure Condition | Automation Feasibility |
|---|---|---|---|---|---|---|
| **TEST-BAK-01** | Backup tampering detection (AES-256-GCM / MDC) | Valid encrypted backup file created. | 1. Flip 1 bit in ciphertext file.<br/>2. Attempt decryption using `restore_db.sh`. | Decryption halts immediately with authentication/integrity error; zero data passed to PostgreSQL. | Corrupted dump piped into database or silent error. | Automated (Bash script) |
| **TEST-BAK-02** | Mandatory offsite backup enforcement | Production environment; `rclone` unconfigured or remote unreachable. | 1. Execute `backup_db.sh`. | Script exits with code 1; dispatches alert webhook; fails cron job. | Script exits 0 while offsite upload failed. | Automated (Bash mock test) |
| **TEST-BAK-03** | Restoration into clean target database | Target container running. | 1. Execute `CONFIRM_OVERWRITE_RESTORE=true ./restore_db.sh backup.enc target_container seetech_clean_db`. | Provisions clean database `seetech_clean_db`; imports dump; verifies table counts (`products > 0`, `rfqs > 0`). | Restores into existing dirty database or overwrites production without prompt. | Automated (Docker bash test) |
| **TEST-BAK-04** | Production overwrite safety block | Backup file available. | 1. Run `./restore_db.sh backup.enc seetech_prod_postgres seetech_db` without `CONFIRM_OVERWRITE_RESTORE=true`. | Script immediately halts with exit code 1; refuses to touch production container. | Script proceeds with restore on production. | Automated (Bash test) |
| **TEST-BAK-05** | Restored media reference consistency | Database restored into clean target. | 1. Query all `media_files.storage_path`.<br/>2. Check existence on restored media volume. | 100% of database media references resolve to physical files on disk. | Broken image paths or missing files in media library. | Automated (Pytest script) |

---

## 4. Transactional Outbox Reliability & SMTP Ambiguity Test Matrix

| Test ID | Risk Addressed | Preconditions | Test Steps | Expected Result | Failure Condition | Automation Feasibility |
|---|---|---|---|---|---|---|
| **TEST-OUT-01** | RFQ lead commit during SMTP outage | SMTP relay container stopped / unreachable. | 1. Submit RFQ via `POST /api/v1/public/rfq`. | HTTP 201 Created returned; RFQ record, items, and outbox notification committed in database. Status `PENDING`. | RFQ submission fails with 500 error or lead is lost. | Automated (Pytest mock SMTP) |
| **TEST-OUT-02** | Bounded SMTP timeout & exponential backoff | Outbox notification `PENDING`; SMTP hangs without response. | 1. Outbox worker claims notification.<br/>2. Worker connects to hanging SMTP server. | Worker socket times out after 20s; increments `attempts=1`; schedules next retry with exponential backoff + jitter. | Worker hangs indefinitely or drops task without retry. | Automated (Pytest mock SMTP timeout) |
| **TEST-OUT-03** | Expired outbox lease reclaim | Notification claimed by Worker A; Worker A killed. | 1. 2 minutes elapse (`locked_until < NOW()`).<br/>2. Worker B executes outbox claim query. | Worker B reclaims notification with `lease_generation = 2`; dispatches email cleanly. | Notification remains permanently stuck in `PROCESSING`. | Automated (Pytest async) |
| **TEST-OUT-04** | Duplicate-send ambiguity tolerance | Email sent; network drops before `250 OK` acknowledgment. | 1. Worker times out, retries, and sends email again.<br/>2. Verify outbox state. | Outbox marks `SENT`; at-least-once delivery honored; RFQ data completely preserved. | Application crashes or permanently marks lead as failed. | Automated (Pytest test) |
| **TEST-OUT-05** | Manual CMS resend without duplicate rows | Notification in `status='FAILED'`. | 1. Call `POST /admin/rfqs/{id}/notifications/{nid}/retry`. | Existing row resets to `PENDING`, `attempts=0`, `lease_generation=lease_generation+1`. Zero new duplicate rows created. | Creates a duplicate notification row in outbox table. | Automated (Pytest API) |

---

## 5. Scalable Chunked PDF Resource Governance Test Matrix

| Test ID | Risk Addressed | Preconditions | Test Steps | Expected Result | Failure Condition | Automation Feasibility |
|---|---|---|---|---|---|---|
| **TEST-PDF-01** | Large manual memory bounding (< 512MB RAM) | 300-page broadcast manual PDF uploaded. | 1. Task runner launches chunked extraction pipeline.<br/>2. Monitor subprocess memory via `getrusage()`. | Peak RAM strictly $\le 512\text{MB}$; extracts targeted specification pages in batches of 5–8 pages. | Subprocess exceeds 512MB RAM or triggers Linux OOM killer. | Automated (Pytest resource benchmark) |
| **TEST-PDF-02** | Subprocess checkpointing and interrupted resume | Extraction task in progress on batch 3 of 6. | 1. Simulate process termination on batch 3.<br/>2. Worker reclaims task after lease expiration. | Worker inspects `checkpoint_data` and resumes directly from batch 4 without re-parsing batches 1–3. | Worker restarts from page 1 or task fails permanently. | Automated (Pytest async) |
| **TEST-PDF-03** | Encrypted / corrupted PDF rejection | Password-protected PDF uploaded. | 1. Call `POST /admin/ai/tasks` with encrypted PDF. | Phase 1 inspection immediately rejects document with HTTP 422: `ENCRYPTED_PDF_REJECTED`. Zero background jobs enqueued. | System enqueues task or hangs trying to parse. | Automated (Pytest API) |
| **TEST-PDF-04** | Temporary file cleanup on exit | Task running with temporary page files in `/tmp`. | 1. Task completes successfully OR fails with error.<br/>2. Inspect `/tmp/seetech_pdf_*`. | `finally:` block executes `shutil.rmtree()`; zero residual files remain on host disk. | Leaked temporary files accumulate on VPS storage. | Automated (Pytest filesystem audit) |
| **TEST-PDF-05** | Global PDF concurrency cap | 2 PDF extraction tasks currently running. | 1. Third PDF task submitted by another admin. | Third task remains `PENDING` waiting for a concurrency slot in `system_task_concurrency_slots`. | Third task starts concurrently exceeding VPS memory limits. | Automated (Pytest async) |

---

## 6. Rate Limiting Synchronization Test Matrix

| Test ID | Risk Addressed | Preconditions | Test Steps | Expected Result | Failure Condition | Automation Feasibility |
|---|---|---|---|---|---|---|
| **TEST-RAT-01** | Synchronized B2B RFQ rate limiting | Client IP sending burst of requests. | 1. Send 10 RFQ requests within 1 hour.<br/>2. Send 11th request. | First 10 requests accepted; 11th request returns HTTP 429 Too Many Requests with `Retry-After: 3600`. | 11th request passes or legitimate burst blocked early. | Automated (Locust / Pytest API) |
| **TEST-RAT-02** | Cloudflare real-IP restoration | Requests routed through Cloudflare headers. | 1. Send request with `CF-Connecting-IP: 203.0.113.195` from Cloudflare IP range. | Nginx logs and rate-limiting zones use `203.0.113.195` rather than Cloudflare proxy IP. | All requests share Cloudflare edge IP causing false rate limits. | Automated (Curl integration test) |
| **TEST-RAT-03** | Admin login brute-force lockout | Attacker sending rapid password guesses. | 1. Send 5 invalid login attempts within 1 minute. | 6th attempt rejected by Nginx with HTTP 429; FastAPI locks account for 15 minutes. | Unlimited login attempts permitted. | Automated (Pytest API) |

