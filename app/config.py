from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── Neon PostgreSQL ───────────────────────────────────────
    DATABASE_URL: str = (
        "postgresql+asyncpg://neondb_owner:npg_o2fHdGPZ5EQs"
        "@ep-round-darkness-aqyuf7wm.c-8.us-east-1.aws.neon.tech"
        "/neondb?sslmode=require"
    )

    # ── Security ──────────────────────────────────────────────
    SECRET_KEY: str  = "gtech-super-secret-change-me-64chars-xxxxxxxxxxxxxxxxxxxx"
    ALGORITHM:  str  = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 10080   # 7 days

    # ── Admin (Developer Console) ─────────────────────────────
    ADMIN_USERNAME: str = "alaa_gtech"
    ADMIN_PASSWORD: str = "G-TECH@2026!"

    # ── Server ────────────────────────────────────────────────
    HOST:  str  = "0.0.0.0"
    PORT:  int  = 8000
    DEBUG: bool = False

    # ── Kill Switch ───────────────────────────────────────────
    KILL_SWITCH_ACTIVE: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
