from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import DbSession, require_public_token
from app.services import public as public_service
from app.services import sites as site_service
from app.services import taxonomy as taxonomy_service
from ryoko_common.pagination import PageMeta

health_router = APIRouter(prefix="/v1/public", tags=["public"])

router = APIRouter(
    prefix="/v1/public",
    tags=["public"],
    dependencies=[Depends(require_public_token)],
)


@health_router.get("/health")
async def public_health() -> dict[str, Any]:
    return {"data": {"status": "ok"}}


@router.get("/sites")
async def list_sites(session: DbSession) -> dict[str, Any]:
    items = await site_service.list_sites(session)
    return {"data": [site_service.site_read(site).model_dump(mode="json") for site in items]}


@router.get("/sites/{site_slug}/site")
async def site_settings(site_slug: str, session: DbSession) -> dict[str, Any]:
    site = await site_service.get_site(session, site_slug)
    settings_doc = await taxonomy_service.get_settings(session, site.id)
    return {"data": settings_doc.model_dump(mode="json")}


@router.get("/sites/{site_slug}/landing")
async def site_landing(site_slug: str, session: DbSession) -> dict[str, Any]:
    site = await site_service.get_site(session, site_slug)
    document = await taxonomy_service.get_landing(session, site.id)
    return {"data": document.model_dump(mode="json")}


@router.get("/sites/{site_slug}/posts")
async def site_posts(
    site_slug: str,
    session: DbSession,
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    tag: str | None = None,
    featured: bool | None = None,
    q: str | None = None,
    sort: str = "-published_at",
) -> dict[str, Any]:
    site = await site_service.get_site(session, site_slug)
    return await _posts_payload(
        session,
        site_id=site.id,
        page=page,
        limit=limit,
        tag=tag,
        featured=featured,
        q=q,
        sort=sort,
    )


@router.get("/sites/{site_slug}/posts/{slug}/related")
async def site_related(
    site_slug: str,
    slug: str,
    session: DbSession,
    limit: Annotated[int, Query(ge=1, le=6)] = 3,
) -> dict[str, Any]:
    site = await site_service.get_site(session, site_slug)
    items = await public_service.related_posts(session, slug, limit, site_id=site.id)
    return {"data": [item.model_dump(mode="json") for item in items]}


@router.get("/sites/{site_slug}/posts/{slug}")
async def site_post(site_slug: str, slug: str, session: DbSession) -> dict[str, Any]:
    site = await site_service.get_site(session, site_slug)
    item = await public_service.get_public_post(session, slug, site_id=site.id)
    return {"data": item.model_dump(mode="json")}


@router.get("/sites/{site_slug}/projects")
async def site_projects(
    site_slug: str,
    session: DbSession,
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    featured: bool | None = None,
    stack: str | None = None,
    sort: str = "sort_order",
) -> dict[str, Any]:
    site = await site_service.get_site(session, site_slug)
    return await _projects_payload(
        session,
        site_id=site.id,
        page=page,
        limit=limit,
        featured=featured,
        stack=stack,
        sort=sort,
    )


@router.get("/sites/{site_slug}/projects/{slug}")
async def site_project(site_slug: str, slug: str, session: DbSession) -> dict[str, Any]:
    site = await site_service.get_site(session, site_slug)
    item = await public_service.get_public_project(session, slug, site_id=site.id)
    return {"data": item.model_dump(mode="json")}


@router.get("/sites/{site_slug}/tags")
async def site_tags(site_slug: str, session: DbSession) -> dict[str, Any]:
    site = await site_service.get_site(session, site_slug)
    items = await public_service.list_public_tags(session, site_id=site.id)
    return {"data": [item.model_dump(mode="json") for item in items]}


@router.get("/sites/{site_slug}/tags/{slug}")
async def site_tag(site_slug: str, slug: str, session: DbSession) -> dict[str, Any]:
    site = await site_service.get_site(session, site_slug)
    tag_item, posts_list = await public_service.get_public_tag(session, slug, site_id=site.id)
    return {
        "data": {
            "tag": tag_item.model_dump(mode="json"),
            "posts": [item.model_dump(mode="json") for item in posts_list],
        }
    }


