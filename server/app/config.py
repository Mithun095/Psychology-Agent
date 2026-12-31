"""
Configuration and Environment Variables
Loads settings from .env file

Author: Vignesh (Backend Developer)
"""

import os

from pydantic_settings import BaseSettings
from pydantic import model_validator
from typing import List

# Absolute path to the repo-root .env, so settings load regardless of CWD
# (the backend runs from backend/, but .env lives at the repo root).
_ROOT_ENV = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    ".env",
)


class Settings(BaseSettings):
    """Application settings"""
    
    # Environment
    ENVIRONMENT: str = "development"
    
    # Database
    DATABASE_URL: str = "mongodb://localhost:27017/psychology"
    DATABASE_NAME: str = "psychology"

    # JWT Settings
    # Loaded from the JWT_SECRET env var. The default is for LOCAL DEV ONLY; the
    # validator below refuses weak/default secrets when ENVIRONMENT=production.
    JWT_SECRET: str = "dev-only-insecure-change-me"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours

    # Admin bootstrap: promote the first admin via POST /api/v1/admin/bootstrap
    # with header X-Bootstrap-Secret matching this value. Empty disables bootstrap.
    ADMIN_BOOTSTRAP_SECRET: str = ""
    
    # CORS
    CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",  # the dev server binds here; opening this address must work too
    ]
    
    # Crisis handoff ladder timings, in seconds (app/services/handoff_ladder.py). Defaults
    # follow the handoff spec; override per environment (e.g. HANDOFF_FALLBACK_S=120).
    HANDOFF_ACK_S: int = 60
    HANDOFF_FALLBACK_S: int = 180
    HANDOFF_REALERT_S: int = 120
    HANDOFF_EXPIRE_S: int = 1800
    HANDOFF_ACK_CLAIM_S: int = 180
    # A claimed chat goes back on the queue (and to Aria) when the member has waited this
    # long for a reply while the counsellor who claimed it is not connected.
    HANDOFF_CLAIM_IDLE_S: int = 90
    HANDOFF_MEDIUM_ADMIN_S: int = 900

    # App Settings
    # Handoff alerts (app/services/alerts.py). Push needs VAPID keys (generate with
    # `vapid --gen`); email needs SMTP. Unset = that channel is skipped.
    VAPID_PUBLIC_KEY: str = ""
    VAPID_PRIVATE_KEY: str = ""
    VAPID_SUBJECT: str = "mailto:admin@example.com"
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = ""
    PUBLIC_WEB_URL: str = "http://localhost:3000"

    APP_NAME: str = "Psychology Agent"
    API_V1_PREFIX: str = "/api/v1"

    @model_validator(mode="after")
    def _reject_weak_secret_in_prod(self):
        weak = {
            "",
            "dev-only-insecure-change-me",
            "your-secret-key-change-this-in-production",
            "your-super-secret-key-change-me",
            "change-me-to-a-long-random-string",  # the .env.example placeholder
        }
        if self.ENVIRONMENT == "production" and (self.JWT_SECRET in weak or len(self.JWT_SECRET) < 32):
            raise ValueError(
                "JWT_SECRET must be set to a strong, unique value when "
                "ENVIRONMENT=production (set it in your .env)."
            )
        return self

    class Config:
        env_file = _ROOT_ENV
        case_sensitive = True
        extra = "ignore"  # ignore agent-only keys (GROQ_*, PINECONE_*, ...) in the shared .env


# Global settings instance
settings = Settings()


