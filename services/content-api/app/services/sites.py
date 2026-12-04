from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Site
from app.schemas import SiteRead
from ryoko_common.errors import ProblemException

# Recurso -> sitio que se usa cuando el cliente no envía `site`.
# Mantiene los endpoints antiguos funcionando mientras los frontends migran.
DEFAULT_SITE_BY_RESOURCE = {
    "posts": "blog",
    "tags": "blog",
    "projects": "landing",
    "landing": "landing",
    "settings": "landing",
    "redirects": "blog",
}


async def list_sites(session: AsyncSession, *, active_only: bool = True) -> list[Site]:
    stmt = select(Site).order_by(Site.sort_order, Site.name)
    if active_only:
        stmt = stmt.where(Site.is_active.is_(True))
    return list((await session.execute(stmt)).scalars().all())


async def get_site(session: AsyncSession, slug: str) -> Site:
    site = (await session.execute(select(Site).where(Site.slug == slug))).scalar_one_or_none()
    if site is None or not site.is_active:
        raise ProblemException(
            status=404,
            title="Not found",
            detail=f"El sitio '{slug}' no existe o está inactivo.",
        )
    return site


async def resolve_site(
    session: AsyncSession, slug: str | None, *, resource: str
) -> Site:
    default = DEFAULT_SITE_BY_RESOURCE.get(resource, "landing")
    return await get_site(session, slug or default)


def site_read(site: Site) -> SiteRead:
    return SiteRead(
        id=site.id,
        slug=site.slug,
        name=site.name,
        public_url=site.public_url,
        preview_url=site.preview_url,
        is_active=site.is_active,
    )
