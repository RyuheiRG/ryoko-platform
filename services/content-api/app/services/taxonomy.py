from __future__ import annotations

import uuid
from typing import Any

from pydantic import TypeAdapter
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    LandingSection,
    Redirect,
    SiteSetting,
    Tag,
    User,
    post_tags,
)
from app.schemas import (
    AboutSection,
    ContactSection,
    HeroSection,
    Landing,
    RedirectCreate,
    RedirectRead,
    SiteSettings,
    StackCategory,
)
from app.serializers import tag_counts, tag_read
from app.webhooks import emit_event
from ryoko_common.errors import ProblemException, ProblemField
from ryoko_common.time import utc_now


async def list_tags(
    session: AsyncSession,
    *,
    site_id: uuid.UUID | None = None,
    published_only: bool = False,
) -> list[Any]:
    stmt = select(Tag).order_by(Tag.name)
    if site_id is not None:
        stmt = stmt.where(Tag.site_id == site_id)
    tags = (await session.execute(stmt)).scalars().all()
    counts = await tag_counts(session, published_only=published_only, site_id=site_id)
    return [tag_read(tag, counts.get(tag.id, 0)) for tag in tags]


async def create_tag(
    session: AsyncSession,
    *,
    site_id: uuid.UUID,
    site_slug: str,
    name: str,
    slug: str,
    description: str | None,
    actor: User,
) -> Any:
    if (
        await session.scalar(
            select(Tag.id).where(Tag.site_id == site_id, Tag.slug == slug)
        )
        is not None
    ):
        raise ProblemException(
            status=422,
            title="Validation error",
            detail="Ya existe un tag con ese slug en este sitio.",
            type_slug="validation",
            errors=[ProblemField(field="slug", code="unique", message="Slug duplicado.")],
        )
    tag = Tag(id=uuid.uuid4(), site_id=site_id, name=name, slug=slug, description=description)
    session.add(tag)
    await session.commit()
    await emit_event(
        "tag.created",
        {"tag_id": str(tag.id), "slug": tag.slug, "name": tag.name},
        actor.id,
        site=site_slug,
    )
    return tag_read(tag, 0)


async def update_tag(
    session: AsyncSession,
    tag_id: uuid.UUID,
    *,
    name: str | None,
    slug: str | None,
    description: str | None,
    actor: User,
    site_id: uuid.UUID | None = None,
) -> Any:
    tag = await session.get(Tag, tag_id)
    if tag is None or (site_id is not None and tag.site_id != site_id):
        raise ProblemException(status=404, title="Not found", detail="Tag no encontrado.")
    if slug is not None and slug != tag.slug:
        if (
            await session.scalar(
                select(Tag.id).where(
                    Tag.site_id == tag.site_id, Tag.slug == slug, Tag.id != tag.id
                )
            )
            is not None
        ):
            raise ProblemException(
                status=422,
                title="Validation error",
                detail="Ya existe un tag con ese slug en este sitio.",
                type_slug="validation",
            )
        tag.slug = slug
    if name is not None:
        tag.name = name
    if description is not None:
        tag.description = description
    await session.commit()
    counts = await tag_counts(session, published_only=False, site_id=tag.site_id)
    await emit_event(
        "tag.updated",
        {"tag_id": str(tag.id), "slug": tag.slug, "name": tag.name},
        actor.id,
        site=tag.site.slug,
    )
    return tag_read(tag, counts.get(tag.id, 0))


async def delete_tag(
    session: AsyncSession,
    tag_id: uuid.UUID,
    actor: User,
    *,
    site_id: uuid.UUID | None = None,
) -> None:
    tag = await session.get(Tag, tag_id)
    if tag is None or (site_id is not None and tag.site_id != site_id):
        raise ProblemException(status=404, title="Not found", detail="Tag no encontrado.")
    count = int(
        await session.scalar(
            select(func.count()).select_from(post_tags).where(post_tags.c.tag_id == tag_id)
        )
        or 0
    )
    if count > 0:
        raise ProblemException(
            status=409,
            title="Conflict",
            detail="No se puede eliminar un tag que aún tiene posts.",
            type_slug="conflict",
        )
    tag_data = {"tag_id": str(tag.id), "slug": tag.slug}
    site_slug = tag.site.slug
    await session.delete(tag)
    await session.commit()
    await emit_event("tag.deleted", tag_data, actor.id, site=site_slug)


async def get_landing(session: AsyncSession, site_id: uuid.UUID) -> Landing:
    rows = (
        (
            await session.execute(
                select(LandingSection).where(LandingSection.site_id == site_id)
            )
        )
        .scalars()
        .all()
    )
    if not rows:
        raise ProblemException(
            status=404,
            title="Not found",
            detail="Este sitio no tiene landing.",
        )
    by_key = {row.key: row.content_json for row in rows}
    missing = [
        key for key in ("hero", "about", "stack", "certifications", "contact") if key not in by_key
    ]
    if missing:
        raise ProblemException(
            status=503,
            title="Service unavailable",
            detail=f"La landing no está sembrada. Faltan secciones: {', '.join(missing)}.",
            type_slug="not-ready",
        )
    return Landing.model_validate(
        {
            "hero": by_key["hero"],
            "about": by_key["about"],
            "stack": by_key["stack"],
            "certifications": by_key["certifications"],
            "contact": by_key["contact"],
        }
    )


