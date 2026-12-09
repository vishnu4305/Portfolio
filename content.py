
"""Website content: loaded from the database into an in-memory copy that the pages read.

Why an in-memory copy? Public pages never wait for (or break because of) the database:
- the admin pages call refresh() right after every save, so changes show up immediately;
- a background thread refreshes every 30 seconds (covers several server processes);
- if the database is down, the last good copy keeps being served.
"""
import json
import logging
import re
import threading
from urllib.parse import urlparse

from sqlalchemy import select

import settings
import uploads
from database import SessionLocal
from models import Certification, Experience, Project, SiteSettings, SkillGroup

log = logging.getLogger("portfolio")
DATA_FILE = settings.BASE_DIR / "data.json"
REFRESH_SECONDS = 30


# ---------- small text helpers ---------------------------------------------------

def slugify(label: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (label or "").lower()).strip("-") or "other"


def split_lines(text: str | None) -> list[str]:
    return [line.strip() for line in (text or "").splitlines() if line.strip()]


def split_csv(text: str | None) -> list[str]:
    return [part.strip() for part in (text or "").split(",") if part.strip()]


def split_paragraphs(text: str | None) -> list[str]:
    parts = re.split(r"\n\s*\n", (text or "").replace("\r\n", "\n"))
    return [" ".join(p.split()) for p in parts if p.strip()]


# ---------- media handling -------------------------------------------------------

def _media(photo_url: str, resume_url: str) -> dict:
    """
    Uploaded files win; old static files remain available as fallbacks.

    Supports:
    - Existing local uploads: /uploads/...
    - Static files: /static/...
    - Google Drive HTTPS URLs.
    """

    allowed_hosts = {
        "drive.google.com",
        "drive.usercontent.google.com",
        "lh3.googleusercontent.com",
    }

    def usable(url):
        if not url:
            return False

        # Check existing local uploads and static files.
        path = uploads.media_path(url)
        if path and path.is_file():
            return True

        # Accept HTTPS URLs from Google Drive.
        try:
            parsed = urlparse(url)
            return (
                parsed.scheme == "https"
                and parsed.hostname in allowed_hosts
            )
        except (ValueError, TypeError):
            return False

    photo = photo_url if usable(photo_url) else (
        "/static/images/vishnu.jpg"
        if (settings.STATIC_DIR / "images" / "vishnu.jpg").is_file()
        else ""
    )

    resume = resume_url if usable(resume_url) else (
        "/static/resume.pdf"
        if (settings.STATIC_DIR / "resume.pdf").is_file()
        else ""
    )

    return {
        "photo": photo,
        "resume": resume,
    }


# ---------- fallback data --------------------------------------------------------

def _read_file() -> dict:
    with open(DATA_FILE, encoding="utf-8") as f:
        return json.load(f)


# ---------- building the site dict -----------------------------------------------

def site_from_file() -> dict:
    """Fallback used before the database is ready: the original data.json."""

    data = _read_file()
    labels = data.get("categories", {})

    categories = {}
    projects = []

    for p in data["projects"]:
        label = labels.get(p["category"], p["category"].title())
        slug = slugify(label)

        categories.setdefault(slug, label)

        projects.append({
            **p,
            "id": None,
            "category": label,
            "category_slug": slug,
        })

    experience = [
        {"kind": "work", **e}
        for e in data["experience"]
    ]

    profile = data["profile"]

    return {
        "profile": {
            k: profile.get(k, "")
            for k in (
                "name", "short_name", "initials", "role",
                "tagline", "open_to", "email", "github", "linkedin"
            )
        },
        "about": data["about"],
        "strip": data.get("strip", []),
        "skills": [
            {
                "id": None,
                "group": g["group"],
                "items": g["items"],
            }
            for g in data["skills"]
        ],
        "projects": projects,
        "categories": categories,
        "experience": experience,
        "certifications": data.get("certifications", []),
        "media": _media("", ""),
    }


