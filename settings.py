"""All configuration comes from environment variables (see .env.example)."""
import logging
import os
import secrets
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import URL

load_dotenv()
log = logging.getLogger("portfolio")

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
# Uploaded images and the resume PDF live here. On a host with temporary disks (e.g. free
# Render), point UPLOAD_DIR at a persistent disk, otherwise uploads disappear on redeploy.
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(BASE_DIR / "uploads"))).resolve()


def _flag(name: str, default: bool = False) -> bool:
    return os.getenv(name, "1" if default else "0").strip().lower() in ("1", "true", "yes", "on")


# --- Security -------------------------------------------------------------
SECRET_KEY = os.getenv("SECRET_KEY", "")
if len(SECRET_KEY) < 32:
    if not SECRET_KEY:
        SECRET_KEY = secrets.token_urlsafe(48)
        log.warning(
            "SECRET_KEY is not set. Using a random key: everyone is logged out on every restart. "
            "Set SECRET_KEY in .env (see .env.example)."
        )
    else:
        log.warning("SECRET_KEY is shorter than 32 characters. Use a longer random value.")

JWT_ALGORITHM = "HS256"
JWT_ISSUER = "portfolio-site"
ACCESS_TOKEN_MINUTES = int(os.getenv("ACCESS_TOKEN_MINUTES", "60"))
BCRYPT_ROUNDS = int(os.getenv("BCRYPT_ROUNDS", "12"))

ACCESS_COOKIE = "access_token"
CSRF_COOKIE = "csrf_token"
# Set COOKIE_SECURE=1 in production (HTTPS only), otherwise cookies also travel over plain HTTP.
COOKIE_SECURE = _flag("COOKIE_SECURE")
TRUST_PROXY = _flag("TRUST_PROXY")


# --- Database -------------------------------------------------------------

def database_url():
    """DATABASE_URL wins; otherwise build a MySQL URL from DB_* variables."""
    url = os.getenv("DATABASE_URL")

    if url:
        # Use Psycopg 3 for PostgreSQL connections.
        if url.startswith("postgresql://"):
            url = url.replace(
                "postgresql://",
                "postgresql+psycopg://",
                1,
            )
        return url

    return URL.create(
        "mysql+mysqlconnector",
        username=os.getenv("DB_USER", "portfolio"),
        password=os.getenv("DB_PASSWORD", ""),
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "3306")),
        database=os.getenv("DB_NAME", "portfolio_db"),
    )


# --- First admin account (created on startup if both are set) ---------------
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "").strip().lower()
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
ADMIN_NAME = os.getenv("ADMIN_NAME", "Admin")

# --- Google Drive OAuth --------------------------------------------

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")

GOOGLE_DRIVE_FOLDER_ID = os.getenv("GOOGLE_DRIVE_FOLDER_ID", "")

GOOGLE_REDIRECT_URI = os.getenv(
    "GOOGLE_REDIRECT_URI",
    "https://vishnu-portfolio-xcf5.onrender.com/google/callback",
)

GOOGLE_TOKEN_ENCRYPTION_KEY = os.getenv(
    "GOOGLE_TOKEN_ENCRYPTION_KEY", ""
)