async def put_landing(
    session: AsyncSession,
    site_id: uuid.UUID,
    site_slug: str,
    landing: Landing,
    actor: User,
) -> Landing:
    mapping = {
        "hero": landing.hero.model_dump(mode="json"),
        "about": landing.about.model_dump(mode="json"),
        "stack": [item.model_dump(mode="json") for item in landing.stack],
        "certifications": [item.model_dump(mode="json") for item in landing.certifications],
        "contact": landing.contact.model_dump(mode="json"),
    }
    for key, content in mapping.items():
        row = await session.get(LandingSection, (site_id, key))
        if row is None:
            row = LandingSection(site_id=site_id, key=key, content_json=content)
            session.add(row)
        else:
            row.content_json = content
            row.updated_at = utc_now()
    await session.commit()
    await emit_event(
        "landing.updated", {"sections": list(mapping.keys())}, actor.id, site=site_slug
    )
    return await get_landing(session, site_id)


async def patch_landing_section(
    session: AsyncSession,
    site_id: uuid.UUID,
    site_slug: str,
    section: str,
    payload: dict[str, Any],
    actor: User,
) -> Landing:
    valid = {"hero", "about", "stack", "certifications", "contact"}
    if section not in valid:
        raise ProblemException(
            status=404,
            title="Not found",
            detail="Sección de landing desconocida.",
            type_slug="not-found",
        )
    if section == "stack":
        value = TypeAdapter(list[StackCategory]).validate_python(payload)
        content: Any = [item.model_dump(mode="json") for item in value]
    elif section == "certifications":
        from app.schemas import Certification

        certs = TypeAdapter(list[Certification]).validate_python(payload)
        content = [item.model_dump(mode="json") for item in certs]
    elif section == "hero":
        content = HeroSection.model_validate(payload).model_dump(mode="json")
    elif section == "about":
        content = AboutSection.model_validate(payload).model_dump(mode="json")
    else:
        content = ContactSection.model_validate(payload).model_dump(mode="json")

    row = await session.get(LandingSection, (site_id, section))
    if row is None:
        row = LandingSection(site_id=site_id, key=section, content_json=content)
        session.add(row)
    else:
        row.content_json = content
        row.updated_at = utc_now()
    await session.commit()
    await emit_event("landing.updated", {"sections": [section]}, actor.id, site=site_slug)
    return await get_landing(session, site_id)


async def get_settings(session: AsyncSession, site_id: uuid.UUID) -> SiteSettings:
    row = await session.get(SiteSetting, site_id)
    if row is None:
        raise ProblemException(
            status=503,
            title="Service unavailable",
            detail="Los site settings no están sembrados para este sitio.",
            type_slug="not-ready",
        )
    return SiteSettings.model_validate(row.content_json)


async def put_settings(
    session: AsyncSession,
    site_id: uuid.UUID,
    site_slug: str,
    settings_doc: SiteSettings,
    actor: User,
) -> SiteSettings:
    row = await session.get(SiteSetting, site_id)
    content = settings_doc.model_dump(mode="json")
    if row is None:
        row = SiteSetting(site_id=site_id, content_json=content)
        session.add(row)
    else:
        row.content_json = content
        row.updated_at = utc_now()
    await session.commit()
    await emit_event(
        "settings.updated", {"keys": list(content.keys())}, actor.id, site=site_slug
    )
    return settings_doc


def _deep_merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


async def patch_settings(
    session: AsyncSession,
    site_id: uuid.UUID,
    site_slug: str,
    patch: dict[str, Any],
    actor: User,
) -> SiteSettings:
    current = await get_settings(session, site_id)
    merged = _deep_merge(current.model_dump(mode="json"), patch)
    validated = SiteSettings.model_validate(merged)
    row = await session.get(SiteSetting, site_id)
    assert row is not None
    row.content_json = validated.model_dump(mode="json")
    row.updated_at = utc_now()
    await session.commit()
    await emit_event(
        "settings.updated", {"keys": list(patch.keys())}, actor.id, site=site_slug
    )
    return validated


async def list_redirects(
    session: AsyncSession, *, site_id: uuid.UUID | None = None
) -> list[RedirectRead]:
    stmt = select(Redirect).order_by(Redirect.created_at.desc())
    if site_id is not None:
        stmt = stmt.where(Redirect.site_id == site_id)
    rows = (await session.execute(stmt)).scalars().all()
    return [
        RedirectRead(
            id=row.id,
            from_path=row.from_path,
            to_path=row.to_path,
            status=row.status,
            created_at=row.created_at,
        )
        for row in rows
    ]


async def create_redirect(
    session: AsyncSession,
    payload: RedirectCreate,
    actor: User,
    *,
    site_id: uuid.UUID,
    site_slug: str,
) -> RedirectRead:
    if await session.scalar(
        select(Redirect.id).where(
            Redirect.site_id == site_id, Redirect.from_path == payload.from_path
        )
    ):
        raise ProblemException(
            status=422,
            title="Validation error",
            detail="Ya existe un redirect para esa ruta en este sitio.",
            type_slug="validation",
            errors=[ProblemField(field="from_path", code="unique", message="Ruta duplicada.")],
        )
    by_url = Redirect(
        id=uuid.uuid4(),
        site_id=site_id,
        from_path=payload.from_path,
        to_path=payload.to_path,
        status=payload.status,
    )
    session.add(by_url)
    await session.commit()
    await emit_event(
        "redirect.created",
        {"from_path": by_url.from_path, "to_path": by_url.to_path, "status": by_url.status},
        actor.id,
        site=site_slug,
    )
    return RedirectRead(
        id=by_url.id,
        from_path=by_url.from_path,
        to_path=by_url.to_path,
        status=by_url.status,
        created_at=by_url.created_at,
    )


async def delete_redirect(
    session: AsyncSession,
    redirect_id: uuid.UUID,
    *,
    site_id: uuid.UUID | None = None,
) -> None:
    row = await session.get(Redirect, redirect_id)
    if row is None or (site_id is not None and row.site_id != site_id):
        raise ProblemException(status=404, title="Not found", detail="Redirect no encontrado.")
    await session.delete(row)
    await session.commit()
