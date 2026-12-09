"""All settings come from environment variables (or a local .env file)."""
import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


APP_ENV = os.getenv("APP_ENV", "development")
IS_PROD = APP_ENV == "production"

# ---- Secrets -------------------------------------------------------------
SECRET_KEY = os.getenv("SECRET_KEY", "")
if not SECRET_KEY:
    if IS_PROD:
        raise RuntimeError("SECRET_KEY must be set when APP_ENV=production")
    SECRET_KEY = secrets.token_hex(32)  # dev only: sessions reset on restart

# ---- Database ------------------------------------------------------------
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = _int("DB_PORT", 3306)
DB_USER = os.getenv("DB_USER", "portfolio")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "portfolio_db")
DB_POOL_SIZE = _int("DB_POOL_SIZE", 10)

# ---- Admin login ---------------------------------------------------------
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD_HASH = os.getenv("ADMIN_PASSWORD_HASH", "")  # see scripts/hash_password.py
ADMIN_SESSION_HOURS = _int("ADMIN_SESSION_HOURS", 12)

# ---- Site identity (shown on the pages) ----------------------------------
OWNER_NAME = os.getenv("OWNER_NAME", "Vishnu Vardhan Anumala")
OWNER_SHORT = os.getenv("OWNER_SHORT", "Vishnu")
OWNER_ROLE = os.getenv("OWNER_ROLE", "Python Full Stack Developer")
GITHUB_URL = os.getenv("GITHUB_URL", "")
LINKEDIN_URL = os.getenv("LINKEDIN_URL", "")
PUBLIC_EMAIL = os.getenv("PUBLIC_EMAIL", "")  # optional mail icon in the footer
RESUME_PATH = BASE_DIR / os.getenv("RESUME_FILE", "static/files/resume.pdf")

# ---- Email notifications (EMAIL_PROVIDER = smtp | resend | none) ---------
EMAIL_PROVIDER = os.getenv("EMAIL_PROVIDER", "none").lower()
NOTIFY_TO = os.getenv("NOTIFY_TO", "")          # where recruiter messages are sent
EMAIL_FROM = os.getenv("EMAIL_FROM", "")        # e.g. "Portfolio <portfolio@yourdomain.com>"
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = _int("SMTP_PORT", 587)
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
RESEND_API_KEY = os.getenv("RESEND_API_KEY", "")

# ---- "Ask about me" chatbot ----------------------------------------------
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-haiku-5-5")
CHAT_ENABLED = bool(ANTHROPIC_API_KEY)

UPLOAD_DIR = BASE_DIR / "static" / "uploads"
