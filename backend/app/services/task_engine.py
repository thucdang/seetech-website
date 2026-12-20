import asyncio
import json
import logging
import random
import socket
import uuid
from dataclasses import dataclass
from typing import Any, Callable, Coroutine
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_session_factory

logger = logging.getLogger(__name__)


class FencedOutError(RuntimeError):
    """Raised when a stale worker's lease_generation no longer matches the DB owner."""


class SlotAccountingError(RuntimeError):
    """Raised when slot invariants fail verification."""


@dataclass(frozen=True)
class ClaimedTask:
    id: UUID
    task_type: str
    payload: dict[str, Any]
    attempts: int
    retry_count: int
    max_attempts: int
    backoff_base_seconds: int
    checkpoint_data: dict[str, Any] | None
    lease_generation: int


STARTUP_LEADER_KEY = "seetech_worker_startup_leader"
PERIODIC_RECONCILE_KEY = "seetech_periodic_reconciliation_leader"


class DurableTaskEngine:
    """
    PostgreSQL-backed Durable Task Engine adhering strictly to v2.4.1 lock order:
      system_task_concurrency_slots -> system_tasks
    All exit transitions use atomic single-statement CTEs with fencing verification.
    """

    @staticmethod
    async def startup_reconciliation(db: AsyncSession) -> bool:
        """
        Elect exactly ONE startup leader across all 4 Uvicorn workers via non-blocking
        PostgreSQL transaction advisory lock. Only the leader resets orphaned tasks.
        """
        async with db.begin():
            await db.execute(text("SET LOCAL statement_timeout = '10s'"))
            is_leader = (
                await db.execute(
                    text("SELECT pg_try_advisory_xact_lock(hashtext(:k))"),
                    {"k": STARTUP_LEADER_KEY},
                )
            ).scalar()

            if not is_leader:
                logger.info("Worker is startup FOLLOWER; skipping startup slot reconciliation.")
                return False

            logger.info("Worker elected STARTUP LEADER; reconciling orphaned tasks and slots.")
            await db.execute(text("SELECT task_type, active_slots FROM system_task_concurrency_slots FOR UPDATE"))

            await db.execute(
                text(
                    """
                    WITH orphaned_tasks AS (
                        SELECT id, retry_count, max_attempts
                        FROM system_tasks
                        WHERE status = 'PROCESSING'
                        FOR UPDATE
                    )
                    UPDATE system_tasks t
                    SET status = CASE
                            WHEN ot.retry_count + 1 >= ot.max_attempts THEN 'FAILED'::task_status_enum
                            ELSE 'PENDING'::task_status_enum
                        END,
                        retry_count = ot.retry_count + 1,
                        locked_by_worker = NULL,
                        locked_until = NULL,
                        lease_generation = t.lease_generation + 1,
                        last_error = 'Application container restarted; recovered by startup leader',
                        updated_at = clock_timestamp()
                    FROM orphaned_tasks ot
                    WHERE t.id = ot.id
                    """
                )
            )
            await db.execute(
                text(
                    """
                    UPDATE system_task_concurrency_slots
                    SET active_slots = 0,
                        updated_at = clock_timestamp()
                    """
                )
            )
            return True

    @staticmethod
    async def periodic_reconciliation(db: AsyncSession, stale_grace_minutes: int = 2) -> bool:
        """
        Serialized reconciliation for crashed workers whose lease expired beyond grace window.
        """
        async with db.begin():
            await db.execute(text("SET LOCAL statement_timeout = '10s'"))
            is_leader = (
                await db.execute(
                    text("SELECT pg_try_advisory_xact_lock(hashtext(:k))"),
                    {"k": PERIODIC_RECONCILE_KEY},
                )
            ).scalar()
            if not is_leader:
                return False

            slot_rows = (
                await db.execute(
                    text("SELECT task_type FROM system_task_concurrency_slots ORDER BY task_type ASC FOR UPDATE")
                )
            ).fetchall()

            for (task_type,) in slot_rows:
                await db.execute(
                    text(
                        """
                        WITH expired_stale AS (
                            SELECT id, retry_count, max_attempts
                            FROM system_tasks
                            WHERE task_type = :task_type
                              AND status = 'PROCESSING'
                              AND locked_until < clock_timestamp() - (:grace_mins * INTERVAL '1 minute')
                            FOR UPDATE
                        )
                        UPDATE system_tasks t
                        SET status = CASE
                                WHEN es.retry_count + 1 >= es.max_attempts THEN 'FAILED'::task_status_enum
                                ELSE 'PENDING'::task_status_enum
                            END,
                            retry_count = es.retry_count + 1,
                            locked_by_worker = NULL,
                            locked_until = NULL,
                            lease_generation = t.lease_generation + 1,
                            last_error = CASE
                                WHEN es.retry_count + 1 >= es.max_attempts THEN 'Failed: Worker crashed and lease expired (max retries exceeded)'
                                ELSE 'Re-queued: Worker crashed and lease expired'
                            END,
                            updated_at = clock_timestamp()
                        FROM expired_stale es
                        WHERE t.id = es.id
                        """
                    ),
                    {"task_type": task_type, "grace_mins": stale_grace_minutes},
                )

                true_active = (
                    await db.execute(
                        text(
                            """
                            SELECT COUNT(*)
                            FROM system_tasks
                            WHERE task_type = :task_type
                              AND status = 'PROCESSING'
                            """
                        ),
                        {"task_type": task_type},
                    )
                ).scalar_one()

                await db.execute(
                    text(
                        """
                        UPDATE system_task_concurrency_slots
                        SET active_slots = :true_active,
                            updated_at = clock_timestamp()
                        WHERE task_type = :task_type
                        """
                    ),
                    {"task_type": task_type, "true_active": true_active},
                )
            return True

    @staticmethod
    async def claim_next_task(
        db: AsyncSession,
        *,
        task_type: str,
        worker_id: str,
        lease_minutes: int = 5,
    ) -> ClaimedTask | None:
        """Initial Claim: locks slot row FIRST, checks capacity, claims PENDING task, increments active_slots."""
        async with db.begin():
            await db.execute(text("SET LOCAL statement_timeout = '5s'"))
            slot_row = (
                await db.execute(
                    text(
                        """
                        SELECT task_type, active_slots, max_concurrent_slots
                        FROM system_task_concurrency_slots
                        WHERE task_type = :task_type
                        FOR UPDATE
                        """
                    ),
                    {"task_type": task_type},
                )
            ).first()
            if not slot_row or slot_row.active_slots >= slot_row.max_concurrent_slots:
                return None

            candidate = (
                await db.execute(
                    text(
                        """
                        SELECT id
                        FROM system_tasks
                        WHERE task_type = :task_type
                          AND status = 'PENDING'
                          AND scheduled_at <= clock_timestamp()
                        ORDER BY scheduled_at ASC, id ASC
                        LIMIT 1
                        FOR UPDATE SKIP LOCKED
                        """
                    ),
                    {"task_type": task_type},
                )
            ).first()
            if not candidate:
                return None

            claimed = (
                await db.execute(
                    text(
                        """
                        UPDATE system_tasks
                        SET status = 'PROCESSING'::task_status_enum,
                            locked_by_worker = :worker_id,
                            lease_generation = lease_generation + 1,
                            locked_until = clock_timestamp() + (:lease_mins * INTERVAL '1 minute'),
                            last_heartbeat = clock_timestamp(),
                            started_at = COALESCE(started_at, clock_timestamp()),
                            attempts = attempts + 1,
                            updated_at = clock_timestamp()
                        WHERE id = :task_id
                        RETURNING id, task_type, payload, attempts, retry_count, max_attempts,
                                  backoff_base_seconds, checkpoint_data, lease_generation
                        """
                    ),
                    {"task_id": candidate.id, "worker_id": worker_id, "lease_mins": lease_minutes},
                )
            ).first()

            await db.execute(
                text(
                    """
                    UPDATE system_task_concurrency_slots
                    SET active_slots = active_slots + 1,
                        updated_at = clock_timestamp()
                    WHERE task_type = :task_type
                    """
                ),
                {"task_type": task_type},
            )
            return ClaimedTask(**claimed._mapping)

    @staticmethod
    async def reclaim_expired_task(
        db: AsyncSession,
        *,
        task_type: str,
        worker_id: str,
        lease_minutes: int = 5,
    ) -> ClaimedTask | None:
        """Expired Reclaim: locks slot row FIRST, transfers ownership WITHOUT incrementing active_slots."""
        async with db.begin():
            await db.execute(text("SET LOCAL statement_timeout = '5s'"))
            await db.execute(
                text(
                    """
                    SELECT task_type, active_slots
                    FROM system_task_concurrency_slots
                    WHERE task_type = :task_type
                    FOR UPDATE
                    """
                ),
                {"task_type": task_type},
            )
            candidate = (
                await db.execute(
                    text(
                        """
                        SELECT id
                        FROM system_tasks
                        WHERE task_type = :task_type
                          AND status = 'PROCESSING'
                          AND locked_until < clock_timestamp()
                        ORDER BY scheduled_at ASC, id ASC
                        LIMIT 1
                        FOR UPDATE SKIP LOCKED
                        """
                    ),
                    {"task_type": task_type},
                )
            ).first()
            if not candidate:
                return None

            reclaimed = (
                await db.execute(
                    text(
                        """
                        UPDATE system_tasks
                        SET locked_by_worker = :worker_id,
                            lease_generation = lease_generation + 1,
                            locked_until = clock_timestamp() + (:lease_mins * INTERVAL '1 minute'),
                            last_heartbeat = clock_timestamp(),
                            attempts = attempts + 1,
                            updated_at = clock_timestamp()
                        WHERE id = :task_id
                        RETURNING id, task_type, payload, attempts, retry_count, max_attempts,
                                  backoff_base_seconds, checkpoint_data, lease_generation
                        """
                    ),
                    {"task_id": candidate.id, "worker_id": worker_id, "lease_mins": lease_minutes},
                )
            ).first()
            return ClaimedTask(**reclaimed._mapping)

    @staticmethod
    async def heartbeat_task(
        db: AsyncSession,
        *,
        task_id: UUID,
        lease_generation: int,
        lease_minutes: int = 5,
    ) -> bool:
        """Renew task lease only if fencing token matches."""
        async with db.begin():
            await db.execute(text("SET LOCAL statement_timeout = '5s'"))
            res = await db.execute(
                text(
                    """
                    UPDATE system_tasks
                    SET locked_until = clock_timestamp() + (:lease_mins * INTERVAL '1 minute'),
                        last_heartbeat = clock_timestamp(),
                        updated_at = clock_timestamp()
                    WHERE id = :task_id
                      AND lease_generation = :gen
                      AND status = 'PROCESSING'
                    """
                ),
                {"task_id": task_id, "gen": lease_generation, "lease_mins": lease_minutes},
            )
            return res.rowcount == 1

    @staticmethod
    async def checkpoint_task(
        db: AsyncSession,
        *,
        task_id: UUID,
        lease_generation: int,
        progress_percentage: int,
        current_stage: str,
        checkpoint_data: dict[str, Any],
        lease_minutes: int = 5,
    ) -> None:
        async with db.begin():
            await db.execute(text("SET LOCAL statement_timeout = '5s'"))
            res = await db.execute(
                text(
                    """
                    UPDATE system_tasks
                    SET progress_percentage = :pct,
                        current_stage = :stage,
                        checkpoint_data = CAST(:ckpt AS jsonb),
                        locked_until = clock_timestamp() + (:lease_mins * INTERVAL '1 minute'),
                        last_heartbeat = clock_timestamp(),
                        updated_at = clock_timestamp()
                    WHERE id = :task_id
                      AND lease_generation = :gen
                      AND status = 'PROCESSING'
                    """
                ),
                {
                    "task_id": task_id,
                    "gen": lease_generation,
                    "pct": progress_percentage,
                    "stage": current_stage,
                    "ckpt": json.dumps(checkpoint_data),
                    "lease_mins": lease_minutes,
                },
            )
            if res.rowcount != 1:
                raise FencedOutError(f"Task {task_id} checkpoint rejected (fenced out)")

    @staticmethod
    async def complete_task(
        db: AsyncSession,
        *,
        task_id: UUID,
        task_type: str,
        lease_generation: int,
        result_data: dict[str, Any],
    ) -> int:
        """P0-1 Atomic single-statement CTE completion."""
        async with db.begin():
            await db.execute(text("SET LOCAL statement_timeout = '5s'"))
            row = (
                await db.execute(
                    text(
                        """
                        WITH slot_lock AS (
                            SELECT task_type, active_slots
                            FROM system_task_concurrency_slots
                            WHERE task_type = :task_type
                            FOR UPDATE
                        ),
                        task_transition AS (
                            UPDATE system_tasks
                            SET status = 'COMPLETED'::task_status_enum,
                                result = CAST(:result_json AS jsonb),
                                finished_at = clock_timestamp(),
                                progress_percentage = 100,
                                current_stage = 'COMPLETED',
                                locked_by_worker = NULL,
                                locked_until = NULL,
                                updated_at = clock_timestamp()
                            WHERE id = :task_id
                              AND lease_generation = :gen
                              AND status = 'PROCESSING'
                            RETURNING task_type
                        )
                        UPDATE system_task_concurrency_slots s
                        SET active_slots = s.active_slots - 1,
                            updated_at = clock_timestamp()
                        FROM task_transition t
                        WHERE s.task_type = t.task_type
                          AND s.active_slots > 0
                        RETURNING s.active_slots
                        """
                    ),
                    {
                        "task_type": task_type,
                        "task_id": task_id,
                        "gen": lease_generation,
                        "result_json": json.dumps(result_data),
                    },
                )
            ).first()
            if not row:
                raise FencedOutError(f"Task {task_id} completion rejected or slot underflow")
            return int(row.active_slots)

    @staticmethod
    async def schedule_retry(
        db: AsyncSession,
        *,
        task_id: UUID,
        task_type: str,
        lease_generation: int,
        backoff_seconds: int,
        error_msg: str,
    ) -> int:
        """P0-1 Atomic single-statement CTE retry scheduling."""
        async with db.begin():
            await db.execute(text("SET LOCAL statement_timeout = '5s'"))
            row = (
                await db.execute(
                    text(
                        """
                        WITH slot_lock AS (
                            SELECT task_type, active_slots
                            FROM system_task_concurrency_slots
                            WHERE task_type = :task_type
                            FOR UPDATE
                        ),
                        task_transition AS (
                            UPDATE system_tasks
                            SET status = 'PENDING'::task_status_enum,
                                retry_count = retry_count + 1,
                                scheduled_at = clock_timestamp() + (:backoff * INTERVAL '1 second'),
                                locked_by_worker = NULL,
                                locked_until = NULL,
                                lease_generation = lease_generation + 1,
                                last_error = :err,
                                updated_at = clock_timestamp()
                            WHERE id = :task_id
                              AND lease_generation = :gen
                              AND status = 'PROCESSING'
                            RETURNING task_type
                        )
                        UPDATE system_task_concurrency_slots s
                        SET active_slots = s.active_slots - 1,
                            updated_at = clock_timestamp()
                        FROM task_transition t
                        WHERE s.task_type = t.task_type
                          AND s.active_slots > 0
                        RETURNING s.active_slots
                        """
                    ),
                    {
                        "task_type": task_type,
                        "task_id": task_id,
                        "gen": lease_generation,
                        "backoff": backoff_seconds,
                        "err": error_msg,
                    },
                )
            ).first()
            if not row:
                raise FencedOutError(f"Task {task_id} retry rejected (fenced out)")
            return int(row.active_slots)

    @staticmethod
    async def fail_permanently(
        db: AsyncSession,
        *,
        task_id: UUID,
        task_type: str,
        lease_generation: int,
        error_msg: str,
    ) -> int:
        """P0-1 Atomic single-statement CTE permanent failure."""
        async with db.begin():
            await db.execute(text("SET LOCAL statement_timeout = '5s'"))
            row = (
                await db.execute(
                    text(
                        """
                        WITH slot_lock AS (
                            SELECT task_type, active_slots
                            FROM system_task_concurrency_slots
                            WHERE task_type = :task_type
                            FOR UPDATE
                        ),
                        task_transition AS (
                            UPDATE system_tasks
                            SET status = 'FAILED'::task_status_enum,
                                locked_by_worker = NULL,
                                locked_until = NULL,
                                finished_at = clock_timestamp(),
                                last_error = :err,
                                updated_at = clock_timestamp()
                            WHERE id = :task_id
                              AND lease_generation = :gen
                              AND status = 'PROCESSING'
                            RETURNING task_type
                        )
                        UPDATE system_task_concurrency_slots s
                        SET active_slots = s.active_slots - 1,
                            updated_at = clock_timestamp()
                        FROM task_transition t
                        WHERE s.task_type = t.task_type
                          AND s.active_slots > 0
                        RETURNING s.active_slots
                        """
                    ),
                    {"task_type": task_type, "task_id": task_id, "gen": lease_generation, "err": error_msg},
                )
            ).first()
            if not row:
                raise FencedOutError(f"Task {task_id} failure update rejected (fenced out)")
            return int(row.active_slots)

    @staticmethod
    async def graceful_shutdown_release(
        db: AsyncSession,
        *,
        task_id: UUID,
        task_type: str,
        lease_generation: int,
    ) -> bool:
        """P0-1 Atomic single-statement CTE release on worker shutdown."""
        async with db.begin():
            await db.execute(text("SET LOCAL statement_timeout = '5s'"))
            row = (
                await db.execute(
                    text(
                        """
                        WITH slot_lock AS (
                            SELECT task_type, active_slots
                            FROM system_task_concurrency_slots
                            WHERE task_type = :task_type
                            FOR UPDATE
                        ),
                        task_transition AS (
                            UPDATE system_tasks
                            SET status = 'PENDING'::task_status_enum,
                                locked_by_worker = NULL,
                                locked_until = NULL,
                                lease_generation = lease_generation + 1,
                                last_error = 'Worker gracefully shutting down; re-queued to PENDING',
                                updated_at = clock_timestamp()
                            WHERE id = :task_id
                              AND lease_generation = :gen
                              AND status = 'PROCESSING'
                            RETURNING task_type
                        )
                        UPDATE system_task_concurrency_slots s
                        SET active_slots = s.active_slots - 1,
                            updated_at = clock_timestamp()
                        FROM task_transition t
                        WHERE s.task_type = t.task_type
                          AND s.active_slots > 0
                        RETURNING s.active_slots
                        """
                    ),
                    {"task_type": task_type, "task_id": task_id, "gen": lease_generation},
                )
            ).first()
            return row is not None

    @staticmethod
    async def cancel_task(db: AsyncSession, *, task_id: UUID, task_type: str) -> str | None:
        """
        P0-2 State-Differentiating Admin Cancellation:
          - PENDING -> CANCELLED: 0 slot decrement
          - PROCESSING -> CANCELLED: -1 slot decrement
          - Terminal -> No-op (returns None)
        """
        async with db.begin():
            await db.execute(text("SET LOCAL statement_timeout = '5s'"))
            row = (
                await db.execute(
                    text(
                        """
                        WITH slot_lock AS (
                            SELECT task_type, active_slots
                            FROM system_task_concurrency_slots
                            WHERE task_type = :task_type
                            FOR UPDATE
                        ),
                        target_task AS (
                            SELECT id, status, task_type
                            FROM system_tasks
                            WHERE id = :task_id
                              AND status IN ('PENDING', 'PROCESSING')
                            FOR UPDATE
                        ),
                        update_task AS (
                            UPDATE system_tasks t
                            SET status = 'CANCELLED'::task_status_enum,
                                locked_by_worker = NULL,
                                locked_until = NULL,
                                finished_at = clock_timestamp(),
                                last_error = 'Cancelled by administrator',
                                updated_at = clock_timestamp()
                            FROM target_task tt
                            WHERE t.id = tt.id
                            RETURNING tt.status::text AS previous_status, t.task_type
                        ),
                        slot_release AS (
                            UPDATE system_task_concurrency_slots s
                            SET active_slots = s.active_slots - 1,
                                updated_at = clock_timestamp()
                            FROM update_task u
                            WHERE s.task_type = u.task_type
                              AND u.previous_status = 'PROCESSING'
                              AND s.active_slots > 0
                            RETURNING s.active_slots
                        )
                        SELECT u.previous_status
                        FROM update_task u
                        LEFT JOIN slot_release sr ON TRUE
                        """
                    ),
                    {"task_type": task_type, "task_id": task_id},
                )
            ).first()
            return row.previous_status if row else None


