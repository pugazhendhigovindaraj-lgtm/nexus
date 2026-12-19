from pydantic_settings import BaseSettings
from typing import List


class Settings(BaseSettings):
    APP_NAME: str = "NEXUS — Financial Network Intelligence"
    ENVIRONMENT: str = "development"
    DATABASE_URL: str = "sqlite:///./nexus.db"
    JWT_SECRET_KEY: str = "dev-only-change-in-production-secret-key"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 120
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    RISK_MEDIUM_THRESHOLD: int = 30
    RISK_HIGH_THRESHOLD: int = 60
    RISK_CRITICAL_THRESHOLD: int = 80

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
