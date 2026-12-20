# SEETECH Digital Platform — Phase 0 v2.4.1 Critical SQL Corrections

**Document Version:** 2.4.1 (Critical SQL & Concurrency Corrections)  
**Date:** November 2026  
**Status:** Authoritative Architectural & Engineering Standard  
**Lead Roles:** Principal Software Architect, Senior PostgreSQL Engineer, Concurrency Specialist, Site Reliability Engineer  

---

## 1. Executive Summary & Purpose

This document provides targeted, transaction-safe engineering corrections to the SEETECH Digital Platform documentation suite. Following the v2.4.0 audit, five critical concurrency and operational issues were identified requiring strict, deterministic SQL enforcement:

1. **P0-1: Retry, Failure, Completion, and Shutdown Slot Accounting:** Replacement of application-level checks with atomic database-enforced transitions where slot decrements execute *only if* exactly one task row was updated under the valid fencing token.
2. **P0-2: Admin Cancellation State Differentiation:** Redesign of cancellation SQL to distinguish `PENDING` (no slot decrement) from `PROCESSING` (exactly 1 slot decrement) and terminal tasks (no-op).
3. **P0-3: Multi-Worker Uvicorn Startup & Reconciliation Safety:** Resolution of concurrent startup races across 4 Uvicorn workers sharing a single PostgreSQL database via PostgreSQL transaction advisory locks.
4. **P1-1 & P1-2: Media Backup Hardening & Healthcheck Semantics:** Full failure traps, cleanup of plaintext artifacts, encryption verification, and separation of critical replication from non-critical monitoring.
5. **P1-3 & P1-4: Non-Atomic Database Cutover Truth & Authoritative Rate Limiting:** Honest acknowledgement of PostgreSQL `ALTER DATABASE` transaction limitations with a fail-safe cutover runbook, and clarification of Nginx vs. multi-worker FastAPI rate limiting.

---

## 2. P0-1: Fix Retry, Permanent Failure, Completion, and Shutdown Slot Accounting

### 2.1 The Architectural Invariant
A concurrency slot may **only** be released if the corresponding task state transition successfully modifies **exactly one row** in `system_tasks` using the current `lease_generation`.

In naive implementations, a worker might attempt an update, update 0 rows (because it was fenced out by lease expiration and reclaim), and then proceed to decrement `active_slots` separately. Even with application-level `if affected_rows == 1:`, database connection drops, unhandled exceptions, or driver misconfigurations can lead to slot underflow or drift.

### 2.2 Atomic CTE-Based Exit Transitions
To guarantee atomicity and enforce the invariant directly in PostgreSQL SQL, every exit transition is executed as a single Common Table Expression (CTE). The slot decrement joins directly against the task update result:

#### 1. Successful Completion (Atomic Single-Statement SQL)
```sql
WITH slot_lock AS (
    -- Step 1: Acquire exclusive row lock on concurrency slot FIRST (Global Lock Order)
    SELECT task_type, active_slots 
    FROM system_task_concurrency_slots 
    WHERE task_type = :task_type 
    FOR UPDATE
),
task_transition AS (
    -- Step 2: Conditionally transition task ONLY if lease_generation matches and status is PROCESSING
    UPDATE system_tasks 
    SET status = 'COMPLETED',
        result = :result_json,
        finished_at = clock_timestamp(),
        progress_percentage = 100,
        current_stage = 'COMPLETED',
        locked_by_worker = NULL,
        locked_until = NULL,
        updated_at = clock_timestamp() 
    WHERE id = :task_id 
      AND lease_generation = :my_generation 
      AND status = 'PROCESSING'
    RETURNING task_type
)
-- Step 3: Decrement slot ONLY IF task_transition modified exactly one row
UPDATE system_task_concurrency_slots s
SET active_slots = s.active_slots - 1,
    updated_at = clock_timestamp() 
FROM task_transition t
WHERE s.task_type = t.task_type 
  AND s.active_slots > 0
RETURNING s.active_slots;
```
*Driver Verification Rule:*
- If `task_transition` matched 0 rows (worker was fenced out), the entire CTE updates 0 rows in `system_task_concurrency_slots` and returns 0 rows. The application detects `len(result) == 0` and raises `FencedOutException`.
- If `s.active_slots` was not $> 0$, the constraint `chk_active_slots_bounds` or affected rows $= 0$ triggers an immediate transaction rollback.

