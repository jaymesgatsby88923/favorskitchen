"""Environment-based configuration.

Every credential comes from environment variables (or a local, git-ignored
`.env` file). Secrets are typed as `SecretStr` so they are never printed by
accident in logs, tracebacks or `repr()` output.
"""

from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # General
    environment: str = "development"
    log_level: str = "INFO"

    # Meta WhatsApp Cloud API
    whatsapp_access_token: SecretStr
    whatsapp_phone_number_id: str
    whatsapp_business_account_id: str
    whatsapp_verify_token: SecretStr
    whatsapp_app_secret: SecretStr
    whatsapp_api_version: str = "v23.0"
    whatsapp_graph_base_url: str = "https://graph.facebook.com"
    whatsapp_request_timeout_seconds: float = 10.0

    # Supabase
    supabase_url: str
    supabase_service_role_key: SecretStr

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    def secret_values(self) -> list[str]:
        """All secret values, so the log formatter can scrub them."""
        return [
            self.whatsapp_access_token.get_secret_value(),
            self.whatsapp_verify_token.get_secret_value(),
            self.whatsapp_app_secret.get_secret_value(),
            self.supabase_service_role_key.get_secret_value(),
        ]


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # values come from the environment
