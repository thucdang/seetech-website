from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    field: str | None = None
    issue: str


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[ErrorDetail] = Field(default_factory=list)


class ResponseMeta(BaseModel):
    page: int | None = None
    page_size: int | None = None
    total_items: int | None = None
    total_pages: int | None = None
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ApiResponse(BaseModel):
    success: bool
    data: Any = None
    error: ErrorBody | None = None
    meta: ResponseMeta = Field(default_factory=ResponseMeta)


def ok_response(data: Any = None, meta: ResponseMeta | None = None) -> dict[str, Any]:
    return ApiResponse(
        success=True,
        data=data,
        error=None,
        meta=meta or ResponseMeta(),
    ).model_dump()


def error_response(
    code: str,
    message: str,
    details: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    err_details = [ErrorDetail(**d) for d in (details or [])]
    return ApiResponse(
        success=False,
        data=None,
        error=ErrorBody(code=code, message=message, details=err_details),
        meta=ResponseMeta(),
    ).model_dump()
