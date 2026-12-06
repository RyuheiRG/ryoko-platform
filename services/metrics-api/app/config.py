from __future__ import annotations

from typing import Literal

from pydantic import Field, SecretStr

from ryoko_common.settings import CommonSettings


class Settings(CommonSettings):
    database_url: str
    # Legacy single-site key. Kept for backwards compatibility.
    site_id: str = "ryoko"
    site_key: str = Field(min_length=8)
    # Product -> public read key: "landing=key1,blog=key2".
    site_keys: str = ""
    ip_hash_salt: SecretStr
    retention_days: int = 90
    cors_origins: str = (
        "https://ryuheirg.dev,"
        "https://www.ryuheirg.dev,"
        "https://blog.ryuheirg.dev,"
        "https://cms.ryuheirg.dev,"
        "https://ryuheirg.github.io,"
        "http://localhost:4321,"
        "http://localhost:5173"
    )
    environment: Literal["local", "staging", "production"] = "local"
    seed_demo_events: bool = False

    @property
    def site_key_map(self) -> dict[str, str]:
        mapping: dict[str, str] = {}
        for entry in self.site_keys.split(","):
            slug, separator, key = entry.partition("=")
            if separator and slug.strip() and key.strip():
                mapping[slug.strip()] = key.strip()
        return mapping


settings = Settings()
