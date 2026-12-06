"""Split content into independently publishable sites.

Revision ID: 0002_sites
Revises: 0001_initial
Create Date: 2026-12-03
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0002_sites"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

LANDING_ID = "11111111-1111-4111-8111-111111111111"
BLOG_ID = "22222222-2222-4222-8222-222222222222"


def upgrade() -> None:
    op.create_table(
        "sites",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("slug", postgresql.CITEXT(), nullable=False, unique=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("public_url", sa.Text(), nullable=False),
        sa.Column("preview_url", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.execute(
        sa.text(
            """
            INSERT INTO sites (id, slug, name, public_url, is_active, sort_order)
            VALUES
              (CAST(:landing_id AS uuid), 'landing', 'Landing', 'https://ryuheirg.dev', true, 0),
              (CAST(:blog_id AS uuid), 'blog', 'Blog', 'https://blog.ryuheirg.dev', true, 1)
            """
        ).bindparams(landing_id=LANDING_ID, blog_id=BLOG_ID)
    )

    # --- site_id columns -------------------------------------------------
    for table in ("posts", "tags", "projects", "redirects"):
        op.add_column(
            table,
            sa.Column("site_id", postgresql.UUID(as_uuid=True), nullable=True),
        )
    op.add_column(
        "landing_sections",
        sa.Column("site_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "site_settings",
        sa.Column("site_id", postgresql.UUID(as_uuid=True), nullable=True),
    )

    # --- backfill --------------------------------------------------------
    # Posts and tags belong to the blog; projects and the landing sections
    # belong to the landing. Redirects are split by their source path.
    op.execute(sa.text("UPDATE posts SET site_id = CAST(:blog_id AS uuid)").bindparams(blog_id=BLOG_ID))
    op.execute(sa.text("UPDATE tags SET site_id = CAST(:blog_id AS uuid)").bindparams(blog_id=BLOG_ID))
    op.execute(
        sa.text("UPDATE projects SET site_id = CAST(:landing_id AS uuid)").bindparams(
            landing_id=LANDING_ID
        )
    )
    op.execute(
        sa.text("UPDATE landing_sections SET site_id = CAST(:landing_id AS uuid)").bindparams(
            landing_id=LANDING_ID
        )
    )
    op.execute(
        sa.text("UPDATE site_settings SET site_id = CAST(:landing_id AS uuid)").bindparams(
            landing_id=LANDING_ID
        )
    )
    op.execute(
        sa.text(
            """
            UPDATE redirects
            SET site_id = CASE
              WHEN from_path LIKE '/blog/%' THEN CAST(:blog_id AS uuid)
              ELSE CAST(:landing_id AS uuid)
            END
            """
        ).bindparams(blog_id=BLOG_ID, landing_id=LANDING_ID)
    )

    # The blog starts with a copy of the current settings, adjusted to its
    # own domain and navigation. Admins can edit it afterwards.
    # The legacy singleton check (id = 1) must go before the copy exists.
    op.drop_constraint("ck_site_settings_singleton", "site_settings", type_="check")
    op.execute(
        sa.text(
            """
            INSERT INTO site_settings (id, site_id, content_json, updated_at)
            SELECT
              2,
              CAST(:blog_id AS uuid),
              content_json
                || jsonb_build_object(
                     'site_name', 'Ryoko — Blog',
                     'tagline', 'Notas técnicas y seguridad',
                     'description',
                     'Bitácora técnica de Ricardo Reyes Gómez: desarrollo full stack, seguridad y arquitectura.',
                     'url', 'https://blog.ryuheirg.dev',
                     'nav', '[{"label":"Blog","href":"/"},{"label":"Etiquetas","href":"/etiquetas"},{"label":"Landing","href":"https://ryuheirg.dev"}]'::jsonb
                   )
                || jsonb_build_object(
                     'seo_defaults',
                     COALESCE(content_json -> 'seo_defaults', '{}'::jsonb)
                       || jsonb_build_object(
                            'title', 'Ryoko — Blog | Notas técnicas',
                            'description',
                            'Bitácora técnica de Ricardo Reyes Gómez: desarrollo full stack, seguridad y arquitectura.',
                            'og_image', '/og/blog.png'
                          )
                   ),
              updated_at
            FROM site_settings
            WHERE site_id = CAST(:landing_id AS uuid)
            """
        ).bindparams(blog_id=BLOG_ID, landing_id=LANDING_ID)
    )

    # --- constraints -----------------------------------------------------
    op.drop_constraint("posts_slug_key", "posts", type_="unique")
    op.drop_constraint("tags_slug_key", "tags", type_="unique")
    op.drop_constraint("projects_slug_key", "projects", type_="unique")
    op.drop_constraint("redirects_from_path_key", "redirects", type_="unique")

    op.alter_column("posts", "site_id", nullable=False)
    op.alter_column("tags", "site_id", nullable=False)
    op.alter_column("projects", "site_id", nullable=False)
    op.alter_column("redirects", "site_id", nullable=False)
    op.alter_column("landing_sections", "site_id", nullable=False)

    for table in ("posts", "tags", "projects", "redirects"):
        op.create_foreign_key(
            f"fk_{table}_site_id_sites",
            table,
            "sites",
            ["site_id"],
            ["id"],
            ondelete="CASCADE" if table == "redirects" else "RESTRICT",
        )
        op.create_index(f"ix_{table}_site_id", table, ["site_id"])

    op.create_unique_constraint("uq_posts_site_slug", "posts", ["site_id", "slug"])
    op.create_unique_constraint("uq_tags_site_slug", "tags", ["site_id", "slug"])
    op.create_unique_constraint("uq_projects_site_slug", "projects", ["site_id", "slug"])
    op.create_unique_constraint("uq_redirects_site_path", "redirects", ["site_id", "from_path"])

    # landing_sections: the primary key becomes (site_id, key).
    op.drop_constraint("landing_sections_pkey", "landing_sections", type_="primary")
    op.create_primary_key(
        "pk_landing_sections_site_key", "landing_sections", ["site_id", "key"]
    )
    op.create_foreign_key(
        "fk_landing_sections_site_id_sites",
        "landing_sections",
        "sites",
        ["site_id"],
        ["id"],
        ondelete="CASCADE",
    )

    # site_settings: one row per site instead of a singleton row id=1.
    op.drop_constraint("site_settings_pkey", "site_settings", type_="primary")
    op.drop_column("site_settings", "id")
    op.alter_column("site_settings", "site_id", nullable=False)
    op.create_primary_key("pk_site_settings_site", "site_settings", ["site_id"])
    op.create_foreign_key(
        "fk_site_settings_site_id_sites",
        "site_settings",
        "sites",
        ["site_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint("fk_site_settings_site_id_sites", "site_settings", type_="foreignkey")
    op.drop_constraint("pk_site_settings_site", "site_settings", type_="primary")
    op.execute(
        sa.text("DELETE FROM site_settings WHERE site_id = CAST(:blog_id AS uuid)").bindparams(
            blog_id=BLOG_ID
        )
    )
    op.add_column("site_settings", sa.Column("id", sa.Integer(), nullable=True))
    op.execute(sa.text("UPDATE site_settings SET id = 1"))
    op.alter_column("site_settings", "id", nullable=False, server_default="1")
    op.create_primary_key("site_settings_pkey", "site_settings", ["id"])
    op.create_check_constraint("ck_site_settings_singleton", "site_settings", "id = 1")
    op.drop_column("site_settings", "site_id")

    op.drop_constraint(
        "fk_landing_sections_site_id_sites", "landing_sections", type_="foreignkey"
    )
    op.drop_constraint("pk_landing_sections_site_key", "landing_sections", type_="primary")
    op.execute(
        sa.text("DELETE FROM landing_sections WHERE site_id <> CAST(:landing_id AS uuid)").bindparams(
            landing_id=LANDING_ID
        )
    )
    op.create_primary_key("landing_sections_pkey", "landing_sections", ["key"])
    op.drop_column("landing_sections", "site_id")

    op.drop_constraint("uq_redirects_site_path", "redirects", type_="unique")
    op.drop_constraint("uq_projects_site_slug", "projects", type_="unique")
    op.drop_constraint("uq_tags_site_slug", "tags", type_="unique")
    op.drop_constraint("uq_posts_site_slug", "posts", type_="unique")
    for table in ("redirects", "projects", "tags", "posts"):
        op.drop_index(f"ix_{table}_site_id", table_name=table)
        op.drop_constraint(f"fk_{table}_site_id_sites", table, type_="foreignkey")
        op.drop_column(table, "site_id")

    op.create_unique_constraint("posts_slug_key", "posts", ["slug"])
    op.create_unique_constraint("tags_slug_key", "tags", ["slug"])
    op.create_unique_constraint("projects_slug_key", "projects", ["slug"])
    op.create_unique_constraint("redirects_from_path_key", "redirects", ["from_path"])

    op.drop_table("sites")
