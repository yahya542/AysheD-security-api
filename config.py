from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    database_url: str = Field(
        default=f"sqlite+aiosqlite:///{BASE_DIR / 'ayshed_auth.db'}",
        alias="DATABASE_URL",
    )

    # JWT
    secret_key: str = Field(
        default="your-super-secret-key-change-in-production-min-32-chars",
        alias="SECRET_KEY",
    )
    algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    access_token_expire_minutes: int = Field(default=30, alias="ACCESS_TOKEN_EXPIRE_MINUTES")

    # Server
    host: str = Field(default="0.0.0.0", alias="HOST")
    port: int = Field(default=8001, alias="PORT")

    # Security
    bcrypt_rounds: int = Field(default=12, alias="BCRYPT_ROUNDS")
    cors_origins: str = Field(
        default="http://localhost:8081,http://127.0.0.1:8081,http://localhost:19006,http://127.0.0.1:19006",
        alias="CORS_ORIGINS",
        description="Comma-separated list of allowed CORS origins",
    )

    # Fail2ban log path
    fail2ban_log_path: str = Field(default="/var/log/fail2ban.log", alias="FAIL2BAN_LOG_PATH")

    # UFW log path
    ufw_log_path: str = Field(default="/var/log/ufw.log", alias="UFW_LOG_PATH")

    # Account lockout
    max_login_attempts: int = Field(default=5, alias="MAX_LOGIN_ATTEMPTS")
    lockout_duration_minutes: int = Field(default=1, alias="LOCKOUT_DURATION_MINUTES")

    # Progressive delay
    BASE_DELAY_SECONDS: int = Field(default=5, alias="BASE_DELAY_SECONDS")
    THRESHOLD_FAILURES: int = Field(default=3, alias="THRESHOLD_FAILURES")
    MAX_DELAY_SECONDS: int = Field(default=60, alias="MAX_DELAY_SECONDS")
    THRESHOLD_WINDOW_MINUTES: int = Field(default=15, alias="THRESHOLD_WINDOW_MINUTES")


settings = Settings()