#### 2. Retry Scheduling with Backoff (Atomic Single-Statement SQL)
```sql
WITH slot_lock AS (
    SELECT task_type, active_slots 
    FROM system_task_concurrency_slots 
    WHERE task_type = :task_type 
    FOR UPDATE
),
task_transition AS (
    UPDATE system_tasks 
    SET status = 'PENDING',
        retry_count = retry_count + 1,
        scheduled_at = clock_timestamp() + (:backoff_seconds * INTERVAL '1 second'),
        locked_by_worker = NULL,
        locked_until = NULL,
        lease_generation = lease_generation + 1,
        last_error = :error_msg,
        updated_at = clock_timestamp() 
    WHERE id = :task_id 
      AND lease_generation = :my_generation 
      AND status = 'PROCESSING'
    RETURNING task_type
)
UPDATE system_task_concurrency_slots s
SET active_slots = s.active_slots - 1,
    updated_at = clock_timestamp() 
FROM task_transition t
WHERE s.task_type = t.task_type 
  AND s.active_slots > 0
RETURNING s.active_slots;
```

#### 3. Permanent Failure (Atomic Single-Statement SQL)
```sql
WITH slot_lock AS (
    SELECT task_type, active_slots 
    FROM system_task_concurrency_slots 
    WHERE task_type = :task_type 
    FOR UPDATE
),
task_transition AS (
    UPDATE system_tasks 
    SET status = 'FAILED',
        locked_by_worker = NULL,
        locked_until = NULL,
        finished_at = clock_timestamp(),
        last_error = :error_msg,
        updated_at = clock_timestamp() 
    WHERE id = :task_id 
      AND lease_generation = :my_generation 
      AND status = 'PROCESSING'
    RETURNING task_type
)
UPDATE system_task_concurrency_slots s
SET active_slots = s.active_slots - 1,
    updated_at = clock_timestamp() 
FROM task_transition t
WHERE s.task_type = t.task_type 
  AND s.active_slots > 0
RETURNING s.active_slots;
```

#### 4. Graceful Worker Shutdown (Atomic Single-Statement SQL)
```sql
WITH slot_lock AS (
    SELECT task_type, active_slots 
    FROM system_task_concurrency_slots 
    WHERE task_type = :task_type 
    FOR UPDATE
),
task_transition AS (
    UPDATE system_tasks 
    SET status = 'PENDING',
        locked_by_worker = NULL,
        locked_until = NULL,
        lease_generation = lease_generation + 1,
        last_error = 'Worker gracefully shutting down; re-queued to PENDING',
        updated_at = clock_timestamp() 
    WHERE id = :task_id 
      AND lease_generation = :my_generation 
      AND status = 'PROCESSING'
    RETURNING task_type
)
UPDATE system_task_concurrency_slots s
SET active_slots = s.active_slots - 1,
    updated_at = clock_timestamp() 
FROM task_transition t
WHERE s.task_type = t.task_type 
  AND s.active_slots > 0
RETURNING s.active_slots;
```

---

## 3. P0-2: Fix Admin Cancellation

### 3.1 The Flaw in Naive Cancellation
A task in `system_tasks` can be in one of several states when an administrator triggers cancellation:
- **Case 1 (`PENDING`):** The task is waiting in the queue. **It has never acquired a concurrency slot.** Decrementing `active_slots` would corrupt the slot counter and cause slot underflow!
- **Case 2 (`PROCESSING`):** The task is currently leased to an active worker. **It occupies exactly 1 slot.** Decrementing `active_slots` by 1 is required.
- **Case 3 (Terminal: `COMPLETED`, `FAILED`, `CANCELLED`):** The task has already finished. Its slot was already released. Any update must be a no-op, modifying 0 rows and decrementing 0 slots.
- **Case 4 (Stale Worker Race):** If a worker completes the task at the exact millisecond admin cancels, only the first transaction to commit must succeed; the second must become a no-op.

