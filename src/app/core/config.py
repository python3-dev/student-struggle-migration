from typing import Any, Literal

from pydantic import AnyHttpUrl, PostgresDsn, computed_field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application Settings management using Pydantic V2.

    Loads configuration from environment variables.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_ignore_empty=True,
        extra="ignore",
    )

    PROJECT_NAME: str = "StudentStruggle.in"
    URL: str = "studentstruggle.in"
    ENVIRONMENT: Literal["test", "local", "staging", "production"] = "local"
    API_V1_STR: str = "/api/v1"

    POSTGRES_SERVER: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "cms_user"
    POSTGRES_PASSWORD: str = "secure_dev_password"
    POSTGRES_DB: str = "cms_db"

    # Database Performance Tuning
    DB_POOL_SIZE: int = 20  # High pool size for high concurrency (Scalability)
    DB_MAX_OVERFLOW: int = 10  # Allow extra burst connections (Robustness)
    DB_POOL_RECYCLE: int = (
        3600  # Recycle connections every hour to prevent stale sockets (Stability)
    )

    # Security
    SECRET_KEY: str  # Field is required, app will crash if .env is missing
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    BACKEND_CORS_ORIGINS: list[AnyHttpUrl] = []

    # Analytics Configuration (Public IDs)
    ANALYTICS_GA_ID: str | None = None  # Google Analytics Measurement ID
    ANALYTICS_CHARTBEAT_UID: str | None = None
    ANALYTICS_PARSELY_APIKEY: str | None = None

    OPENAI_API_KEY: str | None = None
    OPENAI_MODEL: str = "gpt-3.5-turbo"

    @field_validator("BACKEND_CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Any) -> list[str] | str:
        if isinstance(v, str) and not v.startswith("["):
            return [i.strip() for i in v.split(",")]
        elif isinstance(v, (list, str)):
            return v
        raise ValueError(v)

    @computed_field  # type: ignore
    @property
    def SQLALCHEMY_DATABASE_URI(self) -> PostgresDsn:
        """
        Constructs the Postgres DSN.
        Using computed_field ensures this updates if individual components change.
        """
        return PostgresDsn.build(
            scheme="postgresql+asyncpg",
            username=self.POSTGRES_USER,
            password=self.POSTGRES_PASSWORD,
            host=self.POSTGRES_SERVER,
            port=self.POSTGRES_PORT,
            path=self.POSTGRES_DB,
        )


settings = Settings()
