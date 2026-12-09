"""SQLAlchemy engine, session factory and start-up schema helpers."""
import logging
from datetime import datetime, timezone

from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker

import settings

log = logging.getLogger("portfolio")


class Base(DeclarativeBase):
    pass


_url = settings.database_url()
_is_sqlite = make_url(_url).get_backend_name() == "sqlite"

engine = create_engine(
    _url,
    pool_pre_ping=True,   # drop dead connections instead of failing the request
    pool_recycle=280,     # MySQL closes idle connections; recycle before that
    connect_args={"check_same_thread": False} if _is_sqlite else {"connection_timeout": 5},
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

def get_db():
    """FastAPI dependency: one session per request, always closed afterwards."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)

def ensure_schema() -> None:
    """Upgrade an older `contacts` table (from the previous version) in place."""
    insp = inspect(engine)
    if not insp.has_table("contacts"):
        return
    columns = {c["name"] for c in insp.get_columns("contacts")}
    if "user_id" in columns:
        return
    log.info("Adding contacts.user_id column")
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE contacts ADD COLUMN user_id INT NULL"))
        if engine.dialect.name == "mysql":
            conn.execute(text(
                "ALTER TABLE contacts ADD CONSTRAINT fk_contacts_user "
                "FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL"
            ))


def seed_admin() -> None:
    """Create (or promote) the admin account named in ADMIN_EMAIL / ADMIN_PASSWORD."""
    from models import User
    from security import hash_password

    if not (settings.ADMIN_EMAIL and settings.ADMIN_PASSWORD):
        return
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == settings.ADMIN_EMAIL))
        if user is None:
            db.add(User(
                name=settings.ADMIN_NAME, email=settings.ADMIN_EMAIL,
                password_hash=hash_password(settings.ADMIN_PASSWORD), role="admin",
            ))
            log.info("Created admin account %s", settings.ADMIN_EMAIL)
        elif user.role != "admin":
            user.role = "admin"
        db.commit()


def init_db() -> None:
    import models  # noqa: F401  (registers the tables on Base.metadata)
    import content

    Base.metadata.create_all(engine)   # creates missing tables only
    ensure_schema()
    seed_admin()
    content.seed_defaults()            # first run only: import data.json
    content.refresh()                  # load the content the pages will show
