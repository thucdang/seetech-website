"""
Phase 1 Gate 0 PostgreSQL 16 Concurrency, Fencing, and Cancellation Test Suite.
Requires a live PostgreSQL 16 instance (executed inside Docker Compose with RUN_PG_TESTS=1).
Implements TASK-001 through TASK-010 and RECON-001/002 from PHASE_0_V2_4_1_TEST_MATRIX.md.
"""

import asyncio
import os
import unittest
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.services.catalog_service import update_product_categories_ordered
from app.services.rfq_service import OutboxDispatcher, manual_resend_outbox, submit_rfq_atomic
from app.services.task_engine import DurableTaskEngine, FencedOutError

RUN_PG_TESTS = os.getenv("RUN_PG_TESTS") == "1"
PG_TEST_URL = (
    os.getenv("PG_TEST_DATABASE_URL")
    or os.getenv("DATABASE_URL")
    or get_settings().DATABASE_URL
)


@unittest.skipUnless(RUN_PG_TESTS, "Requires live PostgreSQL 16 instance (set RUN_PG_TESTS=1)")
class TestGate0PostgresTaskConcurrency(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = create_async_engine(PG_TEST_URL, pool_size=10, max_overflow=5)
        self.session_factory = async_sessionmaker(self.engine, class_=AsyncSession, expire_on_commit=False)
        async with self.session_factory() as db:
            async with db.begin():
                await db.execute(text("DELETE FROM system_tasks WHERE task_type = 'TEST_GATE0'"))
                await db.execute(
                    text(
                        """
                        INSERT INTO system_task_concurrency_slots (task_type, max_concurrent_slots, active_slots)
                        VALUES ('TEST_GATE0', 2, 0)
                        ON CONFLICT (task_type) DO UPDATE
                        SET max_concurrent_slots = 2, active_slots = 0
                        """
                    )
                )

    async def asyncTearDown(self) -> None:
        async with self.session_factory() as db:
            async with db.begin():
                await db.execute(text("DELETE FROM system_tasks WHERE task_type = 'TEST_GATE0'"))
                await db.execute(text("DELETE FROM system_task_concurrency_slots WHERE task_type = 'TEST_GATE0'"))
        await self.engine.dispose()

    async def _insert_pending_task(self) -> str:
        tid = str(uuid4())
        async with self.session_factory() as db:
            async with db.begin():
                await db.execute(
                    text(
                        """
                        INSERT INTO system_tasks (id, task_type, payload, status)
                        VALUES (:tid, 'TEST_GATE0', '{"test": true}'::jsonb, 'PENDING')
                        """
                    ),
                    {"tid": tid},
                )
        return tid

    async def _get_active_slots(self) -> int:
        async with self.session_factory() as db:
            val = (
                await db.execute(
                    text("SELECT active_slots FROM system_task_concurrency_slots WHERE task_type = 'TEST_GATE0'")
                )
            ).scalar_one()
            return int(val)

    async def test_task_004_005_006_fencing_and_stale_exit_zero_decrement(self):
        tid = await self._insert_pending_task()
        async with self.session_factory() as db:
            claimed = await DurableTaskEngine.claim_next_task(db, task_type="TEST_GATE0", worker_id="worker-a")
        self.assertIsNotNone(claimed)
        self.assertEqual(claimed.lease_generation, 1)
        self.assertEqual(await self._get_active_slots(), 1)

        # Force lease expiration and reclaim by Worker B (must NOT increment active_slots)
        async with self.session_factory() as db:
            async with db.begin():
                await db.execute(
                    text("UPDATE system_tasks SET locked_until = clock_timestamp() - INTERVAL '1 minute' WHERE id = :id"),
                    {"id": tid},
                )
        async with self.session_factory() as db:
            reclaimed = await DurableTaskEngine.reclaim_expired_task(db, task_type="TEST_GATE0", worker_id="worker-b")
        self.assertIsNotNone(reclaimed)
        self.assertEqual(reclaimed.lease_generation, 2)
        self.assertEqual(await self._get_active_slots(), 1)

        # Stale Worker A tries completion, retry, and permanent failure -> ALL must be rejected with zero slot change
        async with self.session_factory() as db:
            with self.assertRaises(FencedOutError):
                await DurableTaskEngine.complete_task(
                    db, task_id=claimed.id, task_type="TEST_GATE0", lease_generation=1, result_data={}
                )
        self.assertEqual(await self._get_active_slots(), 1)

        async with self.session_factory() as db:
            with self.assertRaises(FencedOutError):
                await DurableTaskEngine.schedule_retry(
                    db, task_id=claimed.id, task_type="TEST_GATE0", lease_generation=1, backoff_seconds=10, error_msg="stale"
                )
        self.assertEqual(await self._get_active_slots(), 1)

        async with self.session_factory() as db:
            with self.assertRaises(FencedOutError):
                await DurableTaskEngine.fail_permanently(
                    db, task_id=claimed.id, task_type="TEST_GATE0", lease_generation=1, error_msg="stale"
                )
        self.assertEqual(await self._get_active_slots(), 1)

        # Valid Worker B completes cleanly -> active_slots becomes 0
        async with self.session_factory() as db:
            remaining = await DurableTaskEngine.complete_task(
                db, task_id=reclaimed.id, task_type="TEST_GATE0", lease_generation=2, result_data={"ok": True}
            )
        self.assertEqual(remaining, 0)

    async def test_task_007_008_009_admin_cancellation_and_concurrent_completion(self):
        t_pending = await self._insert_pending_task()
        t_proc = await self._insert_pending_task()

        # Claim only t_pending first? Ordered by scheduled_at, so t_pending gets claimed; cancel t_proc while PENDING
        async with self.session_factory() as db:
            c1 = await DurableTaskEngine.claim_next_task(db, task_type="TEST_GATE0", worker_id="worker-a")
        self.assertEqual(await self._get_active_slots(), 1)

        other_id = t_proc if str(c1.id) == t_pending else t_pending
        async with self.session_factory() as db:
            prev = await DurableTaskEngine.cancel_task(db, task_id=other_id, task_type="TEST_GATE0")
        self.assertEqual(prev, "PENDING")
        # TASK-007: Cancelling PENDING task MUST NOT decrement active_slots
        self.assertEqual(await self._get_active_slots(), 1)

        # TASK-009: Concurrent Admin Cancellation vs Worker Completion on c1
        async def do_cancel():
            async with self.session_factory() as db:
                return await DurableTaskEngine.cancel_task(db, task_id=c1.id, task_type="TEST_GATE0")

        async def do_complete():
            async with self.session_factory() as db:
                try:
                    await DurableTaskEngine.complete_task(
                        db, task_id=c1.id, task_type="TEST_GATE0", lease_generation=c1.lease_generation, result_data={}
                    )
                    return "COMPLETED"
                except FencedOutError:
                    return "FENCED"

        res_cancel, res_complete = await asyncio.gather(do_cancel(), do_complete())
        self.assertIn((res_cancel, res_complete), [("PROCESSING", "FENCED"), (None, "COMPLETED")])
        self.assertEqual(await self._get_active_slots(), 0)

    async def test_task_010_four_worker_startup_advisory_lock(self):
        async def boot_worker():
            async with self.session_factory() as db:
                return await DurableTaskEngine.startup_reconciliation(db)

        results = await asyncio.gather(boot_worker(), boot_worker(), boot_worker(), boot_worker())
        self.assertEqual(sum(1 for r in results if r), 1)
        self.assertEqual(sum(1 for r in results if not r), 3)


@unittest.skipUnless(RUN_PG_TESTS, "Requires live PostgreSQL 16 instance (set RUN_PG_TESTS=1)")
class TestGate0CategoryIntegrity(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = create_async_engine(PG_TEST_URL, pool_size=5, max_overflow=5)
        self.session_factory = async_sessionmaker(self.engine, class_=AsyncSession, expire_on_commit=False)
        self.brand_id = str(uuid4())
        self.cat1_id = str(uuid4())
        self.cat2_id = str(uuid4())
        self.cat3_id = str(uuid4())
        self.prod_id = str(uuid4())

        async with self.session_factory() as db:
            async with db.begin():
                await db.execute(text("INSERT INTO brands (id) VALUES (:id)"), {"id": self.brand_id})
                for cid in (self.cat1_id, self.cat2_id, self.cat3_id):
                    await db.execute(text("INSERT INTO categories (id) VALUES (:id)"), {"id": cid})
                await db.execute(
                    text(
                        """
                        INSERT INTO products (id, brand_id, primary_category_id, model)
                        VALUES (:pid, :bid, :cid, 'TEST-MODEL')
                        """
                    ),
                    {"pid": self.prod_id, "bid": self.brand_id, "cid": self.cat1_id},
                )

    async def asyncTearDown(self) -> None:
        async with self.session_factory() as db:
            async with db.begin():
                await db.execute(text("DELETE FROM products WHERE id = :pid"), {"pid": self.prod_id})
                for cid in (self.cat1_id, self.cat2_id, self.cat3_id):
                    await db.execute(text("DELETE FROM categories WHERE id = :id"), {"id": cid})
                await db.execute(text("DELETE FROM brands WHERE id = :id"), {"id": self.brand_id})
        await self.engine.dispose()

    async def test_cat_001_002_003_005_bidirectional_triggers_and_ordered_swap(self):
        # CAT-001: Inserting secondary equal to primary MUST raise IntegrityError (check_violation)
        with self.assertRaises(IntegrityError):
            async with self.session_factory() as db:
                async with db.begin():
                    await db.execute(
                        text("INSERT INTO product_categories (product_id, category_id) VALUES (:pid, :cid)"),
                        {"pid": self.prod_id, "cid": self.cat1_id},
                    )

        # Insert valid secondary cat2
        async with self.session_factory() as db:
            async with db.begin():
                await db.execute(
                    text("INSERT INTO product_categories (product_id, category_id) VALUES (:pid, :cid)"),
                    {"pid": self.prod_id, "cid": self.cat2_id},
                )

        # CAT-002: Direct SQL changing primary to cat2 (existing secondary) MUST raise IntegrityError
        with self.assertRaises(IntegrityError):
            async with self.session_factory() as db:
                async with db.begin():
                    await db.execute(
                        text("UPDATE products SET primary_category_id = :cid WHERE id = :pid"),
                        {"pid": self.prod_id, "cid": self.cat2_id},
                    )

        # CAT-003: Ordered service mutation atomically swaps primary to cat2 and secondaries to [cat1, cat3]
        async with self.session_factory() as db:
            await update_product_categories_ordered(
                db,
                product_id=uuid4() if False else self._as_uuid(self.prod_id),
                new_primary_id=self._as_uuid(self.cat2_id),
                new_secondary_ids=[self._as_uuid(self.cat1_id), self._as_uuid(self.cat3_id)],
            )

        # CAT-005: Deleting referenced primary category MUST fail due to ON DELETE RESTRICT
        with self.assertRaises(IntegrityError):
            async with self.session_factory() as db:
                async with db.begin():
                    await db.execute(text("DELETE FROM categories WHERE id = :cid"), {"cid": self.cat2_id})

    @staticmethod
    def _as_uuid(val: str):
        from uuid import UUID
        return UUID(val)


@unittest.skipUnless(RUN_PG_TESTS, "Requires live PostgreSQL 16 instance (set RUN_PG_TESTS=1)")
class TestGate0TransactionalOutbox(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = create_async_engine(PG_TEST_URL, pool_size=5, max_overflow=5)
        self.session_factory = async_sessionmaker(self.engine, class_=AsyncSession, expire_on_commit=False)

    async def asyncTearDown(self) -> None:
        async with self.session_factory() as db:
            async with db.begin():
                await db.execute(text("DELETE FROM rfqs WHERE email = 'gate0-rfq@test.vn'"))
        await self.engine.dispose()

    async def test_out_001_003_atomic_rfq_and_non_duplicating_resend(self):
        async with self.session_factory() as db:
            rfq, dedup = await submit_rfq_atomic(
                db,
                company_name="Gate0 Broadcast",
                contact_person="Nguyen Van A",
                email="gate0-rfq@test.vn",
                phone="0937668993",
                country="Vietnam",
                address="84 Huynh Van Banh",
                customer_notes="SMTP down test",
                items=[{"product_name": "EZ-PRO VS10", "model": "VS10", "quantity": 2}],
                source_ip="127.0.0.1",
                user_agent="Gate0Test",
            )
        self.assertFalse(dedup)

        async with self.session_factory() as db:
            claimed = await OutboxDispatcher.claim_next_outbox(db, "worker-outbox-1")
            self.assertIsNotNone(claimed)
            await OutboxDispatcher.schedule_retry_or_fail(db, claimed["id"], claimed["lease_generation"], "SMTP timeout", 0)

        # Manual resend updates existing row in-place; total outbox rows for this RFQ must stay exactly 2
        async with self.session_factory() as db:
            await db.execute(
                text("UPDATE outbox_notifications SET status = 'FAILED' WHERE id = :oid"),
                {"oid": claimed["id"]},
            )
            await db.commit()
        async with self.session_factory() as db:
            resent = await manual_resend_outbox(db, notification_id=claimed["id"])
        self.assertIsNotNone(resent)
        self.assertEqual(resent.attempts, 0)
        async with self.session_factory() as db:
            cnt = (
                await db.execute(
                    text("SELECT COUNT(*) FROM outbox_notifications WHERE rfq_id = :rid"),
                    {"rid": rfq.id},
                )
            ).scalar_one()
        self.assertEqual(int(cnt), 2)
