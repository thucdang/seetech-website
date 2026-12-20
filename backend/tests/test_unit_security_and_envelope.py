import inspect
import sys
import unittest
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import Settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    hash_token,
    validate_password_policy,
    verify_password,
)
from app.main import app
from app.services.task_engine import DurableTaskEngine


class TestSecurityAndFoundation(unittest.TestCase):
    def test_password_policy_and_bcrypt_hashing(self):
        with self.assertRaises(ValueError):
            validate_password_policy("short")
        with self.assertRaises(ValueError):
            validate_password_policy("alllowercase123!")
        with self.assertRaises(ValueError):
            validate_password_policy("NoSpecialChar1234")

        valid_pw = "Seetech@2026Broadcast!"
        validate_password_policy(valid_pw)
        hashed = hash_password(valid_pw)
        self.assertTrue(hashed.startswith("$2b$12$") or hashed.startswith("$2a$12$") or hashed.startswith("$2"))
        self.assertTrue(verify_password(valid_pw, hashed))
        self.assertFalse(verify_password("WrongPassword!123", hashed))

    def test_jwt_access_token_roundtrip_and_expiry(self):
        uid = uuid4()
        token = create_access_token(
            user_id=uid,
            email="admin@seetech.com.vn",
            token_version=3,
            roles=["SUPER_ADMIN"],
            permissions=["catalog:edit", "rfq:manage"],
        )
        payload = decode_access_token(token)
        self.assertEqual(payload["sub"], str(uid))
        self.assertEqual(payload["ver"], 3)
        self.assertIn("SUPER_ADMIN", payload["roles"])

        expired = create_access_token(
            user_id=uid,
            email="admin@seetech.com.vn",
            token_version=3,
            roles=[],
            permissions=[],
            expires_delta=timedelta(seconds=-5),
        )
        with self.assertRaises(Exception):
            decode_access_token(expired)

    def test_refresh_token_digest_deterministic(self):
        raw, digest = generate_refresh_token()
        self.assertGreater(len(raw), 32)
        self.assertEqual(digest, hash_token(raw))
        self.assertEqual(len(digest), 64)

    def test_production_config_rejects_dev_defaults(self):
        s = Settings(_env_file=None, ENVIRONMENT="production")
        with self.assertRaises(RuntimeError):
            s.validate_production_safety()

        s_safe = Settings(
            ENVIRONMENT="production",
            DATABASE_URL="postgresql+asyncpg://u:StrongProdPass!99887766@postgres:5432/seetech_db",
            JWT_SECRET_KEY="a" * 64,
        )
        s_safe.validate_production_safety()

    def test_health_liveness_envelope(self):
        with TestClient(app) as client:
            resp = client.get("/api/v1/health/liveness")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["success"])
        self.assertEqual(body["data"]["status"], "UP")
        self.assertIn("timestamp", body["meta"])

    def test_task_engine_static_lock_order_and_cte_guards(self):
        """Static SQL verification of v2.4.1 lock order & zero GREATEST masking."""
        for method_name in ("complete_task", "schedule_retry", "fail_permanently", "graceful_shutdown_release"):
            src = inspect.getsource(getattr(DurableTaskEngine, method_name))
            self.assertNotIn("GREATEST(0", src)
            self.assertIn("FROM system_task_concurrency_slots", src)
            self.assertIn("FROM task_transition t", src)
            slot_pos = src.find("FROM system_task_concurrency_slots")
            task_pos = src.find("UPDATE system_tasks")
            self.assertGreater(task_pos, slot_pos, f"{method_name} must lock slot BEFORE task")

        cancel_src = inspect.getsource(DurableTaskEngine.cancel_task)
        self.assertIn("u.previous_status = 'PROCESSING'", cancel_src)

        startup_src = inspect.getsource(DurableTaskEngine.startup_reconciliation)
        self.assertIn("pg_try_advisory_xact_lock", startup_src)


if __name__ == "__main__":
    unittest.main()
