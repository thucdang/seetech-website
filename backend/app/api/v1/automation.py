from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_admin
from app.core.database import get_db
from app.models.tasks import SystemTask
from app.schemas.envelope import error_response, ok_response
from app.services.automation_service import (
    enqueue_ai_draft_task,
    import_legacy_archive,
    run_scheduled_publisher,
)

router = APIRouter(prefix="/admin/automation", tags=["Admin Automation & Legacy Migration"])


class LegacyImportRequest(BaseModel):
    publish_imported: bool = True


class AiProductDraftRequest(BaseModel):
    source_url: str | None = None
    manufacturer_notes: str | None = None
    brand_hint: str | None = None
    idempotency_key: str | None = None


class AiArticleDraftRequest(BaseModel):
    topic: str
    source_url: str | None = None
    target_keywords: list[str] = []
    scheduled_publish_at: datetime | None = None
    idempotency_key: str | None = None


@router.post("/import-legacy")
async def trigger_legacy_import(
    body: LegacyImportRequest,
    ctx=Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        counts = await import_legacy_archive(db, publish_imported=body.publish_imported)
        return ok_response({"imported": counts})
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=error_response("LEGACY_BACKUP_MISSING", str(exc)))


@router.post("/ai-product-draft", status_code=status.HTTP_202_ACCEPTED)
async def create_ai_product_draft_job(
    body: AiProductDraftRequest,
    ctx=Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    if not body.source_url and not body.manufacturer_notes:
        raise HTTPException(
            status_code=422,
            detail=error_response("INPUT_REQUIRED", "Provide either source_url or manufacturer_notes"),
        )
    task = await enqueue_ai_draft_task(
        db,
        task_type="AI_PRODUCT_RESEARCH",
        payload=body.model_dump(mode="json"),
        created_by=ctx["user"].id,
        idempotency_key=body.idempotency_key,
    )
    return ok_response(
        {
            "task_id": str(task.id),
            "status": task.status.value,
            "policy_notice": "Generated specifications default to REQUIRES_VERIFICATION and product enters as DRAFT.",
        }
    )


@router.post("/ai-article-draft", status_code=status.HTTP_202_ACCEPTED)
async def create_ai_article_draft_job(
    body: AiArticleDraftRequest,
    ctx=Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    task = await enqueue_ai_draft_task(
        db,
        task_type="ARTICLE_WRITER",
        payload=body.model_dump(mode="json"),
        created_by=ctx["user"].id,
        idempotency_key=body.idempotency_key,
    )
    return ok_response(
        {
            "task_id": str(task.id),
            "status": task.status.value,
            "policy_notice": "AI article drafts require editor sign-off before immediate or scheduled publishing.",
        }
    )


@router.post("/run-scheduled-publish")
async def trigger_scheduled_publish(
    ctx=Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    counts = await run_scheduled_publisher(db)
    return ok_response(counts)


@router.get("/tasks/{task_id}")
async def get_task_status(
    task_id: UUID,
    ctx=Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    task = (await db.execute(select(SystemTask).where(SystemTask.id == task_id))).scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail=error_response("NOT_FOUND", "Task not found"))
    return ok_response(
        {
            "task_id": str(task.id),
            "task_type": task.task_type,
            "status": task.status.value,
            "progress_percentage": task.progress_percentage,
            "current_stage": task.current_stage,
            "lease_generation": task.lease_generation,
            "last_error": task.last_error,
        }
    )
