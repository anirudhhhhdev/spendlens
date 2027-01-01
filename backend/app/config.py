import logging
import secrets
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "SpendLens"
    mongo_uri: str = "mongodb://127.0.0.1:27017"
    mongo_db: str = "spendlens"
    jwt_secret: str = "change-me-in-production"  # noqa: S105 - a placeholder that production refuses
    jwt_expire_minutes: int = 60 * 24 * 7
    jwt_ephemeral: bool = False  # set at startup when a random development secret is in use
    cors_origins: str = "http://localhost:5174,http://127.0.0.1:5174"
    # Full path to tesseract.exe on Windows if it is not on PATH,
    # e.g. C:\Program Files\Tesseract-OCR\tesseract.exe
    tesseract_cmd: str = ""
    ocr_timeout_s: float = 30             # per Tesseract run
    max_upload_mb: int = 8
    # rebuild the category model in the background when the saved one can't be loaded
    auto_rebuild_model: bool = True
    # comma-separated emails that see the details of GET /api/health
    admin_emails: str = ""
    # development | production. Production refuses to start with a placeholder JWT secret.
    env: str = "development"
    login_max_attempts: int = 10          # failed sign-ins per email+IP within the window below
    login_window_seconds: int = 300
    login_backoff_free: int = 5           # failed sign-ins per email (any IP) before a delay starts
    login_backoff_cap_seconds: int = 60   # the delay doubles per failure up to this
    login_backoff_ttl_seconds: int = 900  # failures older than this are forgotten
    register_per_ip_per_hour: int = 5
    scan_per_user_per_hour: int = 30      # OCR is CPU-heavy on a fraction of a CPU
    scan_per_ip_per_hour: int = 60        # generous: web traffic arrives from shared Vercel addresses
    suggest_per_user_per_hour: int = 300
    suggest_per_ip_per_hour: int = 1200
    # Proxies in front of the API that append to X-Forwarded-For (Render = 1). None = 1 in production,
    # 0 (ignore forwarded headers) in development.
    trusted_proxy_hops: int | None = None
    # password reset by email: off until both are set (docs/DEPLOYMENT.md, "Password reset emails")
    brevo_api_key: str = ""
    mail_from: str = ""                   # a sender address verified at Brevo
    site_url: str = ""                    # the website, for links in emails; empty = the first CORS origin
    reset_per_email_per_hour: int = 3
    reset_per_ip_per_hour: int = 30       # generous: web traffic arrives from shared Vercel addresses
    reset_emails_per_day: int = 120       # a reset can send two emails; Brevo's free plan allows 300 a day
    photo_quota_mb: int = 50              # receipt photos per account; scans still work when it is full
    demo_reset_hours: float = 12           # the shared demo account is rebuilt when older than this
    demo_writes_per_hour: int = 30        # new expenses + scans in the demo account, all visitors together
    demo_max_photos: int = 10             # uploaded photos kept in the demo account
    orphan_receipt_hours: int = 24        # unsaved scans older than this are deleted
    model_path: str = str(BACKEND_DIR / "ml" / "artifacts" / "category_model.joblib")

    @property
    def public_url(self) -> str:
        """Never taken from the request: a forged Host header could put an attacker's site in the email."""
        return (self.site_url or self.cors_origins.split(",")[0]).strip().rstrip("/")

    @property
    def proxy_hops(self) -> int:
        if self.trusted_proxy_hops is not None:
            return max(0, self.trusted_proxy_hops)
        return 1 if self.env.lower() == "production" else 0


PLACEHOLDER_SECRETS = {
    "", "secret", "changeme", "change-me", "change-me-in-production",
    "replace-with-a-long-random-string", "replace-with-a-long-random-string-at-least-32-chars",
}


class InsecureSecretError(RuntimeError):
    pass


def check_jwt_secret(s: Settings) -> Settings:
    """Refuse a placeholder / short JWT secret in production; in development use a random one for this
    process (tokens stop working after a restart) and say so loudly."""
    if s.jwt_secret not in PLACEHOLDER_SECRETS and len(s.jwt_secret) >= 32:
        return s
    if s.env.lower() == "production":
        raise InsecureSecretError(
            "JWT_SECRET is a placeholder or shorter than 32 characters. Generate one with "
            "python -c \"import secrets; print(secrets.token_urlsafe(48))\" and put it in backend/.env")
    logging.getLogger("spendlens").warning(
        "JWT_SECRET is not set to a real secret - using a random one for this run (sessions end on restart). "
        "Set JWT_SECRET in backend/.env.")
    s.jwt_secret = secrets.token_urlsafe(48)
    s.jwt_ephemeral = True
    return s


@lru_cache
def get_settings() -> Settings:
    return check_jwt_secret(Settings())