TaskHandler = Callable[[ClaimedTask], Coroutine[Any, Any, dict[str, Any]]]


class TaskRunner:
    """In-process embedded asyncio task runner executed by each Uvicorn worker."""

    def __init__(self) -> None:
        self.worker_id = f"{socket.gethostname()}-{uuid.uuid4().hex[:8]}"
        self.handlers: dict[str, TaskHandler] = {}
        self._stop_event = asyncio.Event()
        self._tasks: list[asyncio.Task[Any]] = []
        self._active_claim: ClaimedTask | None = None

    def register_handler(self, task_type: str, handler: TaskHandler) -> None:
        self.handlers[task_type] = handler

    async def start(self) -> None:
        settings = get_settings()
        async with get_session_factory()() as db:
            await DurableTaskEngine.startup_reconciliation(db)
        self._tasks = [
            asyncio.create_task(self._poll_loop(settings.TASK_POLL_INTERVAL_SECONDS)),
            asyncio.create_task(self._reconcile_loop(settings.TASK_RECONCILE_INTERVAL_SECONDS)),
        ]
        logger.info("TaskRunner started (worker_id=%s)", self.worker_id)

    async def stop(self) -> None:
        self._stop_event.set()
        for t in self._tasks:
            t.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        if self._active_claim:
            try:
                async with get_session_factory()() as db:
                    await DurableTaskEngine.graceful_shutdown_release(
                        db,
                        task_id=self._active_claim.id,
                        task_type=self._active_claim.task_type,
                        lease_generation=self._active_claim.lease_generation,
                    )
            except Exception:
                logger.exception("Error releasing active task during graceful shutdown")
        logger.info("TaskRunner stopped (worker_id=%s)", self.worker_id)

    async def _reconcile_loop(self, interval_seconds: float) -> None:
        while not self._stop_event.is_set():
            try:
                await asyncio.sleep(interval_seconds)
                async with get_session_factory()() as db:
                    await DurableTaskEngine.periodic_reconciliation(db)
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("Periodic reconciliation error")

    async def _poll_loop(self, interval_seconds: float) -> None:
        settings = get_settings()
        while not self._stop_event.is_set():
            processed_any = False
            for task_type, handler in self.handlers.items():
                if self._stop_event.is_set():
                    break
                async with get_session_factory()() as db:
                    claimed = await DurableTaskEngine.claim_next_task(
                        db,
                        task_type=task_type,
                        worker_id=self.worker_id,
                        lease_minutes=settings.TASK_LEASE_MINUTES,
                    )
                    if not claimed:
                        claimed = await DurableTaskEngine.reclaim_expired_task(
                            db,
                            task_type=task_type,
                            worker_id=self.worker_id,
                            lease_minutes=settings.TASK_LEASE_MINUTES,
                        )
                if claimed:
                    processed_any = True
                    await self._execute_with_heartbeat(claimed, handler)
            if not processed_any:
                try:
                    await asyncio.wait_for(self._stop_event.wait(), timeout=interval_seconds)
                except asyncio.TimeoutError:
                    pass

    async def _execute_with_heartbeat(self, claimed: ClaimedTask, handler: TaskHandler) -> None:
        settings = get_settings()
        self._active_claim = claimed
        hb_stop = asyncio.Event()

        async def _heartbeat() -> None:
            while not hb_stop.is_set():
                try:
                    await asyncio.sleep(settings.TASK_HEARTBEAT_INTERVAL_SECONDS)
                    async with get_session_factory()() as db:
                        alive = await DurableTaskEngine.heartbeat_task(
                            db,
                            task_id=claimed.id,
                            lease_generation=claimed.lease_generation,
                            lease_minutes=settings.TASK_LEASE_MINUTES,
                        )
                    if not alive:
                        logger.warning("Heartbeat fenced out for task %s (gen=%s)", claimed.id, claimed.lease_generation)
                        hb_stop.set()
                except asyncio.CancelledError:
                    break
                except Exception:
                    logger.exception("Heartbeat failure for task %s", claimed.id)

        hb_task = asyncio.create_task(_heartbeat())
        try:
            result = await handler(claimed)
            async with get_session_factory()() as db:
                await DurableTaskEngine.complete_task(
                    db,
                    task_id=claimed.id,
                    task_type=claimed.task_type,
                    lease_generation=claimed.lease_generation,
                    result_data=result,
                )
        except FencedOutError:
            logger.warning("Task %s fenced out before completion", claimed.id)
        except Exception as exc:
            err_msg = f"{type(exc).__name__}: {exc}"
            async with get_session_factory()() as db:
                if claimed.retry_count + 1 >= claimed.max_attempts:
                    await DurableTaskEngine.fail_permanently(
                        db,
                        task_id=claimed.id,
                        task_type=claimed.task_type,
                        lease_generation=claimed.lease_generation,
                        error_msg=err_msg,
                    )
                else:
                    base = claimed.backoff_base_seconds * (2 ** claimed.retry_count)
                    jitter = random.randint(0, max(1, base // 4))
                    await DurableTaskEngine.schedule_retry(
                        db,
                        task_id=claimed.id,
                        task_type=claimed.task_type,
                        lease_generation=claimed.lease_generation,
                        backoff_seconds=base + jitter,
                        error_msg=err_msg,
                    )
        finally:
            hb_stop.set()
            hb_task.cancel()
            await asyncio.gather(hb_task, return_exceptions=True)
            self._active_claim = None
