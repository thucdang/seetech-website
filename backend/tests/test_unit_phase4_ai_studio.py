import unittest
import uuid
from unittest.mock import AsyncMock, patch

from app.services.ai_studio_service import (
    InvalidPdfError,
    extract_specs_heuristic,
    inspect_pdf_bytes,
    merge_specs_with_conflict_detection,
    parse_page_range,
    run_ai_task_handler,
)
from app.services.task_engine import ClaimedTask


class TestPhase4AiStudio(unittest.IsolatedAsyncioTestCase):
    def test_invalid_magic_and_encrypted_pdf_rejected(self):
        with self.assertRaises(InvalidPdfError) as ctx_magic:
            inspect_pdf_bytes(b"NOT_A_PDF_FILE")
        self.assertEqual(ctx_magic.exception.code, "INVALID_PDF_FORMAT")

        encrypted_stub = b"%PDF-1.7\n1 0 obj\n<< /Encrypt 2 0 R >>\nendobj\n"
        with self.assertRaises(InvalidPdfError) as ctx_enc:
            inspect_pdf_bytes(encrypted_stub)
        self.assertEqual(ctx_enc.exception.code, "INVALID_PDF_FORMAT")

    def test_exceeds_500_pages_rejected(self):
        pages = b"\n".join(b"/Type /Page" for _ in range(505))
        big_pdf = b"%PDF-1.7\n" + pages
        with self.assertRaises(InvalidPdfError) as ctx:
            inspect_pdf_bytes(big_pdf)
        self.assertEqual(ctx.exception.code, "INVALID_PDF_FORMAT")

    def test_parse_page_range_variants(self):
        self.assertEqual(parse_page_range("35-38", 100), [35, 36, 37, 38])
        self.assertEqual(parse_page_range("1, 5-6, 999", 10), [1, 5, 6])
        self.assertEqual(parse_page_range("all", 4), [1, 2, 3, 4])
        self.assertEqual(parse_page_range(None, 50, recommended_pages=[12, 14], auto_detect=True), [12, 14])

    def test_conflict_detection_across_sources(self):
        src_a = extract_specs_heuristic("Power Consumption: 120W\nWeight: 3.5 kg", page_number=4)
        src_b = extract_specs_heuristic("Power Consumption: 150W\nVideo Output: 12G-SDI BNC", page_number=9)
        merged = merge_specs_with_conflict_detection(src_a, src_b)
        by_key = {row["spec_key"]: row for row in merged}

        self.assertEqual(by_key["Weight"]["verification_status"], "REQUIRES_VERIFICATION")
        self.assertFalse(by_key["Weight"]["conflict_detected"])
        self.assertTrue(by_key["Power Consumption"]["conflict_detected"])
        self.assertEqual(by_key["Power Consumption"]["verification_status"], "CONFLICT_DETECTED")
        self.assertEqual(len(by_key["Power Consumption"]["sources"]), 2)

    async def test_chunked_checkpoint_resume_skips_completed_pages(self):
        pages = [
            {"page": 1, "text": "Model: VS-10\nVideo Input: 12G-SDI", "score": 8},
            {"page": 2, "text": "Audio Input: XLR", "score": 6},
            {"page": 3, "text": "Power Consumption: 45W\nDimensions: 220 x 140 mm", "score": 8},
        ]
        claimed = ClaimedTask(
            id=uuid.uuid4(),
            task_type="PDF_CHUNK_EXTRACTION",
            payload={"chunk_size": 2, "brand_hint": "Lumantek"},
            attempts=2,
            retry_count=1,
            max_attempts=3,
            backoff_base_seconds=30,
            checkpoint_data={
                "processed_pages": [1, 2],
                "extracted_specs": extract_specs_heuristic("Video Input: 12G-SDI", page_number=1),
                "extraction_mode": "HEURISTIC_LOCAL_FALLBACK",
            },
            lease_generation=2,
        )

        checkpoint_calls = []

        async def _fake_checkpoint(_db, **kwargs):
            checkpoint_calls.append(kwargs)

        class _DummySessionCtx:
            async def __aenter__(self):
                return object()

            async def __aexit__(self, *args):
                return False

        with (
            patch("app.services.ai_studio_service._load_source_pages", AsyncMock(return_value=(pages, None))),
            patch("app.services.ai_studio_service.DurableTaskEngine.checkpoint_task", side_effect=_fake_checkpoint),
            patch("app.services.ai_studio_service.get_session_factory", return_value=lambda: _DummySessionCtx()),
        ):
            result = await run_ai_task_handler(claimed)

        self.assertTrue(result["enforce_draft_only"])
        self.assertEqual(result["default_spec_status"], "REQUIRES_VERIFICATION")
        self.assertEqual(result["processed_pages"], [1, 2, 3])
        self.assertEqual(len(checkpoint_calls), 1)
        self.assertEqual(checkpoint_calls[0]["lease_generation"], 2)
        keys = {s["spec_key"] for s in result["extracted_specs"]}
        self.assertIn("Video Input", keys)
        self.assertIn("Power Consumption", keys)


if __name__ == "__main__":
    unittest.main()
