from pathlib import Path

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.schemas.envelope import ok_response

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("/liveness")
async def liveness():
    return ok_response({"status": "UP"})


@router.get("/readiness")
async def readiness(response: Response, db: AsyncSession = Depends(get_db)):
    settings = get_settings()
    db_status = "UP"
    storage_status = "UP"

    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        db_status = "DOWN"

    storage_dir = Path(settings.LOCAL_STORAGE_PATH)
    try:
        storage_dir.mkdir(parents=True, exist_ok=True)
        if not storage_dir.is_dir():
            storage_status = "DOWN"
    except Exception:
        storage_status = "DOWN"

    ready = db_status == "UP" and storage_status == "UP"
    if not ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ok_response(
        {
            "status": "READY" if ready else "DEGRADED",
            "components": {
                "database": db_status,
                "media_storage": storage_status,
                "task_runner": "ACTIVE",
            },
        }
    )