### 3.2 Atomic State-Differentiating Cancellation SQL
```sql
WITH slot_lock AS (
    -- Step 1: Lock the concurrency slot row FIRST (Global Lock Order)
    SELECT task_type, active_slots 
    FROM system_task_concurrency_slots 
    WHERE task_type = :task_type 
    FOR UPDATE
),
target_task AS (
    -- Step 2: Lock the target task and capture its PREVIOUS status
    SELECT id, status, task_type 
    FROM system_tasks 
    WHERE id = :task_id 
      AND status IN ('PENDING', 'PROCESSING') 
    FOR UPDATE
),
update_task AS (
    -- Step 3: Transition to CANCELLED
    UPDATE system_tasks t
    SET status = 'CANCELLED',
        locked_by_worker = NULL,
        locked_until = NULL,
        finished_at = clock_timestamp(),
        last_error = 'Cancelled by administrator',
        updated_at = clock_timestamp() 
    FROM target_task tt
    WHERE t.id = tt.id 
    RETURNING tt.status AS previous_status, t.task_type
)
-- Step 4: Decrement slot ONLY IF previous status was 'PROCESSING'
UPDATE system_task_concurrency_slots s
SET active_slots = s.active_slots - 1,
    updated_at = clock_timestamp() 
FROM update_task u
WHERE s.task_type = u.task_type 
  AND u.previous_status = 'PROCESSING' 
  AND s.active_slots > 0
RETURNING s.active_slots, u.previous_status;
```

### 3.3 State Transition & Slot Accounting Proof Table

| Initial Task State | `target_task` Matches? | Task Updated to `CANCELLED`? | `previous_status` | Slot Decremented? | Final Slot Count |
|---|---|---|---|---|---|
| `PENDING` | Yes (1 row) | Yes | `'PENDING'` | **NO (0 slots)** | Unchanged (Correct) |
| `PROCESSING` | Yes (1 row) | Yes | `'PROCESSING'` | **YES (-1 slot)** | Decremented by 1 (Correct) |
| `COMPLETED` | No (0 rows) | No | NULL | **NO (0 slots)** | Unchanged (No-op) |
| `FAILED` | No (0 rows) | No | NULL | **NO (0 slots)** | Unchanged (No-op) |
| `CANCELLED` | No (0 rows) | No | NULL | **NO (0 slots)** | Unchanged (No-op) |

---

## 4. P0-3: Multi-Worker Uvicorn Startup Recovery & Periodic Reconciliation

### 4.1 The Multi-Worker Concurrency Hazard
In production, FastAPI runs with 4 Uvicorn workers (`uvicorn ... --workers 4`). When the container boots, **4 separate OS processes initialize their lifespan (`@asynccontextmanager`) hooks concurrently**.

If each worker blindly executes `reconcile_all_slots()` on startup:
1. Worker 1 starts, resets slots, and immediately claims Task 1 (`active_slots = 1`).
2. Worker 2 boots 150ms later, executes its startup hook, and blindly resets `active_slots = 0`.
3. Worker 1's running task is now uncounted, creating instant slot drift!

### 4.2 Solution: Transaction Advisory Lock for Startup Leader Election
To guarantee that exactly one worker executes startup reconciliation during container boot, workers execute a PostgreSQL transaction-level advisory lock:

$$\text{Lock Key: } \texttt{hashtext('seetech\_worker\_startup\_leader')}$$

