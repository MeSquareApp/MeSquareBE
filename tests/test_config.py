"""Tests for application configuration helpers."""

from app.core.config import Settings


def test_cors_origins_list_parses_comma_separated_origins():
    cfg = Settings(
        database_url="postgresql+asyncpg://u:p@localhost:5432/db",
        llama_cloud_api_key="test-key",
        AUTH0_DOMAIN="tenant.us.auth0.com",
        AUTH0_AUDIENCE="https://api.example.com",
        CORS_ORIGINS="http://localhost:8081, https://app.mesquared.com/ ",
    )
    assert cfg.cors_origins_list == [
        "http://localhost:8081",
        "https://app.mesquared.com",
    ]


def test_cors_origins_list_defaults_to_local_dev():
    cfg = Settings(
        database_url="postgresql+asyncpg://u:p@localhost:5432/db",
        llama_cloud_api_key="test-key",
        AUTH0_DOMAIN="tenant.us.auth0.com",
        AUTH0_AUDIENCE="https://api.example.com",
    )
    assert cfg.cors_origins_list == ["http://localhost:8081"]
