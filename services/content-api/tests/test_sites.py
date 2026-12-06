from __future__ import annotations

import uuid

from fastapi.testclient import TestClient


def test_public_sites_are_independent(client: TestClient, public_headers: dict[str, str]) -> None:
    sites = client.get("/v1/public/sites", headers=public_headers)
    assert sites.status_code == 200
    assert [site["slug"] for site in sites.json()["data"]] == ["landing", "blog"]
    assert all(site["is_active"] for site in sites.json()["data"])

    blog_settings = client.get("/v1/public/sites/blog/site", headers=public_headers)
    assert blog_settings.status_code == 200
    assert blog_settings.json()["data"]["url"] == "https://blog.ryuheirg.dev"

    landing_settings = client.get("/v1/public/sites/landing/site", headers=public_headers)
    assert landing_settings.status_code == 200
    assert landing_settings.json()["data"]["url"] == "https://ryuheirg.dev"

    blog_posts = client.get("/v1/public/sites/blog/posts", headers=public_headers)
    assert blog_posts.status_code == 200
    assert blog_posts.json()["meta"]["total"] == 3
    landing_posts = client.get("/v1/public/sites/landing/posts", headers=public_headers)
    assert landing_posts.status_code == 200
    assert landing_posts.json()["meta"]["total"] == 0

    landing_projects = client.get("/v1/public/sites/landing/projects", headers=public_headers)
    assert landing_projects.status_code == 200
    assert landing_projects.json()["meta"]["total"] == 3
    assert {project["slug"] for project in landing_projects.json()["data"]} == {
        "frame-data-bayes",
        "event-manager-vite",
        "api-rest-cyber-linkuei",
    }
    blog_projects = client.get("/v1/public/sites/blog/projects", headers=public_headers)
    assert blog_projects.status_code == 200
    assert blog_projects.json()["meta"]["total"] == 3
    assert {project["slug"] for project in blog_projects.json()["data"]} == {
        "frame-data-bayes",
        "secureup",
        "vaca-cubica",
    }

    assert client.get("/v1/public/sites/blog/tags", headers=public_headers).json()["data"] != []
    assert client.get("/v1/public/sites/landing/tags", headers=public_headers).json()["data"] == []

    # Each product owns its landing document and projects.
    assert client.get("/v1/public/sites/blog/landing", headers=public_headers).status_code == 200
    assert client.get("/v1/public/sites/landing/landing", headers=public_headers).status_code == 200


def test_legacy_aliases_keep_returning_the_same_content(
    client: TestClient, public_headers: dict[str, str]
) -> None:
    legacy_posts = client.get("/v1/public/posts", headers=public_headers)
    scoped_posts = client.get("/v1/public/sites/blog/posts", headers=public_headers)
    assert legacy_posts.json() == scoped_posts.json()

    legacy_projects = client.get("/v1/public/projects", headers=public_headers)
    scoped_projects = client.get("/v1/public/sites/landing/projects", headers=public_headers)
    assert legacy_projects.json() == scoped_projects.json()

    legacy_site = client.get("/v1/public/site", headers=public_headers)
    scoped_site = client.get("/v1/public/sites/landing/site", headers=public_headers)
    assert legacy_site.json() == scoped_site.json()


def test_admin_slugs_are_unique_per_site(
    client: TestClient,
    admin_headers: dict[str, str],
    public_headers: dict[str, str],
) -> None:
    landing_total = client.get("/v1/admin/posts?site=landing", headers=admin_headers).json()[
        "meta"
    ]["total"]
    assert landing_total == 0

    slug = f"post-compartido-{uuid.uuid4().hex[:8]}"
    payload = {
        "title": "Post compartido",
        "slug": slug,
        "excerpt": "Mismo slug en dos sitios.",
        "content_md": "## Contenido",
    }
    landing = client.post("/v1/admin/posts?site=landing", headers=admin_headers, json=payload)
    assert landing.status_code == 201, landing.text
    blog = client.post("/v1/admin/posts?site=blog", headers=admin_headers, json=payload)
    assert blog.status_code == 201, blog.text
    assert landing.json()["data"]["id"] != blog.json()["data"]["id"]

    duplicate = client.post("/v1/admin/posts?site=landing", headers=admin_headers, json=payload)
    assert duplicate.status_code == 422

    # Both sites can publish the same slug; public reads stay isolated.
    for site, created in (("landing", landing), ("blog", blog)):
        published = client.post(
            f"/v1/admin/posts/{created.json()['data']['id']}/publish?site={site}",
            headers=admin_headers,
        )
        assert published.status_code == 200, published.text

    visible_landing = client.get(f"/v1/public/sites/landing/posts/{slug}", headers=public_headers)
    visible_blog = client.get(f"/v1/public/sites/blog/posts/{slug}", headers=public_headers)
    assert visible_landing.status_code == 200
    assert visible_blog.status_code == 200
    assert visible_landing.json()["data"]["id"] == landing.json()["data"]["id"]
    assert visible_blog.json()["data"]["id"] == blog.json()["data"]["id"]

    client.delete(
        f"/v1/admin/posts/{landing.json()['data']['id']}?site=landing",
        headers=admin_headers,
    )
    client.delete(
        f"/v1/admin/posts/{blog.json()['data']['id']}?site=blog",
        headers=admin_headers,
    )


def test_admin_tags_are_scoped_per_site(client: TestClient, admin_headers: dict[str, str]) -> None:
    slug = f"tag-compartido-{uuid.uuid4().hex[:8]}"
    payload = {"name": "Tag compartido", "slug": slug}
    landing = client.post("/v1/admin/tags?site=landing", headers=admin_headers, json=payload)
    assert landing.status_code == 201, landing.text
    blog = client.post("/v1/admin/tags?site=blog", headers=admin_headers, json=payload)
    assert blog.status_code == 201, blog.text
    assert landing.json()["data"]["id"] != blog.json()["data"]["id"]

    landing_tags = client.get("/v1/admin/tags?site=landing", headers=admin_headers)
    blog_tags = client.get("/v1/admin/tags?site=blog", headers=admin_headers)
    assert [tag["slug"] for tag in landing_tags.json()["data"]] == [slug]
    assert slug in {tag["slug"] for tag in blog_tags.json()["data"]}

    assert (
        client.delete(
            f"/v1/admin/tags/{landing.json()['data']['id']}?site=landing",
            headers=admin_headers,
        ).status_code
        == 204
    )
    assert (
        client.delete(
            f"/v1/admin/tags/{blog.json()['data']['id']}?site=blog",
            headers=admin_headers,
        ).status_code
        == 204
    )


def test_unknown_site_returns_404(client: TestClient, public_headers: dict[str, str]) -> None:
    response = client.get("/v1/public/sites/inexistente/posts", headers=public_headers)
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