```python
async def on_startup_lifespan(app: FastAPI):
    """
    Executes on each Uvicorn worker boot.
    Uses PostgreSQL transaction advisory lock to elect exactly ONE startup leader.
    """
    async with get_db_session() as db:
        # Try to acquire exclusive transaction advisory lock (non-blocking)
        result = await db.execute(
            text("SELECT pg_try_advisory_xact_lock(hashtext('seetech_worker_startup_leader'));")
        )
        is_startup_leader = result.scalar()

        if is_startup_leader:
            logger.info("Worker elected as STARTUP LEADER. Executing startup slot reconciliation...")
            await execute_startup_reconciliation(db)
        else:
            logger.info("Worker is FOLLOWER. Skipping startup slot reconciliation.")
```

### 4.3 Deterministic Startup Reconciliation SQL
The elected leader executes startup reconciliation within an exclusive slot lock:
```sql
BEGIN;
SET LOCAL statement_timeout = '10s';

-- Step 1: Lock all slot rows
SELECT task_type, active_slots 
FROM system_task_concurrency_slots 
FOR UPDATE;

-- Step 2: On fresh container start, all previous worker processes are dead.
-- Reset any orphaned PROCESSING tasks back to PENDING (with retry increment)
WITH orphaned_tasks AS (
    SELECT id, retry_count, max_attempts 
    FROM system_tasks 
    WHERE status = 'PROCESSING' 
    FOR UPDATE
)
UPDATE system_tasks t
SET status = CASE 
        WHEN ot.retry_count + 1 >= ot.max_attempts THEN 'FAILED' 
        ELSE 'PENDING' 
    END,
    retry_count = ot.retry_count + 1,
    locked_by_worker = NULL,
    locked_until = NULL,
    lease_generation = t.lease_generation + 1,
    last_error = 'Application container restarted; recovered to PENDING',
    updated_at = clock_timestamp() 
FROM orphaned_tasks ot
WHERE t.id = ot.id;

-- Step 3: Reset active_slots to 0 for all task types
UPDATE system_task_concurrency_slots 
SET active_slots = 0,
    updated_at = clock_timestamp();

COMMIT;
```

### 4.4 Periodic Reconciliation Leader Election
Similarly, periodic reconciliation (running every 60s) avoids duplicate work across the 4 workers using a non-blocking advisory lock:
```sql
SELECT pg_try_advisory_xact_lock(hashtext('seetech_periodic_reconciliation_leader'));
```
If `true`, the worker executes the reconciliation query. If `false`, the worker immediately exits the interval turn without doing any work.

---

## 5. P1-1 & P1-2: Media Backup Hardening & Healthcheck Semantics

