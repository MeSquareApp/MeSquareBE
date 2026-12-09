# The following file was generated with the assistance of VT ARC LLM: GLM-5.3-thinking-high.
# Unit tests for the ML Engine HTTP client and its configuration settings.

"""Unit tests for MLEngineClient and ML Engine configuration settings."""

import os

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://u:p@localhost:5432/db")
os.environ.setdefault("LLAMA_CLOUD_API_KEY", "test-key")
os.environ.setdefault("AUTH0_DOMAIN", "tenant.us.auth0.com")
os.environ.setdefault("AUTH0_AUDIENCE", "https://api.example.com")

from app.core.config import Settings, settings
from app.services import ml_engine_client
from app.services.ml_engine_client import MLEngineClient


def test_settings_ml_engine_defaults(monkeypatch):
    monkeypatch.delenv("ML_ENGINE_URL", raising=False)
    monkeypatch.delenv("ML_ENGINE_TIMEOUT_SECONDS", raising=False)

    cfg = Settings(_env_file=None)

    assert cfg.ml_engine_url == "http://localhost:8000"
    assert cfg.ml_engine_timeout_seconds == 15.0


def test_settings_ml_engine_env_overrides(monkeypatch):
    monkeypatch.setenv("ML_ENGINE_URL", "https://ml.example.com/")
    monkeypatch.setenv("ML_ENGINE_TIMEOUT_SECONDS", "30.5")

    cfg = Settings(_env_file=None)

    assert cfg.ml_engine_url == "https://ml.example.com/"
    assert cfg.ml_engine_timeout_seconds == 30.5


def test_ml_engine_client_initializes_from_settings():
    client = MLEngineClient()

    assert client._base_url == settings.ml_engine_url.rstrip("/")
    assert client._timeout == settings.ml_engine_timeout_seconds


def test_ml_engine_client_strips_trailing_slashes_on_base_url(monkeypatch):
    monkeypatch.setattr(ml_engine_client.settings, "ml_engine_url", "https://ml.example.com///")
    monkeypatch.setattr(ml_engine_client.settings, "ml_engine_timeout_seconds", 25.0)

    from_settings = MLEngineClient()
    assert from_settings._base_url == "https://ml.example.com"
    assert from_settings._timeout == 25.0

    explicit = MLEngineClient(base_url="http://127.0.0.1:9000/", timeout_seconds=5.0)
    assert explicit._base_url == "http://127.0.0.1:9000"
    assert explicit._timeout == 5.0
