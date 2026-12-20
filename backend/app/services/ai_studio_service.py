import html
import io
import json
import logging
import re
import uuid
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_session_factory
from app.models.catalog import (
    Brand,
    BrandTranslation,
    Category,
    CategoryTranslation,
    ExtractionMethod,
    MediaFile,
    Product,
    ProductSpecification,
    ProductSpecificationSource,
    ProductStatus,
    ProductTranslation,
    SpecVerificationStatus,
)
from app.models.editorial import Article, ArticleStatus, ArticleTranslation
from app.models.tasks import SystemTask, TaskStatus
from app.services.automation_service import slugify
from app.services.task_engine import ClaimedTask, DurableTaskEngine

logger = logging.getLogger(__name__)

MAX_PDF_BYTES = 100 * 1024 * 1024  # 100MB
MAX_PDF_PAGES = 500
DEFAULT_CHUNK_SIZE = 8

BROADCAST_SPEC_KEYWORDS = (
    "12g-sdi",
    "6g-sdi",
    "3g-sdi",
    "hd-sdi",
    "sdi",
    "ndi",
    "st 2110",
    "smpte",
    "hdmi",
    "bnc",
    "xlr",
    "rs-422",
    "rs-232",
    "genlock",
    "tri-level",
    "resolution",
    "frame rate",
    "bitrate",
    "latency",
    "power",
    "consumption",
    "voltage",
    "weight",
    "dimensions",
    "temperature",
    "humidity",
    "connector",
    "input",
    "output",
    "optical",
    "fiber",
    "impedance",
    "thông số",
    "công suất",
    "trọng lượng",
    "kích thước",
    "độ phân giải",
)


class InvalidPdfError(ValueError):
    """Raised when an uploaded PDF is encrypted, corrupted, or violates constraints."""

    def __init__(self, message: str, code: str = "INVALID_PDF_FORMAT") -> None:
        super().__init__(message)
        self.code = code


def _score_spec_density(text_value: str) -> int:
    low = text_value.lower()
    score = 0
    for kw in BROADCAST_SPEC_KEYWORDS:
        if kw in low:
            score += 2
    # Colon/numeric lines indicate dense tabular specifications
    score += len(re.findall(r"(?m)^[A-Za-z0-9\s/\-\(\)]{3,40}\s*:\s*.+$", text_value))
    return score


