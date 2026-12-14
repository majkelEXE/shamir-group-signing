"""Server configuration loaded from environment variables and server/.env."""

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

SERVER_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=SERVER_DIR / ".env",
        env_prefix="SSS_",
        extra="ignore",
    )

    database_path: Path = SERVER_DIR / "server.db"
    jwt_secret: str = Field(min_length=32)
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    jwt_expire_minutes: int = Field(default=60, gt=0)
    key_creation_timeout_seconds: int = Field(default=120, gt=0)
    seed_password: str
    host: str = "0.0.0.0"
    port: int = 8000
    tls_certfile: Path = SERVER_DIR / "certs" / "server.crt"
    tls_keyfile: Path = SERVER_DIR / "certs" / "server.key"


settings = Settings()
