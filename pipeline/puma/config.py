from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPOSITORY = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PUMA_", env_file=(str(REPOSITORY / ".env"), ".env"), extra="ignore"
    )

    data_dir: Path = REPOSITORY / "data"
    api_base_url: str = ""
    api_key: SecretStr = SecretStr("")
    model: str = ""
    api_timeout_seconds: float = Field(default=90, ge=1, le=120)
    api_retries: int = Field(default=1, ge=0, le=2)
    max_output_tokens: int = Field(default=1200, ge=128, le=4096)
    max_image_bytes: int = 10 * 1024 * 1024
    max_concurrent_requests: int = Field(default=2, ge=1, le=8)

    @property
    def provider_configured(self) -> bool:
        return bool(self.api_base_url and self.model and self.api_key.get_secret_value())


@lru_cache
def get_settings() -> Settings:
    return Settings()
