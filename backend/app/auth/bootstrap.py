"""Create a default workspace user when the database has zero users (local/dev convenience)."""

import logging

from sqlalchemy import select

from app.auth.passwords import hash_password
from app.core.config import get_settings
from app.db.session import async_session_factory
from app.models import Tenant, User

_log = logging.getLogger(__name__)


async def ensure_default_workspace_user() -> None:
    settings = get_settings()
    if not settings.bootstrap_default_user:
        return

    async with async_session_factory() as session:
        existing = await session.execute(select(User).limit(1))
        if existing.scalar_one_or_none() is not None:
            return

        res = await session.execute(select(Tenant).where(Tenant.slug == "default").limit(1))
        tenant = res.scalar_one_or_none()
        if tenant is None:
            tenant = Tenant(name="Default Org", slug="default")
            session.add(tenant)
            await session.flush()

        try:
            hashed = hash_password(settings.bootstrap_user_password)
        except ValueError as e:
            _log.warning("Bootstrap user skipped (password): %s", e)
            return

        user = User(
            email=settings.bootstrap_user_email,
            hashed_password=hashed,
            full_name="Workspace owner",
            tenant_id=tenant.id,
        )
        session.add(user)
        await session.commit()
        _log.warning(
            "Created bootstrap user %s (set BOOTSTRAP_DEFAULT_USER=false in production).",
            settings.bootstrap_user_email,
        )