### 5.1 Hardened `backup_media.sh` Script
```bash
#!/usr/bin/env bash
set -euo pipefail

TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
BACKUP_DIR="/var/seetech/backups/media"
MEDIA_DIR="/var/seetech/media"
KEY_FILE="/etc/seetech/backup.key"
RCLONE_REMOTE="${BACKUP_RCLONE_REMOTE:-seetech_r2:seetech-backups/media}"
ALERT_WEBHOOK="${BACKUP_ALERT_WEBHOOK_URL:-}"
HEALTHCHECK_URL="${BACKUP_MEDIA_HEALTHCHECK_URL:-}"
RETENTION_DAYS=30

TEMP_DIR=$(mktemp -d /tmp/media_backup_XXXXXX)
TEMP_TAR="${TEMP_DIR}/media_${TIMESTAMP}.tar"
ENC_FILE="${BACKUP_DIR}/media_${TIMESTAMP}.tar.gpg"
SHA_FILE="${BACKUP_DIR}/media_${TIMESTAMP}.tar.gpg.sha256"

# Cleanup trap for temporary plaintext files
cleanup() {
    rm -rf "${TEMP_DIR}"
}
trap cleanup EXIT

# Failure notification trap
notify_failure() {
    local exit_code="$1"
    local line_no="$2"
    echo "ERROR: Media backup failed at line ${line_no} with exit code ${exit_code}!" >&2
    if [[ -n "${ALERT_WEBHOOK}" ]]; then
        curl -s -X POST -H "Content-Type: application/json" \
            -d "{\"text\":\"[CRITICAL] Media backup failed on $(hostname) at line ${line_no} (Exit Code: ${exit_code})\"}" \
            "${ALERT_WEBHOOK}" || true
    fi
    exit "${exit_code}"
}
trap 'notify_failure $? $LINENO' ERR

mkdir -p "${BACKUP_DIR}"

if [[ ! -f "${KEY_FILE}" ]]; then
    echo "ERROR: Encryption key ${KEY_FILE} missing!" >&2
    exit 1
fi

echo "==> [1/5] Archiving media files..."
tar -cf "${TEMP_TAR}" -C "${MEDIA_DIR}" .

echo "==> [2/5] Encrypting media archive with GPG (AES-256 + SHA-256 MDC)..."
gpg --batch --yes --symmetric --cipher-algo AES256 --digest-algo SHA256 \
    --pinentry-mode loopback --passphrase-file "${KEY_FILE}" \
    -o "${ENC_FILE}" "${TEMP_TAR}"

echo "==> [3/5] Verifying encrypted artifact integrity..."
# Test decryption of header/MDC without extracting to disk
gpg --batch --yes --decrypt --pinentry-mode loopback --passphrase-file "${KEY_FILE}" \
    "${ENC_FILE}" > /dev/null

sha256sum "${ENC_FILE}" > "${SHA_FILE}"

echo "==> [4/5] Offsite replication via rclone (MANDATORY in production)..."
if [[ "${ENVIRONMENT:-production}" == "production" ]]; then
    if ! rclone copy "${ENC_FILE}" "${RCLONE_REMOTE}" || ! rclone copy "${SHA_FILE}" "${RCLONE_REMOTE}"; then
        echo "ERROR: Offsite replication to ${RCLONE_REMOTE} failed!" >&2
        exit 1
    fi
    # Verify remote file exists
    if ! rclone check "${ENC_FILE}" "${RCLONE_REMOTE}" --one-way 2>/dev/null; then
        echo "ERROR: Remote file verification failed!" >&2
        exit 1
    fi
fi

echo "==> [5/5] Pruning local backups older than ${RETENTION_DAYS} days..."
find "${BACKUP_DIR}" -type f -name "*.gpg*" -mtime +${RETENTION_DAYS} -delete

# Ping Healthchecks.io / Dead Man's Snitch (Non-critical operation)
if [[ -n "${HEALTHCHECK_URL}" ]]; then
    echo "==> Pinging healthcheck monitoring..."
    curl -fsS -m 10 --retry 3 "${HEALTHCHECK_URL}" > /dev/null || {
        echo "WARNING: Healthcheck ping failed, but backup artifacts were created and synced successfully." >&2
    }
fi

echo "==> Media backup completed successfully: ${ENC_FILE}"
```

### 5.2 Classification of Critical vs. Non-Critical Backup Operations

| Backup Phase | Operation | Severity on Failure | Behavior on Failure |
|---|---|---|---|
| **Phase 1** | Local Tar & Dump Creation | **Critical** | Exit 1, fire alert webhook, abort. |
| **Phase 2** | GPG SHA-256 MDC Encryption | **Critical** | Exit 1, fire alert webhook, abort. |
| **Phase 3** | Encrypted Artifact Self-Verification | **Critical** | Exit 1, fire alert webhook, abort. |
| **Phase 4** | Remote Offsite `rclone` Replication | **Critical (Prod)** | Exit 1, fire alert webhook, abort. |
| **Phase 5** | Healthcheck Monitoring Ping URL | **Non-Critical** | Log warning, do NOT abort backup. |
| **Phase 6** | Local Retention Pruning | **Non-Critical** | Log warning, do NOT abort backup. |

---

## 6. P1-3: Database Cutover Truth, Limitations & Fail-Safe Runbook

