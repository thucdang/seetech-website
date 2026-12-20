import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import desc, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_admin
from app.core.config import get_settings
from app.core.database import get_db
from app.models.catalog import MediaFile
from app.models.tasks import SystemTask, TaskStatus
from app.schemas.envelope import error_response, ok_response
from app.services.ai_studio_service import (
    MAX_PDF_BYTES,
    InvalidPdfError,
    approve_ai_task_to_draft,
    inspect_pdf_bytes,
)

router = APIRouter(prefix="/admin/ai", tags=["Admin AI Content Studio"])


class ApproveTaskRequest(BaseModel):
    brand_id: str | None = None
    primary_category_id: str | None = None
    brand_hint: str | None = None
    model: str | None = None
    name_vi: str | None = None
    name_en: str | None = None
    title_vi: str | None = None
    title_en: str | None = None


def _serialize_task(task: SystemTask) -> dict[str, Any]:
    return {
        "task_id": str(task.id),
        "task_type": task.task_type,
        "status": task.status.value,
        "progress_percentage": task.progress_percentage,
        "current_stage": task.current_stage,
        "attempts": task.attempts,
        "lease_generation": task.lease_generation,
        "locked_until": task.locked_until.isoformat() if task.locked_until else None,
        "checkpoint_data": task.checkpoint_data,
        "result": task.result,
        "last_error": task.last_error,
        "created_at": task.created_at.isoformat() if task.created_at else None,
        "updated_at": task.updated_at.isoformat() if task.updated_at else None,
    }


@router.post("/tasks", status_code=status.HTTP_202_ACCEPTED)
async def submit_ai_task(
    request: Request,
    task_type: str | None = Form(None),
    source_type: str | None = Form(None),
    source_url: str | None = Form(None),
    manufacturer_notes: str | None = Form(None),
    brand_hint: str | None = Form(None),
    topic: str | None = Form(None),
    page_range: str | None = Form(None),
    auto_detect_specs: bool = Form(True),
    chunk_size: int = Form(8),
    idempotency_key: str | None = Form(None),
    file: UploadFile | None = File(None),
    ctx=Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """
    Submit an AI extraction or article-writing task (accepts JSON or multipart PDF upload up to 100MB/500 pages).
    """
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        body = await request.json()
        task_type = body.get("task_type", "AI_PRODUCT_RESEARCH")
        source_type = body.get("source_type", "URL_CRAWL")
        source_url = body.get("source_url")
        manufacturer_notes = body.get("manufacturer_notes")
        brand_hint = body.get("brand_hint")
        topic = body.get("topic")
        page_range = body.get("page_range")
        auto_detect_specs = bool(body.get("auto_detect_specs", True))
        chunk_size = int(body.get("chunk_size", 8))
        idempotency_key = body.get("idempotency_key")
    else:
        task_type = task_type or ("PDF_CHUNK_EXTRACTION" if file else "AI_PRODUCT_RESEARCH")
        source_type = source_type or ("PDF_DATASHEET" if file else "URL_CRAWL")

    if task_type not in ("AI_PRODUCT_RESEARCH", "PDF_CHUNK_EXTRACTION", "ARTICLE_WRITER"):
        raise HTTPException(status_code=422, detail=error_response("INVALID_TASK_TYPE", f"Unsupported task_type: {task_type}"))

    if task_type != "ARTICLE_WRITER" and not file and not source_url and not manufacturer_notes:
        raise HTTPException(
            status_code=422,
            detail=error_response("INPUT_REQUIRED", "Provide a PDF file, source_url, or manufacturer_notes"),
        )

    payload: dict[str, Any] = {
        "source_type": source_type,
        "source_url": source_url,
        "manufacturer_notes": manufacturer_notes,
        "brand_hint": brand_hint,
        "topic": topic,
        "page_range": page_range,
        "auto_detect_specs": auto_detect_specs,
        "chunk_size": min(max(chunk_size, 1), 8),
        "enforce_draft_only": True,
        "default_spec_status": "REQUIRES_VERIFICATION",
    }

    settings = get_settings()
    uploaded_bytes: bytes | None = None
    uploaded_filename: str | None = None
    if file is not None:
        uploaded_bytes = await file.read(MAX_PDF_BYTES + 1)
        if len(uploaded_bytes) > MAX_PDF_BYTES:
            raise HTTPException(status_code=400, detail=error_response("INVALID_PDF_FORMAT", "PDF exceeds 100MB upload limit."))
        try:
            inspection = inspect_pdf_bytes(uploaded_bytes)
        except InvalidPdfError as exc:
            raise HTTPException(status_code=400, detail=error_response(exc.code, str(exc)))
        uploaded_filename = (file.filename or "datasheet.pdf")[:255]
        payload["original_filename"] = uploaded_filename
        payload["page_count"] = inspection["page_count"]
        payload["recommended_spec_pages"] = inspection["recommended_spec_pages"]

    async with db.begin():
        if idempotency_key:
            existing = (
                await db.execute(select(SystemTask).where(SystemTask.idempotency_key == idempotency_key))
            ).scalar_one_or_none()
            if existing:
                return ok_response(_serialize_task(existing))

        if uploaded_bytes is not None:
            protected_dir = Path(settings.LOCAL_STORAGE_PATH) / "protected" / "ai_sources"
            protected_dir.mkdir(parents=True, exist_ok=True)
            stored_name = f"{uuid.uuid4()}.pdf"
            dest = protected_dir / stored_name
            dest.write_bytes(uploaded_bytes)
            media = MediaFile(
                filename=stored_name,
                original_filename=uploaded_filename or stored_name,
                mime_type="application/pdf",
                file_size_bytes=len(uploaded_bytes),
                storage_path=str(dest),
                public_url=f"/internal-protected/ai_sources/{stored_name}",
                is_public=False,
                created_by=ctx["user"].id,
            )
            db.add(media)
            await db.flush()
            payload["storage_path"] = str(dest)
            payload["source_document_id"] = str(media.id)

        task = SystemTask(
            task_type=task_type,
            payload=payload,
            status=TaskStatus.PENDING,
            idempotency_key=idempotency_key,
            created_by=ctx["user"].id,
        )
        db.add(task)
        await db.flush()
        return ok_response(_serialize_task(task))


@router.get("/tasks")
async def list_ai_tasks(
    limit: int = Query(20, ge=1, le=100),
    ctx=Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(SystemTask)
            .where(SystemTask.task_type.in_(["AI_PRODUCT_RESEARCH", "PDF_CHUNK_EXTRACTION", "ARTICLE_WRITER"]))
            .order_by(desc(SystemTask.created_at))
            .limit(limit)
        )
    ).scalars().all()
    return ok_response({"items": [_serialize_task(t) for t in rows]})


