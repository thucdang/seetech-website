import inspect
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import get_db
from app.main import app
from app.models.rfq import RfqStatus
from app.services.rfq_service import (
    OutboxDispatcher,
    export_rfqs_to_excel_bytes,
    manual_resend_outbox,
    render_rfq_customer_email,
)


class TestPhase3And5RfqOutbox(unittest.TestCase):
    def test_honeypot_silently_discards_without_touching_db(self):
        async def _dummy_db():
            yield None

        app.dependency_overrides[get_db] = _dummy_db
        try:
            with TestClient(app) as client:
                resp = client.post(
                    "/api/v1/public/rfq",
                    json={
                        "company_name": "Spam Co",
                        "contact_person": "Bot",
                        "email": "bot@example.com",
                        "phone": "0900000000",
                        "website_hp": "https://spam.example.com",
                        "items": [{"product_name": "Test Switcher", "model": "VS10", "quantity": 1}],
                    },
                )
        finally:
            app.dependency_overrides.clear()
        self.assertEqual(resp.status_code, 201)
        body = resp.json()
        self.assertTrue(body["success"])
        self.assertEqual(body["data"]["rfq_number"], "RFQ-RECEIVED")

    def test_rfq_routes_registered_and_admin_protected(self):
        paths = set(app.openapi()["paths"].keys())
        self.assertIn("/api/v1/public/rfq", paths)
        self.assertIn("/api/v1/admin/rfqs", paths)
        self.assertIn("/api/v1/admin/rfqs/export-excel", paths)
        self.assertIn("/api/v1/admin/rfqs/{rfq_id}/notifications/{notification_id}/retry", paths)

        with TestClient(app) as client:
            resp = client.get("/api/v1/admin/rfqs")
            self.assertEqual(resp.status_code, 401)

    def test_email_rendering_escapes_html_xss(self):
        html_out = render_rfq_customer_email(
            "RFQ-202612-0001",
            "<script>alert(1)</script>",
            "THP & Partners",
            [{"product_name": "<b>Switcher</b>", "model": "VS10", "quantity": 2}],
        )
        self.assertNotIn("<script>", html_out)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html_out)
        self.assertIn("RFQ-202612-0001", html_out)

    def test_excel_export_generates_valid_xlsx_bytes(self):
        fake_rfq = SimpleNamespace(
            rfq_number="RFQ-202612-0001",
            status=RfqStatus.NEW,
            company_name="Đài Truyền Hình Test",
            contact_person="Nguyễn Văn A",
            email="a@test.vn",
            phone="0937668993",
            items=[SimpleNamespace(model="VS10", quantity=2)],
            created_at=None,
            customer_notes="Cần gấp",
        )
        data = export_rfqs_to_excel_bytes([fake_rfq])  # type: ignore[list-item]
        # XLSX files start with PK zip magic bytes
        self.assertTrue(data.startswith(b"PK\x03\x04"))

    def test_outbox_fencing_and_manual_resend_static_guards(self):
        claim_src = inspect.getsource(OutboxDispatcher.claim_next_outbox)
        self.assertIn("FOR UPDATE SKIP LOCKED", claim_src)
        self.assertIn("lease_generation = o.lease_generation + 1", claim_src)

        sent_src = inspect.getsource(OutboxDispatcher.mark_sent)
        self.assertIn("lease_generation = :gen", sent_src)

        resend_src = inspect.getsource(manual_resend_outbox)
        self.assertIn("UPDATE outbox_notifications", resend_src)
        self.assertNotIn("INSERT INTO outbox_notifications", resend_src)


if __name__ == "__main__":
    unittest.main()
