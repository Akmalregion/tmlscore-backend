"""Application settings loaded from environment variables and the .env file."""

from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Known placeholder values that must never be used as the production secret.
PLACEHOLDER_SECRET_KEYS = frozenset(
    {
        "change_this_to_a_long_random_secret_key",
        "replace_with_a_long_random_secret_key",
        "",
    }
)


class Settings(BaseSettings):
    """Central configuration for the TMLScore platform.

    Values are read from the environment first, then from a local ``.env``
    file located in the project root. ``extra="ignore"`` keeps the loader
    resilient to unrelated environment variables.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Application ---
    APP_NAME: str = "TMLScore API"
    APP_ENV: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"
    LOG_LEVEL: str = "INFO"

    # --- Security / auth ---
    SECRET_KEY: str = "change_this_to_a_long_random_secret_key"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30

    # --- Public-launch flags (Phase 7) ---
    # Demo accounts (@demo.uz) and the one-click demo chips are dev/eval only.
    # Production deployments must set DEMO_MODE=false; the SPA then hides the
    # demo chips and scripts refuse to seed demo accounts in production.
    DEMO_MODE: bool = True
    # Passport collection gate. v1 public-launch policy is "do not collect real
    # passport data": with COLLECT_PASSPORT=false the API refuses to store a
    # passport number and the register UI stops asking for one. The default
    # stays True so the existing closed-beta behaviour is unchanged.
    COLLECT_PASSPORT: bool = True

    # Fernet key (urlsafe-base64 32-byte) for passport encryption at rest.
    # Empty is OK in development when no ciphertext is stored. Production
    # requires a real key (validated below). Generate with:
    #   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    PII_ENCRYPTION_KEY: str = ""

    # --- Email verification / password reset ---
    EMAIL_VERIFY_TOKEN_EXPIRE_MINUTES: int = 1440  # 24 hours
    PASSWORD_RESET_TOKEN_EXPIRE_MINUTES: int = 60  # 1 hour

    # --- Rate limiting (Redis-backed) ---
    # Dev/test: fail-open when Redis/store errors so local work is not blocked.
    # Production: fail-closed (HTTP 503) — see app/core/rate_limit.py.
    RATE_LIMIT_LOGIN_IP_LIMIT: int = 20
    RATE_LIMIT_LOGIN_IP_WINDOW: int = 300
    RATE_LIMIT_LOGIN_EMAIL_LIMIT: int = 5
    RATE_LIMIT_LOGIN_EMAIL_WINDOW: int = 300
    RATE_LIMIT_REGISTER_LIMIT: int = 5
    RATE_LIMIT_REGISTER_WINDOW: int = 3600
    RATE_LIMIT_FORGOT_PASSWORD_LIMIT: int = 5
    RATE_LIMIT_FORGOT_PASSWORD_WINDOW: int = 900

    # --- Database ---
    DATABASE_URL: str = ""
    DB_ECHO: bool = False

    # --- Redis ---
    REDIS_URL: str = "redis://localhost:6379/0"

    # --- CORS ---
    # Explicit origins only. Never use ["*"] in production/beta — the UI is a
    # SPA served from the same origin, so the defaults cover local dev.
    CORS_ORIGINS: list[str] = ["http://localhost:3000", "http://localhost:8000"]

    # --- Closed beta support contact (docs + user guide) ---
    SUPPORT_EMAIL: str = ""

    # --- Uploads ---
    UPLOAD_DIR: str = "uploads"
    MAX_UPLOAD_SIZE_MB: int = 10

    # --- Zakat calculator ---
    # Reference gold price in UZS per gram used to compute the 85g nisab.
    # Overridable via the GOLD_PRICE_UZS_PER_GRAM environment variable.
    GOLD_PRICE_UZS_PER_GRAM: int = 1_200_000

    # --- ML pipeline ---
    # Directory where trained model artifacts (joblib files) are stored.
    ML_MODEL_DIR: str = "ml_artifacts"

    # --- Telegram Bot (Admin monitoring & alerts) ---
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_ADMIN_CHAT_IDS: list[int] = []  # Comma-separated list of admin chat IDs
    TELEGRAM_WEBHOOK_URL: str = ""  # Optional: for webhook mode (production)
    TELEGRAM_WEBHOOK_PATH: str = "/webhook/telegram"
    TELEGRAM_WEBHOOK_SECRET: str = ""  # Optional secret for webhook validation

    # Drift monitoring schedule
    DRIFT_CHECK_INTERVAL_HOURS: int = 6  # How often to check for drift
    DRIFT_PSI_ACTION_THRESHOLD: float = 0.25
    DRIFT_PSI_MONITOR_THRESHOLD: float = 0.1


    @model_validator(mode="after")
    def _reject_placeholder_secret_in_production(self) -> "Settings":
        """Fail fast when production runs with a placeholder or short secret.

        The default value is convenient for local development only. Running
        ``APP_ENV=production`` with it would mint trivially forgeable JWTs, so
        the process refuses to start instead.
        """
        if self.APP_ENV == "production":
            key = self.SECRET_KEY or ""
            if key in PLACEHOLDER_SECRET_KEYS or len(key) < 32:
                raise ValueError(
                    "APP_ENV=production requires a real SECRET_KEY "
                    "(32+ random chars). Generate one with: "
                    'python -c "import secrets; print(secrets.token_urlsafe(64))"'
                )
            pii = (self.PII_ENCRYPTION_KEY or "").strip()
            if not pii:
                raise ValueError(
                    "APP_ENV=production requires PII_ENCRYPTION_KEY "
                    "(Fernet urlsafe-base64 32-byte key). Generate one with: "
                    'python -c "from cryptography.fernet import Fernet; '
                    'print(Fernet.generate_key().decode())"'
                )
            # Validate the key is a usable Fernet key without logging it.
            try:
                from cryptography.fernet import Fernet

                Fernet(pii.encode("ascii") if isinstance(pii, str) else pii)
            except Exception as exc:  # noqa: BLE001 - surface as settings error
                raise ValueError(
                    "APP_ENV=production requires a valid Fernet PII_ENCRYPTION_KEY"
                ) from exc
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached singleton instance of the application settings."""
    return Settings()



settings = get_settings()