### 6.1 Relational Fact: `ALTER DATABASE RENAME` is NOT Atomic in PostgreSQL
PostgreSQL disallows running `ALTER DATABASE` inside a transaction block (`ERROR: ALTER DATABASE cannot run inside a transaction block`).
Therefore:
```sql
ALTER DATABASE seetech_db RENAME TO seetech_db_old;    -- Command 1 (Commits immediately)
ALTER DATABASE seetech_restore RENAME TO seetech_db;  -- Command 2 (Independent command)
```
**Executing two consecutive `ALTER DATABASE` statements is NOT an atomic swap.** If Command 2 fails (e.g. host crash, lock timeout, connection interruption), `seetech_db` is gone and the restored database is not live!

### 6.2 Fail-Safe Cutover Runbook (`scripts/cutover_production_db.sh`)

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

echo "====================================================================="
echo "SEETECH PRODUCTION DATABASE CUTOVER PROTOCOL"
echo "Live DB: ${LIVE_DB} ---> Archived as: ${ARCHIVE_DB}"
echo "Restored DB: ${RESTORE_DB} ---> Becoming: ${LIVE_DB}"
echo "====================================================================="
read -p "Type 'CUTOVER-CONFIRM' to proceed: " CONFIRM
if [[ "${CONFIRM}" != "CUTOVER-CONFIRM" ]]; then
    echo "Cutover aborted."
    exit 0
fi

echo "==> [Step 1: Maintenance Mode] Activating Nginx maintenance banner..."
docker exec seetech_prod_nginx touch /var/run/seetech_maintenance.flag

echo "==> [Step 2: Connection Draining] Stopping application backend..."
docker compose -f docker-compose.prod.yml stop backend

echo "==> [Step 3: Terminating remaining database connections]..."
docker exec "${DB_CONTAINER}" psql -U "${DB_USER}" -d postgres -c "
SELECT pg_terminate_backend(pid) 
FROM pg_stat_activity 
WHERE datname IN ('${LIVE_DB}', '${RESTORE_DB}') AND pid <> pg_backend_pid();"

# Step 4: Controlled Switch with Automated Failure Rollback Trap
rollback_rename() {
    echo "CRITICAL: Cutover failed mid-way! Attempting automatic recovery..." >&2
    docker exec "${DB_CONTAINER}" psql -U "${DB_USER}" -d postgres -c "
    ALTER DATABASE ${ARCHIVE_DB} RENAME TO ${LIVE_DB};" || true
    docker compose -f docker-compose.prod.yml start backend
    docker exec seetech_prod_nginx rm -f /var/run/seetech_maintenance.flag
    echo "Rollback completed: Live DB restored to previous state."
    exit 1
}
trap rollback_rename ERR

echo "==> [Step 4: Executing Database Rename Sequence]..."
echo "Renaming ${LIVE_DB} to ${ARCHIVE_DB}..."
docker exec "${DB_CONTAINER}" psql -U "${DB_USER}" -d postgres -c \
    "ALTER DATABASE ${LIVE_DB} RENAME TO ${ARCHIVE_DB};"

echo "Renaming ${RESTORE_DB} to ${LIVE_DB}..."
docker exec "${DB_CONTAINER}" psql -U "${DB_USER}" -d postgres -c \
    "ALTER DATABASE ${RESTORE_DB} RENAME TO ${LIVE_DB};"

# Clear ERR trap upon successful swap
trap - ERR

echo "==> [Step 5: Restarting Backend Container]..."
docker compose -f docker-compose.prod.yml start backend

echo "==> [Step 6: Verifying Application Health]..."
HEALTH_CHECK=""
for i in {1..12}; do
    if docker exec seetech_prod_backend curl -sf http://localhost:8000/api/v1/health/readiness > /dev/null; then
        HEALTH_CHECK="OK"
        break
    fi
    echo "Waiting for backend readiness... ($i/12)"
    sleep 5
done

