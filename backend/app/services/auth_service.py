import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.security import create_access_token, generate_refresh_token, hash_token, verify_password
from app.models.identity import RefreshToken, Role, User


class AuthenticationError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 401):
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(message)


async def load_user_roles_permissions(db: AsyncSession, user_id: uuid.UUID) -> tuple[User | None, list[str], list[str]]:
    stmt = (
        select(User)
        .options(selectinload(User.roles).selectinload(Role.permissions))
        .where(User.id == user_id)
    )
    user = (await db.execute(stmt)).scalar_one_or_none()
    if not user:
        return None, [], []
    role_codes = sorted({r.code for r in user.roles})
    perm_codes = sorted({p.code for r in user.roles for p in r.permissions})
    return user, role_codes, perm_codes


async def authenticate_user(db: AsyncSession, email: str, password: str) -> tuple[User, str, str, list[str], list[str]]:
    """Verify credentials and issue access + refresh token pair."""
    settings = get_settings()
    stmt = select(User).where(User.email == email.strip().lower())
    user = (await db.execute(stmt)).scalar_one_or_none()
    if not user or not verify_password(password, user.hashed_password):
        raise AuthenticationError("INVALID_CREDENTIALS", "Invalid email or password", 401)
    if not user.is_active:
        raise AuthenticationError("ACCOUNT_DISABLED", "Account is disabled", 403)

    user_loaded, role_codes, perm_codes = await load_user_roles_permissions(db, user.id)
    assert user_loaded is not None

    raw_refresh, refresh_hash = generate_refresh_token()
    family_id = uuid.uuid4()
    rt = RefreshToken(
        user_id=user.id,
        family_id=family_id,
        token_hash=refresh_hash,
        token_version=user.token_version,
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    user.last_login_at = datetime.now(timezone.utc)
    db.add(rt)
    await db.commit()

    access_token = create_access_token(
        user_id=user.id,
        email=user.email,
        token_version=user.token_version,
        roles=role_codes,
        permissions=perm_codes,
    )
    return user_loaded, access_token, raw_refresh, role_codes, perm_codes


async def rotate_refresh_token(db: AsyncSession, raw_refresh_token: str) -> tuple[str, str]:
    """
    Rotate refresh token with automatic token-reuse detection.
    Presenting a previously rotated/revoked token revokes the entire token family
    and increments users.token_version to invalidate active sessions.
    """
    settings = get_settings()
    presented_hash = hash_token(raw_refresh_token)
    rt = (
        await db.execute(select(RefreshToken).where(RefreshToken.token_hash == presented_hash).with_for_update())
    ).scalar_one_or_none()

    if not rt:
        raise AuthenticationError("INVALID_REFRESH_TOKEN", "Refresh token not recognized", 401)

    if rt.is_revoked:
        # Reuse attack detected: revoke entire family and bump user token_version
        await db.execute(
            update(RefreshToken).where(RefreshToken.family_id == rt.family_id).values(is_revoked=True)
        )
        await db.execute(
            update(User).where(User.id == rt.user_id).values(token_version=User.token_version + 1)
        )
        await db.commit()
        raise AuthenticationError(
            "TOKEN_REUSE_DETECTED",
            "Refresh token reuse detected. All sessions revoked for security.",
            401,
        )

    if rt.expires_at < datetime.now(timezone.utc):
        rt.is_revoked = True
        await db.commit()
        raise AuthenticationError("REFRESH_TOKEN_EXPIRED", "Refresh token has expired", 401)

    user, role_codes, perm_codes = await load_user_roles_permissions(db, rt.user_id)
    if not user or not user.is_active or rt.token_version != user.token_version:
        rt.is_revoked = True
        await db.commit()
        raise AuthenticationError("SESSION_INVALIDATED", "Session has been invalidated", 401)

    new_raw_refresh, new_refresh_hash = generate_refresh_token()
    new_id = uuid.uuid4()
    new_rt = RefreshToken(
        id=new_id,
        user_id=user.id,
        family_id=rt.family_id,
        token_hash=new_refresh_hash,
        token_version=user.token_version,
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    rt.is_revoked = True
    rt.replaced_by_id = new_id
    db.add(new_rt)
    await db.commit()

    access_token = create_access_token(
        user_id=user.id,
        email=user.email,
        token_version=user.token_version,
        roles=role_codes,
        permissions=perm_codes,
    )
    return access_token, new_raw_refresh


async def revoke_refresh_token(db: AsyncSession, raw_refresh_token: str | None) -> None:
    if not raw_refresh_token:
        return
    presented_hash = hash_token(raw_refresh_token)
    await db.execute(
        update(RefreshToken).where(RefreshToken.token_hash == presented_hash).values(is_revoked=True)
    )
    await db.commit()
