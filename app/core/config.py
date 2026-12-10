# The following file was generated with the assistance of VT ARC LLM: GLM-5.3-thinking-high.
# Application settings loaded from environment variables / .env via pydantic-settings (database, Auth0, assistant bot, ML engine, CORS).

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    database_url: str
    llama_cloud_api_key: str
    auth0_domain: str = Field(validation_alias="AUTH0_DOMAIN")
    auth0_audience: str = Field(validation_alias="AUTH0_AUDIENCE")
    auth0_algorithms: list[str] = ["RS256"]
    # MeSquareAssistantBot streaming endpoint. Points at the local bot in
    # development; set ASSISTANT_BOT_URL in the deployed environments.
    assistant_bot_url: str = Field(
        default="http://localhost:8001/internal/v1/chat/stream",
        validation_alias="ASSISTANT_BOT_URL",
    )
    assistant_bot_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("ASSISTANT_BOT_API_KEY", "INTERNAL_API_KEY"),
    )
    ml_engine_url: str = Field(
        default="http://localhost:8000",
        validation_alias="ML_ENGINE_URL",
    )
    ml_engine_timeout_seconds: float = Field(
        default=15.0,
        validation_alias="ML_ENGINE_TIMEOUT_SECONDS",
    )
    cors_origins: str = Field(
        default="http://localhost:8081",
        validation_alias="CORS_ORIGINS",
    )

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS_ORIGINS into a clean list."""
        origins = [
            origin.strip().rstrip("/")
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]
        return origins or ["http://localhost:8081"]

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("auth0_domain")
    @classmethod
    def validate_auth0_domain(cls, value: str) -> str:
        domain = value.strip().rstrip("/")
        if not domain or domain.lower() in {"null", "none"}:
            raise ValueError("AUTH0_DOMAIN must be set to your Auth0 tenant domain.")
        if "://" in domain:
            raise ValueError("AUTH0_DOMAIN must not include a URL scheme.")
        return domain

    @field_validator("auth0_audience")
    @classmethod
    def validate_auth0_audience(cls, value: str) -> str:
        # Normalize: the token's `aud` claim must match this value exactly
        # (PyJWT uses strict string comparison), so strip any trailing slash
        # that would silently break audience validation.
        audience = value.strip().rstrip("/")
        if not audience or audience.lower() in {"null", "none"}:
            raise ValueError("AUTH0_AUDIENCE must be set to your Auth0 API identifier.")
        return audience


settings = Settings()