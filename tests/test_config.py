# The following file was generated with the assistance of VT ARC LLM: GLM-5.3-thinking-high.
# Tests for application configuration helpers (CORS origin parsing, bot settings).

"""Tests for application configuration helpers."""

from app.core.config import Settings
from app.services import assistant_bot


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


def test_internal_api_key_alias_and_bot_header(monkeypatch):
    cfg = Settings(
        database_url="postgresql+asyncpg://u:p@localhost:5432/db",
        llama_cloud_api_key="test-key",
        AUTH0_DOMAIN="tenant.us.auth0.com",
        AUTH0_AUDIENCE="https://api.example.com",
        INTERNAL_API_KEY="secret-internal-key",
    )
    assert cfg.assistant_bot_api_key == "secret-internal-key"

    monkeypatch.setattr(assistant_bot.settings, "assistant_bot_api_key", "secret-internal-key")
    assert assistant_bot._bot_headers() == {
        "Accept": "text/event-stream",
        "X-Internal-API-Key": "secret-internal-key",
    }
