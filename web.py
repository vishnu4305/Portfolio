"""Shared web helpers: templates, site data, cookies, rendering."""
import re
from datetime import datetime
from urllib.parse import urlsplit

from fastapi import Request
from fastapi.templating import Jinja2Templates

import content
import security
import settings
from settings import BASE_DIR, STATIC_DIR  # noqa: F401  (re-exported for main.py)

templates = Jinja2Templates(directory=BASE_DIR / "templates")
get_site = content.get_site   # in-memory copy of the website content (see content.py)


def asset_version() -> int:
    """Changes whenever the CSS/JS change, so browsers never use a stale copy."""
    files = [STATIC_DIR / "css" / "style.css", STATIC_DIR / "js" / "main.js"]
    return int(max((f.stat().st_mtime for f in files if f.exists()), default=0))


def client_ip(request: Request) -> str:
    if settings.TRUST_PROXY:
        fwd = request.headers.get("x-forwarded-for", "")
        if fwd:
            return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def safe_next(value: str | None, default: str = "/account") -> str:
    """Only allow redirects to paths on this site (prevents open-redirect attacks)."""
    if not value:
        return default
    value = value.strip()
    parts = urlsplit(value)
    if (
        parts.scheme or parts.netloc
        or not value.startswith("/") or value.startswith("//")
        or "\\" in value or any(ord(c) < 32 for c in value)
    ):
        return default
    return value


# ---------- cookies ----------------------------------------------------------
_CSRF_RE = re.compile(r"^[A-Za-z0-9_-]{32,64}$")


def set_auth_cookie(response, token: str) -> None:
    response.set_cookie(
        settings.ACCESS_COOKIE, token,
        max_age=settings.ACCESS_TOKEN_MINUTES * 60,
        httponly=True,                 # JavaScript cannot read it (protects the token from XSS)
        secure=settings.COOKIE_SECURE,  # HTTPS only in production
        samesite="lax",                # not sent on cross-site POSTs (extra CSRF protection)
        path="/",
    )


def clear_auth_cookie(response) -> None:
    response.delete_cookie(settings.ACCESS_COOKIE, path="/")


def set_csrf_cookie(response, value: str) -> None:
    response.set_cookie(
        settings.CSRF_COOKIE, value, max_age=7 * 24 * 3600,
        httponly=True, secure=settings.COOKIE_SECURE, samesite="lax", path="/",
    )


def rotate_csrf(response) -> None:
    """Issue a fresh CSRF secret (done after login/logout)."""
    set_csrf_cookie(response, security.new_csrf_value())


def _csrf_value(request: Request) -> tuple[str, bool]:
    raw = request.cookies.get(settings.CSRF_COOKIE, "")
    if _CSRF_RE.match(raw):
        return raw, False
    return security.new_csrf_value(), True


# ---------- rendering --------------------------------------------------------
def render(request: Request, name: str, *, status_code: int = 200, csrf: bool = False,
           no_store: bool = False, **ctx):
    site = get_site()
    ctx.setdefault("title", site["profile"]["name"])
    ctx.setdefault("description", site["profile"]["tagline"])

    # The navbar only needs the display name, so it reads the JWT claims (no database call):
    # public pages keep working even when the database is down.
    claims = security.decode_access_token(request.cookies.get(settings.ACCESS_COOKIE))
    ctx["auth_user"] = {"name": claims.get("name", "Account")} if claims else None
    # Only decides whether admin shortcuts are SHOWN. Every /admin route re-checks the role in the database.
    ctx["is_admin"] = bool(claims and claims.get("role") == "admin")
    ctx.setdefault("edit_url", None)

    raw_csrf, is_new = _csrf_value(request)
    needs_csrf = csrf or bool(claims)   # logged-in pages contain the logout form
    ctx["csrf_token"] = security.csrf_token_for(raw_csrf)

    media = site["media"]
    ctx.update(
        site=site, year=datetime.now().year, asset_v=asset_version(),
        has_resume=bool(media["resume"]), has_photo=bool(media["photo"]),
        og_image=str(request.base_url).rstrip("/") + media["photo"] if media["photo"] else "",
    )
    response = templates.TemplateResponse(request, name, ctx, status_code=status_code)
    if needs_csrf and is_new:
        set_csrf_cookie(response, raw_csrf)
    if no_store or needs_csrf:
        response.headers["Cache-Control"] = "no-store"
    return response