@router.get("/tasks/{task_id}/progress")
async def get_ai_task_progress(
    task_id: uuid.UUID,
    ctx=Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    task = (await db.execute(select(SystemTask).where(SystemTask.id == task_id))).scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail=error_response("TASK_NOT_FOUND", "AI task not found"))
    return ok_response(_serialize_task(task))


@router.post("/tasks/{task_id}/cancel")
async def cancel_ai_task(
    task_id: uuid.UUID,
    ctx=Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    async with db.begin():
        await db.execute(
            text(
                "SELECT task_type FROM system_task_concurrency_slots "
                "WHERE task_type IN ('AI_PRODUCT_RESEARCH', 'PDF_CHUNK_EXTRACTION', 'ARTICLE_WRITER') "
                "ORDER BY task_type ASC FOR UPDATE"
            )
        )
        task = (
            await db.execute(select(SystemTask).where(SystemTask.id == task_id).with_for_update())
        ).scalar_one_or_none()
        if not task:
            raise HTTPException(status_code=404, detail=error_response("TASK_NOT_FOUND", "AI task not found"))
        if task.status == TaskStatus.PROCESSING:
            await db.execute(
                text(
                    "UPDATE system_task_concurrency_slots SET active_slots = GREATEST(0, active_slots - 1), updated_at = clock_timestamp() WHERE task_type = :tt"
                ),
                {"tt": task.task_type},
            )
        if task.status in (TaskStatus.PENDING, TaskStatus.PROCESSING):
            task.status = TaskStatus.CANCELLED
            task.lease_generation += 1
            task.locked_by_worker = None
            task.locked_until = None
            task.current_stage = "CANCELLED_BY_ADMIN"
        return ok_response(_serialize_task(task))


@router.post("/tasks/{task_id}/retry")
async def retry_ai_task(
    task_id: uuid.UUID,
    ctx=Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    async with db.begin():
        await db.execute(
            text(
                "SELECT task_type FROM system_task_concurrency_slots "
                "WHERE task_type IN ('AI_PRODUCT_RESEARCH', 'PDF_CHUNK_EXTRACTION', 'ARTICLE_WRITER') "
                "ORDER BY task_type ASC FOR UPDATE"
            )
        )
        task = (
            await db.execute(select(SystemTask).where(SystemTask.id == task_id).with_for_update())
        ).scalar_one_or_none()
        if not task:
            raise HTTPException(status_code=404, detail=error_response("TASK_NOT_FOUND", "AI task not found"))
        task.status = TaskStatus.PENDING
        task.retry_count = 0
        task.last_error = None
        task.locked_by_worker = None
        task.locked_until = None
        task.current_stage = "QUEUED_MANUAL_RETRY"
        await db.execute(
            text("UPDATE system_tasks SET scheduled_at = clock_timestamp(), updated_at = clock_timestamp() WHERE id = :id"),
            {"id": task.id},
        )
        return ok_response(_serialize_task(task))


@router.post("/tasks/{task_id}/approve")
async def approve_ai_task(
    task_id: uuid.UUID,
    body: ApproveTaskRequest | None = None,
    ctx=Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        approved = await approve_ai_task_to_draft(
            db,
            task_id=task_id,
            reviewer_id=ctx["user"].id,
            overrides=body.model_dump(exclude_none=True) if body else None,
        )
        return ok_response(approved)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=error_response("TASK_NOT_FOUND", str(exc)))
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=error_response("TASK_NOT_READY", str(exc)))