@router.get("/sites/{site_slug}/redirects")
async def site_redirects(site_slug: str, session: DbSession) -> dict[str, Any]:
    site = await site_service.get_site(session, site_slug)
    items = await public_service.list_public_redirects(session, site_id=site.id)
    return {"data": [item.model_dump(mode="json") for item in items]}


# --- Legacy aliases -------------------------------------------------------
# While the frontends migrate to /sites/{slug}, the original URLs keep
# returning the content they returned before the split.


@router.get("/site")
async def legacy_site(session: DbSession) -> dict[str, Any]:
    return await site_settings("landing", session)


@router.get("/landing")
async def legacy_landing(session: DbSession) -> dict[str, Any]:
    return await site_landing("landing", session)


@router.get("/posts")
async def legacy_posts(
    session: DbSession,
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    tag: str | None = None,
    featured: bool | None = None,
    q: str | None = None,
    sort: str = "-published_at",
) -> dict[str, Any]:
    return await site_posts(
        "blog",
        session,
        page=page,
        limit=limit,
        tag=tag,
        featured=featured,
        q=q,
        sort=sort,
    )


@router.get("/posts/{slug}/related")
async def legacy_related(
    slug: str,
    session: DbSession,
    limit: Annotated[int, Query(ge=1, le=6)] = 3,
) -> dict[str, Any]:
    return await site_related("blog", slug, session, limit=limit)


@router.get("/posts/{slug}")
async def legacy_post(slug: str, session: DbSession) -> dict[str, Any]:
    return await site_post("blog", slug, session)


@router.get("/projects")
async def legacy_projects(
    session: DbSession,
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    featured: bool | None = None,
    stack: str | None = None,
    sort: str = "sort_order",
) -> dict[str, Any]:
    return await site_projects(
        "landing",
        session,
        page=page,
        limit=limit,
        featured=featured,
        stack=stack,
        sort=sort,
    )


@router.get("/projects/{slug}")
async def legacy_project(slug: str, session: DbSession) -> dict[str, Any]:
    return await site_project("landing", slug, session)


@router.get("/tags")
async def legacy_tags(session: DbSession) -> dict[str, Any]:
    return await site_tags("blog", session)


@router.get("/tags/{slug}")
async def legacy_tag(slug: str, session: DbSession) -> dict[str, Any]:
    return await site_tag("blog", slug, session)


@router.get("/redirects")
async def legacy_redirects(session: DbSession) -> dict[str, Any]:
    items = await public_service.list_public_redirects(session, site_id=None)
    return {"data": [item.model_dump(mode="json") for item in items]}


async def _posts_payload(
    session: AsyncSession,
    *,
    site_id: uuid.UUID,
    page: int,
    limit: int,
    tag: str | None,
    featured: bool | None,
    q: str | None,
    sort: str,
) -> dict[str, Any]:
    items, meta = await public_service.list_public_posts(
        session,
        site_id=site_id,
        page=page,
        limit=limit,
        tag=tag,
        featured=featured,
        q=q,
        sort=sort,
    )
    return {
        "data": [item.model_dump(mode="json") for item in items],
        "meta": _meta(meta),
    }


async def _projects_payload(
    session: AsyncSession,
    *,
    site_id: uuid.UUID,
    page: int,
    limit: int,
    featured: bool | None,
    stack: str | None,
    sort: str,
) -> dict[str, Any]:
    items, meta = await public_service.list_public_projects(
        session,
        site_id=site_id,
        page=page,
        limit=limit,
        featured=featured,
        stack=stack,
        sort=sort,
    )
    return {
        "data": [item.model_dump(mode="json") for item in items],
        "meta": _meta(meta),
    }


def _meta(meta: PageMeta) -> dict[str, int | bool]:
    return meta.as_dict()