def _extract_pdf_pages_pure_fallback(raw_bytes: bytes) -> list[str]:
    """Minimal fallback page splitter when pypdf is not installed in a slim environment."""
    if b"/Encrypt" in raw_bytes:
        raise InvalidPdfError("Encrypted or password-protected PDF is not allowed.")
    page_markers = len(re.findall(rb"/Type\s*/Page\b", raw_bytes))
    decoded = raw_bytes.decode("latin-1", errors="ignore")
    # Extract readable text tokens inside PDF BT..ET or parentheses blocks
    tokens = re.findall(r"\(([^()]{2,200})\)", decoded)
    joined = "\n".join(tokens) if tokens else decoded
    if page_markers <= 1:
        return [joined]
    chunk_len = max(1, len(joined) // page_markers)
    return [joined[i * chunk_len : (i + 1) * chunk_len] for i in range(page_markers)]


def inspect_pdf_bytes(
    raw_bytes: bytes,
    *,
    max_bytes: int = MAX_PDF_BYTES,
    max_pages: int = MAX_PDF_PAGES,
) -> dict[str, Any]:
    """
    Validate magic bytes, encryption state, size, and page count; score pages by broadcast keyword density.
    """
    if not raw_bytes or len(raw_bytes) > max_bytes:
        raise InvalidPdfError(f"PDF size must be between 1 byte and {max_bytes // (1024 * 1024)}MB.")
    if not raw_bytes.lstrip()[:5].startswith(b"%PDF-"):
        raise InvalidPdfError("Uploaded file is not a valid PDF document.")

    pages_text: list[str] = []
    try:
        from pypdf import PdfReader  # type: ignore

        try:
            reader = PdfReader(io.BytesIO(raw_bytes), strict=False)
        except Exception as exc:
            raise InvalidPdfError(f"Corrupted or unreadable PDF: {exc}") from exc

        if reader.is_encrypted:
            raise InvalidPdfError("Password-protected or encrypted PDFs are rejected.")

        if len(reader.pages) > max_pages:
            raise InvalidPdfError(f"PDF page count ({len(reader.pages)}) exceeds maximum of {max_pages} pages.")

        for page in reader.pages:
            try:
                pages_text.append(page.extract_text() or "")
            except Exception:
                pages_text.append("")
    except ImportError:
        pages_text = _extract_pdf_pages_pure_fallback(raw_bytes)
        if len(pages_text) > max_pages:
            raise InvalidPdfError(f"PDF page count ({len(pages_text)}) exceeds maximum of {max_pages} pages.")

    scored_pages = []
    recommended = []
    for idx, text_val in enumerate(pages_text, start=1):
        score = _score_spec_density(text_val)
        scored_pages.append({"page": idx, "text": text_val, "score": score})
        if score >= 4:
            recommended.append(idx)

    if not recommended and scored_pages:
        recommended = [p["page"] for p in scored_pages[: min(8, len(scored_pages))]]

    return {
        "page_count": len(scored_pages),
        "pages": scored_pages,
        "recommended_spec_pages": recommended,
    }


def parse_page_range(
    page_range: str | None,
    total_pages: int,
    *,
    recommended_pages: list[int] | None = None,
    auto_detect: bool = True,
) -> list[int]:
    if total_pages <= 0:
        return []
    raw = (page_range or "").strip().lower()
    if not raw:
        if auto_detect and recommended_pages:
            return sorted({p for p in recommended_pages if 1 <= p <= total_pages})
        return list(range(1, min(total_pages, DEFAULT_CHUNK_SIZE) + 1))
    if raw == "all":
        return list(range(1, total_pages + 1))

    selected: set[int] = set()
    for part in raw.split(","):
        token = part.strip()
        if not token:
            continue
        if "-" in token:
            bounds = token.split("-", 1)
            if bounds[0].isdigit() and bounds[1].isdigit():
                start, end = int(bounds[0]), int(bounds[1])
                if start > end:
                    start, end = end, start
                for p in range(max(1, start), min(total_pages, end) + 1):
                    selected.add(p)
        elif token.isdigit():
            p = int(token)
            if 1 <= p <= total_pages:
                selected.add(p)

    return sorted(selected) if selected else list(range(1, min(total_pages, DEFAULT_CHUNK_SIZE) + 1))


def extract_specs_heuristic(
    text_block: str,
    *,
    page_number: int | None = None,
    source_url: str | None = None,
    section_name: str = "Technical Specifications",
) -> list[dict[str, Any]]:
    """
    Deterministic zero-fabrication key-value parser producing grounded excerpts for verification.
    """
    results: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str]] = set()
    for line in text_block.splitlines():
        cleaned = re.sub(r"\s+", " ", line).strip()
        if len(cleaned) < 5 or len(cleaned) > 220:
            continue
        match = re.match(r"^([A-Za-zÀ-ỹ0-9][A-Za-zÀ-ỹ0-9\s/\-\(\)\.]{1,65}?)\s*[:\|]\s*(.+)$", cleaned)
        if not match:
            continue
        key = match.group(1).strip(" :-|")
        val = match.group(2).strip()
        if len(key) < 2 or len(val) < 1 or key.lower().startswith("http"):
            continue
        pair = (key.lower(), val)
        if pair in seen_pairs:
            continue
        seen_pairs.add(pair)
        unit_match = re.search(r"\b(mm|cm|kg|g|W|V|Hz|kHz|MHz|GHz|Gbps|Mbps|ms|dB|°C)\b", val)
        results.append(
            {
                "group_name": section_name,
                "spec_key": key[:150],
                "spec_value": val[:400],
                "unit": unit_match.group(1) if unit_match else None,
                "verification_status": SpecVerificationStatus.REQUIRES_VERIFICATION.value,
                "conflict_detected": False,
                "sources": [
                    {
                        "source_page_number": page_number,
                        "source_url": source_url,
                        "source_section": section_name,
                        "original_source_text": cleaned,
                        "extracted_value": val[:400],
                        "confidence_score": 0.72,
                        "extraction_method": ExtractionMethod.AI_EXTRACTION.value,
                    }
                ],
            }
        )
        if len(results) >= 40:
            break
    return results


