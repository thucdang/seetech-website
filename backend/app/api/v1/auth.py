import re
from uuid import UUID

import jwt
from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Response, status
from pydantic import BaseModel, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import decode_access_token
from app.schemas.envelope import error_response, ok_response
from app.services.auth_service import (
    AuthenticationError,
    authenticate_user,
    load_user_roles_permissions,
    revoke_refresh_token,
    rotate_refresh_token,
)

router = APIRouter(prefix="/admin/auth", tags=["Admin Auth"])
REFRESH_COOKIE_NAME = "seetech_refresh_token"


class LoginRequest(BaseModel):
    email: str
    password: str

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, v: str) -> str:
        val = v.strip().lower()
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", val):
            raise ValueError("Invalid email address format")
        return val


def _set_refresh_cookie(response: Response, raw_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        domain=settings.COOKIE_DOMAIN or None,
        path="/api/v1/admin/auth",
    )


async def get_bearer_payload(authorization: str | None = Header(default=None)) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=error_response("UNAUTHORIZED", "Missing bearer token"),
        )
    token = authorization.removeprefix("Bearer ").strip()
    try:
        payload = decode_access_token(token)
        UUID(payload["sub"])
        return payload
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=error_response("INVALID_TOKEN", "Invalid or expired access token"),
        )


async def get_current_admin(
    payload: dict = Depends(get_bearer_payload),
    db: AsyncSession = Depends(get_db),
):
    user_id = UUID(payload["sub"])

    user, roles, perms = await load_user_roles_permissions(db, user_id)
    if not user or not user.is_active or payload.get("ver") != user.token_version:
        if hasattr(db, "rollback"):
            await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=error_response("SESSION_REVOKED", "User session has been revoked"),
        )
    if hasattr(db, "expunge"):
        db.expunge(user)
    if hasattr(db, "rollback"):
        await db.rollback()
    return {"user": user, "roles": roles, "permissions": perms}


@router.post("/login")
async def login(body: LoginRequest, response: Response, db: AsyncSession = Depends(get_db)):
    try:
        user, access_token, raw_refresh, roles, perms = await authenticate_user(db, body.email, body.password)
    except AuthenticationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=error_response(exc.code, exc.message))

    _set_refresh_cookie(response, raw_refresh)
    return ok_response(
        {
            "access_token": access_token,
            "token_type": "bearer",
            "user": {
                "id": str(user.id),
                "email": user.email,
                "full_name": user.full_name,
                "is_superuser": user.is_superuser,
                "roles": roles,
                "permissions": perms,
            },
        }
    )


@router.post("/refresh")
async def refresh(
    response: Response,
    refresh_token: str | None = Cookie(default=None, alias=REFRESH_COOKIE_NAME),
    db: AsyncSession = Depends(get_db),
):
    if not refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=error_response("MISSING_REFRESH_TOKEN", "Refresh cookie missing"),
        )
    try:
        access_token, new_raw_refresh = await rotate_refresh_token(db, refresh_token)
    except AuthenticationError as exc:
        response.delete_cookie(REFRESH_COOKIE_NAME, path="/api/v1/admin/auth")
        raise HTTPException(status_code=exc.status_code, detail=error_response(exc.code, exc.message))

    _set_refresh_cookie(response, new_raw_refresh)
    return ok_response({"access_token": access_token, "token_type": "bearer"})


@router.get("/me")
async def me(ctx=Depends(get_current_admin)):
    user = ctx["user"]
    return ok_response(
        {
            "id": str(user.id),
            "email": user.email,
            "full_name": user.full_name,
            "is_superuser": user.is_superuser,
            "roles": ctx["roles"],
            "permissions": ctx["permissions"],
        }
    )


@router.post("/logout")
async def logout(
    response: Response,
    refresh_token: str | None = Cookie(default=None, alias=REFRESH_COOKIE_NAME),
    db: AsyncSession = Depends(get_db),
):
    await revoke_refresh_token(db, refresh_token)
    response.delete_cookie(REFRESH_COOKIE_NAME, path="/api/v1/admin/auth")
    return ok_response({"logged_out": True})
