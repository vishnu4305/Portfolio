"""ORM models. Each class is a table; each attribute is a column."""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))   # bcrypt hash, never the password
    role: Mapped[str] = mapped_column(String(20), default="user", server_default="user")
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # One user -> many contact messages (newest first)
    messages: Mapped[list["ContactMessage"]] = relationship(
        back_populates="user", order_by="ContactMessage.id.desc()"
    )


class ContactMessage(Base):
    __tablename__ = "contacts"   # same table as before, so old messages are kept

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(254))
    subject: Mapped[str] = mapped_column(String(150))
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    user: Mapped["User | None"] = relationship(back_populates="messages")


# ---------------------------------------------------------------------------
# Website content (edited from the admin pages)
# ---------------------------------------------------------------------------
class SiteSettings(Base):
    """One row (id = 1): profile, about text and the two uploaded files."""
    __tablename__ = "site_settings"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(100), default="")
    short_name: Mapped[str] = mapped_column(String(60), default="")
    initials: Mapped[str] = mapped_column(String(4), default="")
    role: Mapped[str] = mapped_column(String(100), default="")
    tagline: Mapped[str] = mapped_column(String(300), default="")
    open_to: Mapped[str] = mapped_column(String(120), default="")
    email: Mapped[str] = mapped_column(String(254), default="")
    github: Mapped[str] = mapped_column(String(300), default="")
    linkedin: Mapped[str] = mapped_column(String(300), default="")
    about: Mapped[str] = mapped_column(Text, default="")     # paragraphs separated by a blank line
    strip: Mapped[str] = mapped_column(String(300), default="")   # comma separated technologies
    photo: Mapped[str] = mapped_column(String(255), default="")   # URL of the uploaded headshot
    resume: Mapped[str] = mapped_column(String(255), default="")  # URL of the uploaded PDF


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    position: Mapped[int] = mapped_column(Integer, default=0, index=True)
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(40), default="")
    status: Mapped[str] = mapped_column(String(40), default="")
    tech: Mapped[str] = mapped_column(String(300), default="")          # comma separated
    highlights: Mapped[str] = mapped_column(Text, default="")           # one per line
    github: Mapped[str] = mapped_column(String(300), default="")
    demo: Mapped[str] = mapped_column(String(300), default="")
    image: Mapped[str] = mapped_column(String(255), default="")
    featured: Mapped[bool] = mapped_column(default=False)


class SkillGroup(Base):
    __tablename__ = "skill_groups"

    id: Mapped[int] = mapped_column(primary_key=True)
    position: Mapped[int] = mapped_column(Integer, default=0, index=True)
    name: Mapped[str] = mapped_column(String(60))
    items: Mapped[str] = mapped_column(String(400), default="")         # comma separated


class Experience(Base):
    __tablename__ = "experience"

    id: Mapped[int] = mapped_column(primary_key=True)
    position: Mapped[int] = mapped_column(Integer, default=0, index=True)
    kind: Mapped[str] = mapped_column(String(12), default="work")       # "work" or "education"
    title: Mapped[str] = mapped_column(String(120))
    org: Mapped[str] = mapped_column(String(160), default="")
    period: Mapped[str] = mapped_column(String(60), default="")
    points: Mapped[str] = mapped_column(Text, default="")               # one per line


class Certification(Base):
    __tablename__ = "certifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    position: Mapped[int] = mapped_column(Integer, default=0, index=True)
    title: Mapped[str] = mapped_column(String(160))
    issuer: Mapped[str] = mapped_column(String(120), default="")
    year: Mapped[str] = mapped_column(String(10), default="")
    url: Mapped[str] = mapped_column(String(300), default="")


class GoogleDriveCredential(Base):
    __tablename__ = "google_drive_credentials"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=False
    )

    refresh_token_encrypted: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
        onupdate=func.now()
    )