from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str
    jwt_secret: SecretStr = Field(min_length=32)
    access_minutes: int = Field(default=15, gt=0)
    refresh_days: int = Field(default=7, gt=0)
    cors_origins: list[str] = []
    weather_url: str = "https://api.open-meteo.com/v1/forecast"
    s3_endpoint: str
    s3_bucket: str
    s3_access_key: str
    s3_secret_key: SecretStr = Field(min_length=8)
    s3_region: str = "us-east-1"


@lru_cache
def settings() -> Settings:
    return Settings()