def merge_specs_with_conflict_detection(
    existing_specs: list[dict[str, Any]],
    incoming_specs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Merge extracted specifications across batches/sources, flagging CONFLICT_DETECTED on mismatches.
    """
    index_by_key: dict[str, dict[str, Any]] = {}
    ordered: list[dict[str, Any]] = []

    for item in existing_specs:
        copied = {
            **item,
            "sources": list(item.get("sources") or []),
        }
        norm = copied["spec_key"].strip().lower()
        index_by_key[norm] = copied
        ordered.append(copied)

    for item in incoming_specs:
        norm = item["spec_key"].strip().lower()
        if norm not in index_by_key:
            copied = {
                **item,
                "sources": list(item.get("sources") or []),
            }
            index_by_key[norm] = copied
            ordered.append(copied)
            continue

        cur = index_by_key[norm]
        cur["sources"].extend(item.get("sources") or [])
        if cur["spec_value"].strip() != item["spec_value"].strip():
            cur["conflict_detected"] = True
            cur["verification_status"] = SpecVerificationStatus.CONFLICT_DETECTED.value

    return ordered


async def call_gemini_json(
    prompt: str,
    *,
    settings: Settings | None = None,
) -> dict[str, Any] | None:
    """
    Server-side Gemini REST client enforcing JSON responses. Returns None when unconfigured so callers fall back safely.
    """
    cfg = settings or get_settings()
    if not cfg.GEMINI_API_KEY or not cfg.GEMINI_MODEL_TEXT:
        return None

    endpoint = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{cfg.GEMINI_MODEL_TEXT}:generateContent?key={cfg.GEMINI_API_KEY}"
    )
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(endpoint, json=body)
            resp.raise_for_status()
            payload = resp.json()
        text_out = (
            payload.get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [{}])[0]
            .get("text", "")
        )
        if not text_out:
            return None
        return json.loads(text_out)
    except Exception as exc:
        logger.warning("Gemini API call unavailable or failed cleanly, using heuristic fallback: %s", exc)
        return None


def _strip_html_to_text(raw_html: str) -> str:
    clean = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", raw_html)
    clean = re.sub(r"(?i)<br\s*/?>|</tr\s*>|</p\s*>|</li\s*>", "\n", clean)
    clean = re.sub(r"<[^>]+>", " ", clean)
    return html.unescape(clean)


async def _load_source_pages(payload: dict[str, Any]) -> tuple[list[dict[str, Any]], str | None]:
    """Resolve input source into 1-indexed pages (PDF path, URL fetch, or manual notes)."""
    storage_path = payload.get("storage_path")
    source_url = payload.get("source_url")
    notes = payload.get("manufacturer_notes") or ""

    if storage_path:
        raw_bytes = Path(storage_path).read_bytes()
        inspection = inspect_pdf_bytes(raw_bytes)
        selected_pages = parse_page_range(
            payload.get("page_range"),
            inspection["page_count"],
            recommended_pages=inspection["recommended_spec_pages"],
            auto_detect=bool(payload.get("auto_detect_specs", True)),
        )
        page_map = {p["page"]: p for p in inspection["pages"]}
        return [page_map[p] for p in selected_pages if p in page_map], source_url

    if source_url:
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
            resp = await client.get(source_url)
            resp.raise_for_status()
        text_body = _strip_html_to_text(resp.text)
        combined = f"{text_body}\n{notes}".strip()
        return [{"page": 1, "text": combined[:40000], "score": _score_spec_density(combined)}], source_url

    return [{"page": 1, "text": notes, "score": _score_spec_density(notes)}], None


async def _extract_batch_with_gemini_or_heuristic(
    batch_pages: list[dict[str, Any]],
    *,
    source_url: str | None,
    brand_hint: str | None,
    settings: Settings,
) -> tuple[list[dict[str, Any]], dict[str, Any], str]:
    joined_text = "\n\n".join(f"--- PAGE {p['page']} ---\n{p['text'][:5000]}" for p in batch_pages)
    prompt = (
        "You are a broadcast engineering specification extractor for SEETECH. "
        "ZERO-FABRICATION RULE: Extract ONLY numbers, connectors, standards, and descriptions explicitly written "
        "in the source text below. Do NOT guess missing specifications. Return JSON with keys: "
        '{"product_name_vi": str, "product_name_en": str, "model": str, "short_description_vi": str, '
        '"short_description_en": str, "specs": [{"group_name": str, "spec_key": str, "spec_value": str, '
        '"unit": str|null, "source_page_number": int|null, "original_source_text": str, "confidence_score": float}]}.\n'
        f"Brand hint: {brand_hint or 'N/A'}\n"
        f"Source excerpt:\n{joined_text[:24000]}"
    )

    ai_json = await call_gemini_json(prompt, settings=settings)
    if ai_json and isinstance(ai_json.get("specs"), list):
        batch_specs: list[dict[str, Any]] = []
        for s in ai_json["specs"]:
            key = str(s.get("spec_key") or "").strip()
            val = str(s.get("spec_value") or "").strip()
            excerpt = str(s.get("original_source_text") or "").strip()
            if not key or not val or not excerpt:
                continue
            batch_specs.append(
                {
                    "group_name": str(s.get("group_name") or "Technical Specifications")[:100],
                    "spec_key": key[:150],
                    "spec_value": val[:400],
                    "unit": str(s["unit"])[:30] if s.get("unit") else None,
                    "verification_status": SpecVerificationStatus.REQUIRES_VERIFICATION.value,
                    "conflict_detected": False,
                    "sources": [
                        {
                            "source_page_number": s.get("source_page_number") or batch_pages[0]["page"],
                            "source_url": source_url,
                            "source_section": str(s.get("group_name") or "AI Extraction")[:200],
                            "original_source_text": excerpt,
                            "extracted_value": val[:400],
                            "confidence_score": float(s.get("confidence_score") or 0.85),
                            "extraction_method": ExtractionMethod.AI_EXTRACTION.value,
                        }
                    ],
                }
            )
        meta = {
            "product_name_vi": ai_json.get("product_name_vi"),
            "product_name_en": ai_json.get("product_name_en"),
            "model": ai_json.get("model"),
            "short_description_vi": ai_json.get("short_description_vi"),
            "short_description_en": ai_json.get("short_description_en"),
        }
        return batch_specs, meta, "GEMINI_API"

    heuristic_specs: list[dict[str, Any]] = []
    for p in batch_pages:
        heuristic_specs.extend(extract_specs_heuristic(p["text"], page_number=p["page"], source_url=source_url))
    return heuristic_specs, {}, "HEURISTIC_LOCAL_FALLBACK"


async def run_ai_task_handler(claimed: ClaimedTask) -> dict[str, Any]:
    """
    Durable TaskRunner handler for AI_PRODUCT_RESEARCH, PDF_CHUNK_EXTRACTION, and ARTICLE_WRITER.
    Supports chunked checkpoint resume and strictly enforces zero auto-publish (DRAFT only).
    """
    settings = get_settings()
    payload = claimed.payload or {}

    if claimed.task_type == "ARTICLE_WRITER":
        topic = str(payload.get("topic") or "Broadcast Engineering Solution").strip()
        keywords = ", ".join(payload.get("target_keywords") or ["12G-SDI", "NDI", "SMPTE ST 2110"])
        prompt = (
            "Write a bilingual (Vietnamese and English) broadcast engineering technical article draft for SEETECH. "
            "Return JSON: {\"title_vi\": str, \"title_en\": str, \"excerpt_vi\": str, \"excerpt_en\": str, "
            "\"content_markdown_vi\": str, \"content_markdown_en\": str}. "
            f"Topic: {topic}. Keywords: {keywords}."
        )
        ai_json = await call_gemini_json(prompt, settings=settings)
        mode = "GEMINI_API" if ai_json else "HEURISTIC_LOCAL_FALLBACK"
        article_draft = ai_json or {
            "title_vi": f"[Bản nháp AI] {topic}",
            "title_en": f"[AI Draft] {topic}",
            "excerpt_vi": f"Tổng quan giải pháp kỹ thuật phát sóng {topic} ({keywords}). Yêu cầu kỹ sư hiệu đính trước khi đăng.",
            "excerpt_en": f"Broadcast engineering overview covering {topic} ({keywords}). Requires engineer review before publish.",
            "content_markdown_vi": f"# {topic}\n\n- Tiêu chuẩn trọng tâm: {keywords}\n- Trạng thái: Bản nháp chờ kỹ sư kiểm duyệt.",
            "content_markdown_en": f"# {topic}\n\n- Key Standards: {keywords}\n- Status: Draft awaiting engineering verification.",
        }
        return {
            "kind": "ARTICLE_DRAFT",
            "extraction_mode": mode,
            "enforce_draft_only": True,
            "article_draft": article_draft,
        }

    pages, source_url = await _load_source_pages(payload)
    chunk_size = min(max(int(payload.get("chunk_size") or DEFAULT_CHUNK_SIZE), 1), DEFAULT_CHUNK_SIZE)
    ckpt = dict(claimed.checkpoint_data or {})
    processed_set = set(ckpt.get("processed_pages") or [])
    aggregated_specs: list[dict[str, Any]] = list(ckpt.get("extracted_specs") or [])
    draft_meta: dict[str, Any] = dict(ckpt.get("draft_meta") or {})
    extraction_mode = ckpt.get("extraction_mode") or "HEURISTIC_LOCAL_FALLBACK"

    remaining_pages = [p for p in pages if p["page"] not in processed_set]
    total_target = max(1, len(pages))
    batches = [remaining_pages[i : i + chunk_size] for i in range(0, len(remaining_pages), chunk_size)]

    for batch_idx, batch in enumerate(batches, start=1):
        batch_specs, meta, batch_mode = await _extract_batch_with_gemini_or_heuristic(
            batch,
            source_url=source_url,
            brand_hint=payload.get("brand_hint"),
            settings=settings,
        )
        if batch_mode == "GEMINI_API":
            extraction_mode = "GEMINI_API"
        aggregated_specs = merge_specs_with_conflict_detection(aggregated_specs, batch_specs)
        for k, v in meta.items():
            if v and not draft_meta.get(k):
                draft_meta[k] = v
        processed_set.update(p["page"] for p in batch)

        pct = min(95, int((len(processed_set) / total_target) * 90) + 5)
        checkpoint_payload = {
            "processed_pages": sorted(processed_set),
            "extracted_specs": aggregated_specs,
            "draft_meta": draft_meta,
            "extraction_mode": extraction_mode,
        }
        async with get_session_factory()() as db:
            await DurableTaskEngine.checkpoint_task(
                db,
                task_id=claimed.id,
                lease_generation=claimed.lease_generation,
                progress_percentage=pct,
                current_stage=f"EXTRACTING_SPECS_CHUNK_{batch_idx}_OF_{max(1, len(batches))}",
                checkpoint_data=checkpoint_payload,
            )

    inferred_name = (
        draft_meta.get("product_name_vi")
        or payload.get("original_filename")
        or payload.get("brand_hint")
        or "New Broadcast Equipment Draft"
    )
    inferred_model = draft_meta.get("model") or slugify(inferred_name)[:60].upper()

    return {
        "kind": "PRODUCT_DRAFT",
        "extraction_mode": extraction_mode,
        "enforce_draft_only": True,
        "default_spec_status": SpecVerificationStatus.REQUIRES_VERIFICATION.value,
        "source_document_id": payload.get("source_document_id"),
        "source_url": source_url,
        "processed_pages": sorted(processed_set),
        "product_draft": {
            "model": inferred_model,
            "brand_hint": payload.get("brand_hint") or "SeeTech Curated",
            "name_vi": draft_meta.get("product_name_vi") or f"[AI Draft] {inferred_name}",
            "name_en": draft_meta.get("product_name_en") or f"[AI Draft] {inferred_name}",
            "short_description_vi": draft_meta.get("short_description_vi") or "Thông số trích xuất từ tài liệu kỹ thuật (chờ kiểm duyệt).",
            "short_description_en": draft_meta.get("short_description_en") or "Specifications extracted from datasheet (requires human verification).",
        },
        "extracted_specs": aggregated_specs,
    }


async def _get_or_create_default_brand_and_category(
    db: AsyncSession,
    *,
    brand_name: str,
) -> tuple[uuid.UUID, uuid.UUID]:
    brand_slug = slugify(brand_name)
    brand_id = (
        await db.execute(select(BrandTranslation.brand_id).where(BrandTranslation.slug == brand_slug).limit(1))
    ).scalar_one_or_none()
    if not brand_id:
        brand = Brand(is_active=True)
        db.add(brand)
        await db.flush()
        for lang in ("vi", "en"):
            db.add(BrandTranslation(brand_id=brand.id, language=lang, name=brand_name[:150], slug=brand_slug[:150]))
        brand_id = brand.id

    cat_id = (await db.execute(select(Category.id).where(Category.deleted_at.is_(None)).limit(1))).scalar_one_or_none()
    if not cat_id:
        cat = Category(is_active=True)
        db.add(cat)
        await db.flush()
        db.add(CategoryTranslation(category_id=cat.id, language="vi", name="Thiết bị Phát sóng", slug="thiet-bi-phat-song"))
        db.add(CategoryTranslation(category_id=cat.id, language="en", name="Broadcast Equipment", slug="broadcast-equipment"))
        cat_id = cat.id

    return brand_id, cat_id


async def approve_ai_task_to_draft(
    db: AsyncSession,
    *,
    task_id: uuid.UUID,
    reviewer_id: uuid.UUID | None,
    overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Convert a COMPLETED AI task into a canonical DRAFT Product (with REQUIRES_VERIFICATION specs & sources)
    or DRAFT Article inside a single atomic transaction.
    """
    overrides = overrides or {}
    async with db.begin():
        task = (
            await db.execute(select(SystemTask).where(SystemTask.id == task_id).with_for_update())
        ).scalar_one_or_none()
        if not task:
            raise KeyError("Task not found")
        if task.status != TaskStatus.COMPLETED or not task.result:
            raise ValueError("Task must be COMPLETED with extracted results before approval.")
        if task.result.get("approved_entity_id"):
            return {
                "entity_type": task.result["approved_entity_type"],
                "entity_id": task.result["approved_entity_id"],
                "already_approved": True,
            }

        if task.result.get("kind") == "ARTICLE_DRAFT":
            art_draft = task.result["article_draft"]
            art = Article(author_id=reviewer_id, status=ArticleStatus.DRAFT, is_featured=False)
            db.add(art)
            await db.flush()
            base_slug = slugify(overrides.get("title_vi") or art_draft["title_vi"])
            suffix = str(art.id)[:6]
            for lang, title_k, excerpt_k, md_k in (
                ("vi", "title_vi", "excerpt_vi", "content_markdown_vi"),
                ("en", "title_en", "excerpt_en", "content_markdown_en"),
            ):
                title_val = str(overrides.get(title_k) or art_draft[title_k])[:255]
                db.add(
                    ArticleTranslation(
                        article_id=art.id,
                        language=lang,
                        title=title_val,
                        slug=f"{base_slug[:220]}-{lang}-{suffix}",
                        excerpt=art_draft.get(excerpt_k),
                        content_markdown=art_draft.get(md_k),
                    )
                )
            task.result = {
                **task.result,
                "approved_entity_type": "ARTICLE",
                "approved_entity_id": str(art.id),
            }
            return {"entity_type": "ARTICLE", "entity_id": str(art.id), "status": ArticleStatus.DRAFT.value}

        prod_draft = task.result.get("product_draft") or {}
        brand_id_override = overrides.get("brand_id")
        cat_id_override = overrides.get("primary_category_id")
        default_brand_id, default_cat_id = await _get_or_create_default_brand_and_category(
            db, brand_name=str(overrides.get("brand_hint") or prod_draft.get("brand_hint") or "SeeTech Curated")
        )

        product = Product(
            brand_id=uuid.UUID(brand_id_override) if brand_id_override else default_brand_id,
            primary_category_id=uuid.UUID(cat_id_override) if cat_id_override else default_cat_id,
            model=str(overrides.get("model") or prod_draft.get("model") or "AI-DRAFT")[:100],
            status=ProductStatus.DRAFT,
            is_contact_price=True,
            created_by=reviewer_id,
            updated_by=reviewer_id,
        )
        db.add(product)
        await db.flush()

        base_slug = slugify(overrides.get("name_vi") or prod_draft.get("name_vi") or product.model)
        suffix = str(product.id)[:6]
        for lang, name_k, desc_k in (
            ("vi", "name_vi", "short_description_vi"),
            ("en", "name_en", "short_description_en"),
        ):
            db.add(
                ProductTranslation(
                    product_id=product.id,
                    language=lang,
                    name=str(overrides.get(name_k) or prod_draft.get(name_k) or product.model)[:255],
                    slug=f"{base_slug[:220]}-{lang}-{suffix}",
                    short_description=prod_draft.get(desc_k),
                )
            )

        doc_id_raw = task.result.get("source_document_id")
        doc_uuid = uuid.UUID(doc_id_raw) if doc_id_raw else None
        specs = task.result.get("extracted_specs") or []
        for idx, spec_item in enumerate(specs):
            has_conflict = bool(spec_item.get("conflict_detected"))
            spec_row = ProductSpecification(
                product_id=product.id,
                group_name=str(spec_item.get("group_name") or "Technical Specifications")[:100],
                spec_key=str(spec_item["spec_key"])[:150],
                spec_value=str(spec_item["spec_value"]),
                unit=spec_item.get("unit"),
                sort_order=idx,
                verification_status=(
                    SpecVerificationStatus.CONFLICT_DETECTED
                    if has_conflict
                    else SpecVerificationStatus.REQUIRES_VERIFICATION
                ),
                conflict_detected=has_conflict,
            )
            db.add(spec_row)
            await db.flush()
            for src in spec_item.get("sources") or []:
                db.add(
                    ProductSpecificationSource(
                        specification_id=spec_row.id,
                        source_document_id=doc_uuid,
                        source_url=src.get("source_url") or task.result.get("source_url"),
                        source_page_number=src.get("source_page_number"),
                        source_section=src.get("source_section"),
                        original_source_text=str(src.get("original_source_text") or spec_row.spec_value),
                        extracted_value=str(src.get("extracted_value") or spec_row.spec_value),
                        confidence_score=src.get("confidence_score"),
                        extraction_method=ExtractionMethod.AI_EXTRACTION,
                        verification_status=SpecVerificationStatus.REQUIRES_VERIFICATION,
                    )
                )

        task.result = {
            **task.result,
            "approved_entity_type": "PRODUCT",
            "approved_entity_id": str(product.id),
        }
        return {
            "entity_type": "PRODUCT",
            "entity_id": str(product.id),
            "status": ProductStatus.DRAFT.value,
            "specs_created": len(specs),
        }
