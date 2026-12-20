import asyncio
import logging

from pathlib import Path

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.core.config import get_settings
from app.core.database import get_session_factory
from app.core.security import hash_password, validate_password_policy
from app.models.identity import Permission, Role, RolePermission, User, UserRole
from app.models.tasks import SystemTaskConcurrencySlot
from app.services.automation_service import import_legacy_archive

logger = logging.getLogger(__name__)

ROLES = [
    ("SUPER_ADMIN", "Super Administrator", "Full platform, RBAC, audit logs, and system administration", True),
    ("CATALOG_EDITOR", "Catalog Editor", "Manage products, categories, brands, specs, and media", True),
    ("SALES_ENGINEER", "Sales Engineer", "Manage RFQs, customer quotations, and internal notes", True),
    ("CONTENT_WRITER", "Content Writer", "Author technical articles, solutions, and SEO pages", True),
]

PERMISSIONS = [
    ("catalog:read", "catalog", "View catalog drafts and specs"),
    ("catalog:edit", "catalog", "Create and edit products, categories, brands"),
    ("catalog:verify_specs", "catalog", "Verify technical specifications and resolve conflicts"),
    ("catalog:publish", "catalog", "Publish products to public showroom"),
    ("media:upload", "media", "Upload public and protected media"),
    ("media:read_protected", "media", "Download protected internal datasheets"),
    ("rfq:manage", "rfq", "View, assign, quote, and export RFQs"),
    ("ai_studio:run", "ai_studio", "Run AI product extraction and translation tasks"),
    ("users:manage", "admin", "Manage staff accounts and RBAC roles"),
    ("audit:read", "admin", "Inspect audit logs and task metrics"),
]

ROLE_PERM_MAP = {
    "SUPER_ADMIN": [p[0] for p in PERMISSIONS],
    "CATALOG_EDITOR": ["catalog:read", "catalog:edit", "catalog:verify_specs", "catalog:publish", "media:upload", "media:read_protected", "ai_studio:run"],
    "SALES_ENGINEER": ["catalog:read", "media:read_protected", "rfq:manage"],
    "CONTENT_WRITER": ["catalog:read", "media:upload", "ai_studio:run"],
}

DEFAULT_SLOTS = [
    ("AI_PRODUCT_RESEARCH", 2, 0),
    ("PDF_CHUNK_EXTRACTION", 2, 0),
    ("ARTICLE_WRITER", 2, 0),
    ("EXCEL_CATALOG_IMPORT", 1, 0),
    ("SCHEDULED_PUBLISH", 1, 0),
]


async def seed_foundation() -> None:
    settings = get_settings()
    async with get_session_factory()() as db:
        async with db.begin():
            # 1. Roles
            for code, name, desc, is_sys in ROLES:
                await db.execute(
                    insert(Role)
                    .values(code=code, name=name, description=desc, is_system=is_sys)
                    .on_conflict_do_nothing(index_elements=["code"])
                )

            # 2. Permissions
            for code, mod, desc in PERMISSIONS:
                await db.execute(
                    insert(Permission)
                    .values(code=code, module=mod, description=desc)
                    .on_conflict_do_nothing(index_elements=["code"])
                )

            roles_by_code = {r.code: r for r in (await db.execute(select(Role))).scalars().all()}
            perms_by_code = {p.code: p for p in (await db.execute(select(Permission))).scalars().all()}

            for role_code, perm_list in ROLE_PERM_MAP.items():
                role_obj = roles_by_code[role_code]
                for p_code in perm_list:
                    await db.execute(
                        insert(RolePermission)
                        .values(role_id=role_obj.id, permission_id=perms_by_code[p_code].id)
                        .on_conflict_do_nothing()
                    )

            # 3. Task Concurrency Slots
            for task_type, max_slots, active_slots in DEFAULT_SLOTS:
                await db.execute(
                    insert(SystemTaskConcurrencySlot)
                    .values(task_type=task_type, max_concurrent_slots=max_slots, active_slots=active_slots)
                    .on_conflict_do_nothing(index_elements=["task_type"])
                )

            # 4. Initial Super Admin (only when configured in environment)
            email = settings.INITIAL_SUPERADMIN_EMAIL.strip().lower()
            password = settings.INITIAL_SUPERADMIN_PASSWORD
            if email and password and "replace_with_" not in password:
                validate_password_policy(password)
                existing = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
                if not existing:
                    admin_user = User(
                        email=email,
                        hashed_password=hash_password(password),
                        full_name=settings.INITIAL_SUPERADMIN_NAME,
                        is_active=True,
                        is_superuser=True,
                    )
                    db.add(admin_user)
                    await db.flush()
                    await db.execute(
                        insert(UserRole)
                        .values(user_id=admin_user.id, role_id=roles_by_code["SUPER_ADMIN"].id)
                        .on_conflict_do_nothing()
                    )
                    logger.info("Seeded initial SUPER_ADMIN account: %s", email)

    # 5. Seed normalized catalog from legacy_backup if present
    seed_file = Path(__file__).resolve().parents[2] / "legacy_backup" / "exports" / "normalized_database_seed.json"
    if seed_file.exists():
        async with get_session_factory()() as db:
            counts = await import_legacy_archive(db, publish_imported=True)
            logger.info("Seeded legacy catalog into PostgreSQL: %s", counts)


if __name__ == "__main__":
    asyncio.run(seed_foundation())