def build_site(db) -> dict:
    s = db.get(SiteSettings, 1)

    if s is None:
        return site_from_file()

    categories = {}
    projects = []

    for p in db.scalars(
        select(Project).order_by(Project.position, Project.id)
    ):
        slug = slugify(p.category)
        categories.setdefault(slug, p.category)

        projects.append({
            "id": p.id,
            "title": p.title,
            "description": p.description,
            "category": p.category,
            "category_slug": slug,
            "featured": bool(p.featured),
            "status": p.status or "",
            "tech": split_csv(p.tech),
            "highlights": split_lines(p.highlights),
            "github": p.github or "",
            "demo": p.demo or "",
            "image": p.image or "",
        })

    return {
        "profile": {
            "name": s.name,
            "short_name": s.short_name,
            "initials": s.initials,
            "role": s.role,
            "tagline": s.tagline,
            "open_to": s.open_to,
            "email": s.email,
            "github": s.github,
            "linkedin": s.linkedin,
        },
        "about": split_paragraphs(s.about),
        "strip": split_csv(s.strip),
        "skills": [
            {
                "id": g.id,
                "group": g.name,
                "items": split_csv(g.items),
            }
            for g in db.scalars(
                select(SkillGroup).order_by(
                    SkillGroup.position,
                    SkillGroup.id
                )
            )
        ],
        "projects": projects,
        "categories": categories,
        "experience": [
            {
                "id": e.id,
                "kind": e.kind,
                "title": e.title,
                "org": e.org,
                "period": e.period,
                "points": split_lines(e.points),
            }
            for e in db.scalars(
                select(Experience).order_by(
                    Experience.position,
                    Experience.id
                )
            )
        ],
        "certifications": [
            {
                "id": c.id,
                "title": c.title,
                "issuer": c.issuer,
                "year": c.year,
                "url": c.url,
            }
            for c in db.scalars(
                select(Certification).order_by(
                    Certification.position,
                    Certification.id
                )
            )
        ],
        "media": _media(s.photo, s.resume),
    }


# ---------- first-run import of data.json ----------------------------------------

def seed_defaults() -> bool:
    """Copy data.json into the database ONCE when no settings row exists.

    Items deleted later are never brought back by a restart.
    """

    data = _read_file()

    with SessionLocal() as db:
        if db.get(SiteSettings, 1) is not None:
            return False

        p = data["profile"]

        db.add(SiteSettings(
            id=1,
            name=p["name"],
            short_name=p["short_name"],
            initials=p["initials"],
            role=p["role"],
            tagline=p["tagline"],
            open_to=p.get("open_to", ""),
            email=p["email"],
            github=p.get("github", ""),
            linkedin=p.get("linkedin", ""),
            about="\n\n".join(data["about"]),
            strip=", ".join(data.get("strip", [])),
        ))

        labels = data.get("categories", {})

        for i, proj in enumerate(data["projects"], 1):
            db.add(Project(
                position=i,
                title=proj["title"],
                description=proj["description"],
                category=labels.get(
                    proj["category"],
                    proj["category"].title()
                ),
                status=proj.get("status", ""),
                tech=", ".join(proj["tech"]),
                highlights="\n".join(proj.get("highlights", [])),
                github=proj.get("github", ""),
                demo=proj.get("demo", ""),
                featured=bool(proj.get("featured")),
            ))

        for i, g in enumerate(data["skills"], 1):
            db.add(SkillGroup(
                position=i,
                name=g["group"],
                items=", ".join(g["items"]),
            ))

        for i, e in enumerate(data["experience"], 1):
            db.add(Experience(
                position=i,
                kind=e.get("kind", "work"),
                title=e["title"],
                org=e["org"],
                period=e["period"],
                points="\n".join(e["points"]),
            ))

        for i, c in enumerate(data.get("certifications", []), 1):
            db.add(Certification(
                position=i,
                title=c["title"],
                issuer=c.get("issuer", ""),
                year=c.get("year", ""),
                url=c.get("url", ""),
            ))

        db.commit()

    log.info("Imported data.json into the database")
    return True


# ---------- cached website content -----------------------------------------------

_site: dict | None = None
_lock = threading.Lock()
_ready = False
_stop = threading.Event()
_thread: threading.Thread | None = None


def get_site() -> dict:
    global _site

    if _site is None:
        with _lock:
            if _site is None:
                _site = site_from_file()

    return _site


def refresh() -> None:
    global _site

    with SessionLocal() as db:
        fresh = build_site(db)

    with _lock:
        _site = fresh


def mark_ready() -> None:
    global _ready
    _ready = True


def _loop() -> None:
    global _ready

    while not _stop.wait(REFRESH_SECONDS):
        try:
            if not _ready:
                import database
                database.init_db()
                _ready = True

            refresh()

        except Exception:
            log.warning(
                "Content refresh failed; serving the last good copy",
                exc_info=True
            )


def start_refresher() -> None:
    global _thread

    _stop.clear()

    _thread = threading.Thread(
        target=_loop,
        name="content-refresher",
        daemon=True,
    )
    _thread.start()


def stop_refresher() -> None:
    _stop.set()

    if _thread:
        _thread.join(timeout=2)
