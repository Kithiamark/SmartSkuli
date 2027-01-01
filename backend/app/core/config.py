from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Look for .env in backend/ first, then repo root
_BACKEND_DIR = Path(__file__).resolve().parents[2]
_ROOT_DIR = _BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(_ROOT_DIR / ".env", _BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "SmartSkuli"
    environment: str = "development"
    debug: bool = True

    # Database URLs
    database_url: str = (
        "postgresql+asyncpg://smartskuli_app:smartskuli_app_pass@localhost:5432/smartskuli"
    )
    migration_database_url: str = (
        "postgresql+asyncpg://smartskuli:smartskuli_dev_pass@localhost:5432/smartskuli"
    )

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Auth & JWT
    jwt_secret_key: str = "dev-only-change-me-in-production-use-64-random-chars-smartskuli"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 14
    refresh_cookie_name: str = "smartskuli_refresh_token"
    cookie_secure: bool = False
    cookie_samesite: str = "lax"

    # Encryption key for per-school M-Pesa Daraja secrets
    credentials_encryption_key: str = ""

    # WhatsApp Business Cloud API (falls back to `sandbox_mock` locally)
    whatsapp_provider_mode: str = "sandbox_mock"
    whatsapp_api_version: str = "v21.0"
    whatsapp_phone_number_id: str = ""
    whatsapp_access_token: str = ""

    # Payment Adapters (M-Pesa Daraja & Visa Card — default `sandbox_mock` locally)
    mpesa_default_mode: str = "sandbox_mock"
    mpesa_callback_base_url: str = "http://localhost:8000"
    visa_gateway_mode: str = "sandbox_mock"
    visa_gateway_url: str = ""

    # CORS
    cors_origins: str = "http://localhost:5173"
    cors_origin_regex: str = ""

    # Initial Platform SuperAdmin Seeder
    seed_admin_email: str = "admin@smartskuli.com"
    seed_admin_password: str = "ChangeMe123!"
    seed_admin_name: str = "SmartSkuli SuperAdmin"

    # Platform admin school-data access: always enforced in production; toggleable in dev/tests
    require_platform_support_grant: bool = False

    @property
    def is_production(self) -> bool:
        return self.environment.strip().lower() == "production"

    def validate_production_settings(self) -> None:
        """Fail fast on live production deployments if insecure defaults or mock gateways remain."""
        if not self.is_production:
            return
        errors: list[str] = []
        if "dev-only" in self.jwt_secret_key or len(self.jwt_secret_key.strip()) < 32:
            errors.append("JWT_SECRET_KEY must be a strong secret (32+ chars) in production")
        if not self.credentials_encryption_key.strip():
            errors.append("CREDENTIALS_ENCRYPTION_KEY is required in production")
        if self.mpesa_default_mode.strip().lower() == "sandbox_mock":
            errors.append(
                "MPESA_DEFAULT_MODE cannot be 'sandbox_mock' in production; "
                "configure Daraja live credentials"
            )
        if self.visa_gateway_mode.strip().lower() == "sandbox_mock":
            errors.append(
                "VISA_GATEWAY_MODE cannot be 'sandbox_mock' in production; configure a live gateway"
            )
        if self.seed_admin_password in {"ChangeMe123!", "DemoPass123!", "Password123!"}:
            errors.append("SEED_ADMIN_PASSWORD cannot use a default seed password in production")
        if errors:
            raise RuntimeError("Production security validation failed: " + "; ".join(errors))

    @field_validator("cookie_samesite")
    @classmethod
    def validate_samesite(cls, value: str) -> str:
        lowered = value.lower()
        if lowered not in {"lax", "strict", "none"}:
            raise ValueError("cookie_samesite must be one of: lax, strict, none")
        return lowered

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