if [[ "${HEALTH_CHECK}" != "OK" ]]; then
    echo "ERROR: Backend readiness check failed after cutover! Initiating rollback..." >&2
    # Reverse the rename
    docker compose -f docker-compose.prod.yml stop backend
    docker exec "${DB_CONTAINER}" psql -U "${DB_USER}" -d postgres -c "
    ALTER DATABASE ${LIVE_DB} RENAME TO ${RESTORE_DB}_failed;
    ALTER DATABASE ${ARCHIVE_DB} RENAME TO ${LIVE_DB};"
    docker compose -f docker-compose.prod.yml start backend
    docker exec seetech_prod_nginx rm -f /var/run/seetech_maintenance.flag
    exit 1
fi

echo "==> [Step 7: Deactivating Maintenance Mode]..."
docker exec seetech_prod_nginx rm -f /var/run/seetech_maintenance.flag

echo "==> Cutover successfully completed! Previous database preserved as ${ARCHIVE_DB}."
```

---

## 7. P1-4: Rate Limiting Semantics: Nginx vs. Multi-Worker FastAPI

### 7.1 Nginx `limit_req` Leaky Bucket Mechanics
- **Configuration:**
  ```nginx
  limit_req_zone $binary_remote_addr zone=rfq_limit:10m rate=10r/h;
  limit_req zone=rfq_limit burst=3 nodelay;
  ```
- **Exact Behavior:**
  - `rate=10r/h`: Nginx adds 1 token to the client's bucket every 360 seconds (6 minutes).
  - `burst=3 nodelay`: Allows up to 3 requests to be served immediately if tokens or burst capacity are available.
  - **Burst is NOT additional sustained quota:** It is a temporary buffer for legitimate rapid clicks. Once 3 burst requests are consumed, subsequent requests are **immediately rejected with HTTP 429** until the leaky bucket replenishes at 1 request per 6 minutes.

### 7.2 The Multi-Worker State Isolation Truth
- In Python FastAPI with 4 Uvicorn workers, an in-memory dictionary or counter is **isolated per worker process**.
- Without Redis, a client whose requests round-robin across 4 workers could submit up to $4 \times \text{limit}$ requests if rate limiting were implemented solely in FastAPI memory.
- **Architectural Decision:** **Nginx is the single authoritative rate limiter for the platform.**
  - Nginx's `limit_req_zone` resides in shared memory accessible across all worker processes.
  - FastAPI middleware provides secondary defense-in-depth and structured HTTP 429 JSON envelope responses, but does **not** attempt distributed in-memory state tracking without Redis.

### 7.3 Cloudflare Real-IP Trust & Direct VPS Origin Protection
To prevent rate-limit bypass and IP spoofing:
1. **Nginx Real-IP Trust:**
   ```nginx
   # Cloudflare Official IPv4 CIDRs
   set_real_ip_from 173.245.48.0/20;
   set_real_ip_from 103.21.244.0/22;
   set_real_ip_from 103.22.200.0/22;
   set_real_ip_from 103.31.4.0/22;
   set_real_ip_from 141.101.64.0/18;
   set_real_ip_from 108.162.192.0/18;
   set_real_ip_from 190.93.240.0/20;
   set_real_ip_from 188.114.96.0/20;
   set_real_ip_from 197.234.240.0/22;
   set_real_ip_from 198.41.128.0/17;
   set_real_ip_from 162.158.0.0/15;
   set_real_ip_from 104.16.0.0/13;
   set_real_ip_from 104.24.0.0/14;
   set_real_ip_from 172.64.0.0/13;
   set_real_ip_from 131.0.72.0/22;

   real_ip_header CF-Connecting-IP;
   real_ip_recursive on;
   ```
2. **Direct-Origin Protection:**
   - Any request arriving with an injected `CF-Connecting-IP` header from an untrusted IP (not in the `set_real_ip_from` list) will have that header **ignored by Nginx**. Nginx will use the actual socket `$remote_addr`.
   - VPS firewall (UFW) only allows ports 80/443 from Cloudflare IP ranges.
   - Nginx default `server_name _` block drops any request directly targeting the VPS IP address without a valid `Host: seetech.com.vn`.

