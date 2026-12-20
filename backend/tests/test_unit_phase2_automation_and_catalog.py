import asyncio
import sys
import unittest
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import app
from app.models import AiTaskResult, Banner, OutboxNotification, Rfq
from app.services.automation_service import load_legacy_dataset, slugify
from app.services.catalog_service import ValidationException, update_product_categories_ordered


class TestPhase2CatalogAndAutomation(unittest.TestCase):
    def test_normalized_legacy_seed_integrity_and_exclusivity(self):
        ds = load_legacy_dataset()
        self.assertEqual(len(ds.products), 64)
        self.assertEqual(len(ds.categories), 18)
        self.assertEqual(len(ds.brands), 13)
        self.assertEqual(len(ds.articles), 7)
        self.assertEqual(len(ds.static_pages), 11)
        self.assertEqual(len(ds.banners), 3)
        self.assertEqual(len(ds.redirects), 110)

        cat_slugs = {c["slug"] for c in ds.categories}
        brand_slugs = {b["slug"] for b in ds.brands}
        for p in ds.products:
            self.assertIn(p["brand_slug"], brand_slugs)
            self.assertIn(p["primary_category_slug"], cat_slugs)
            self.assertNotIn(p["primary_category_slug"], p["secondary_category_slugs"])
        self.assertIsNotNone(Rfq.__tablename__)
        self.assertIsNotNone(OutboxNotification.__tablename__)
        self.assertIsNotNone(AiTaskResult.__tablename__)
        self.assertIsNotNone(Banner.__tablename__)

    def test_vietnamese_slugify(self):
        self.assertEqual(slugify("Thiết Bị Lưu Trữ 4K"), "thiet-bi-luu-tru-4k")
        self.assertEqual(slugify("Chân Máy Ảnh Đảo Ngược"), "chan-may-anh-dao-nguoc")

    def test_ordered_category_update_rejects_primary_in_secondary(self):
        same_id = uuid4()

        async def _call():
            await update_product_categories_ordered(
                None,  # type: ignore[arg-type]
                product_id=uuid4(),
                new_primary_id=same_id,
                new_secondary_ids=[same_id],
            )

        with self.assertRaises(ValidationException):
            asyncio.run(_call())

    def test_admin_automation_routes_registered_and_auth_protected(self):
        route_paths = set(app.openapi()["paths"].keys())
        self.assertIn("/api/v1/public/catalog/products", route_paths)
        self.assertIn("/api/v1/public/articles", route_paths)
        self.assertIn("/api/v1/admin/automation/import-legacy", route_paths)
        self.assertIn("/api/v1/admin/automation/ai-product-draft", route_paths)
        self.assertIn("/api/v1/admin/automation/ai-article-draft", route_paths)
        self.assertIn("/api/v1/admin/catalog/meta", route_paths)
        self.assertIn("/api/v1/admin/catalog/products", route_paths)
        self.assertIn("/api/v1/admin/catalog/products/{product_id}", route_paths)
        self.assertIn("/api/v1/admin/catalog/specifications/{spec_id}/resolve", route_paths)

        with TestClient(app) as client:
            resp = client.post("/api/v1/admin/automation/import-legacy", json={"publish_imported": True})
            self.assertEqual(resp.status_code, 401)
            cat_resp = client.get("/api/v1/admin/catalog/products")
            self.assertEqual(cat_resp.status_code, 401)


if __name__ == "__main__":
    unittest.main()
