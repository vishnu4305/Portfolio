import logging
import re
from contextlib import asynccontextmanager
from urllib.parse import quote

from fastapi import BackgroundTasks, Depends, FastAPI, Form, HTTPException, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import FileResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

import content
import mailer
import ratelimit
import settings
import uploads
import validators
from database import get_db, init_db
from deps import csrf_protect, current_user_optional
from models import ContactMessage, User
from routers import admin, auth
from web import STATIC_DIR, client_ip, get_site, render

log = logging.getLogger("portfolio")


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        init_db()   # create tables, upgrade old schema, seed the admin account and the content
        content.mark_ready()
    except Exception:
        log.warning("Database unavailable at startup; showing the built-in content for now.", exc_info=True)
    content.start_refresher()   # keeps the pages' copy of the content fresh (and retries a failed start)
    yield
    content.stop_refresher()


app = FastAPI(title="Personal Portfolio", lifespan=lifespan)
settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")   # images/resume added in admin
app.include_router(auth.router)
app.include_router(admin.router)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


# ---------- error pages ----------------------------------------------------------
@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    path = request.url.path
    if path.startswith("/api/"):
        return await http_exception_handler(request, exc)   # JSON for API clients
    if exc.status_code == 401:
        target = path + (f"?{request.url.query}" if request.url.query else "")
        return RedirectResponse(f"/login?next={quote(target, safe='')}", status_code=303)
    if exc.status_code in (403, 404):
        message = (
            "The page you're looking for doesn't exist or has moved."
            if exc.status_code == 404 else str(exc.detail)
        )
        title = "Page not found" if exc.status_code == 404 else "Access denied"
        return render(request, "error.html", status_code=exc.status_code, title=title,
                      code=exc.status_code, message=message, noindex=True)
    return await http_exception_handler(request, exc)


# ---------- pages ----------------------------------------------------------------
@app.get("/")
async def home(request: Request):
    featured = [p for p in get_site()["projects"] if p.get("featured")]
    return render(request, "home.html", featured=featured, edit_url="/admin/profile")


@app.get("/about")
async def about(request: Request):
    return render(
        request, "about.html", title="About",
        description="About Vishnu Vardhan Anumala, a CS & AI graduate building backend and full stack applications.",
        edit_url="/admin/profile",
    )


@app.get("/skills")
async def skills(request: Request):
    return render(request, "skills.html", title="Skills", edit_url="/admin/skills",
                  description="Languages, frameworks, databases and tools I work with.")


@app.get("/projects")
async def projects(request: Request):
    categories = list(get_site()["categories"].items())   # [(slug, label), ...] for the filter buttons
    return render(
        request, "projects.html", title="Projects", categories=categories, edit_url="/admin/projects",
        description="Web applications built with Python, FastAPI, Java, Spring Boot, React and MySQL.",
    )


@app.get("/experience")
async def experience(request: Request):
    return render(request, "experience.html", title="Experience", edit_url="/admin/experience",
                  description="Internship, training and education.")


@app.get("/resume")
async def resume():
    site = get_site()
    path = uploads.media_path(site["media"]["resume"])
    if not path or not path.is_file():
        raise HTTPException(status_code=404)
    nice = re.sub(r"\W+", "_", site["profile"]["short_name"]).strip("_") or "Resume"
    return FileResponse(path, media_type="application/pdf", filename=f"{nice}_Resume.pdf")


@app.get("/robots.txt", response_class=PlainTextResponse)
async def robots(request: Request):
    return (
        "User-agent: *\nDisallow: /admin\nDisallow: /account\nDisallow: /login\nDisallow: /register\n"
        f"Sitemap: {request.base_url}sitemap.xml\n"
    )


@app.get("/sitemap.xml")
async def sitemap(request: Request):
    base = str(request.base_url).rstrip("/")
    urls = "".join(
        f"<url><loc>{base}{p}</loc></url>"
        for p in ("/", "/about", "/skills", "/projects", "/experience", "/contact")
    )
    xml = f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>'
    return PlainTextResponse(xml, media_type="application/xml")


# ---------- contact form ---------------------------------------------------------
CONTACT_LIMIT, CONTACT_WINDOW = 5, 600   # 5 messages per 10 minutes per IP
CONTACT_META = dict(title="Contact", description="Get in touch with Vishnu Vardhan Anumala.")



# ---------- privacy policy -------------------------------------------------------
@app.get("/privacy")
async def privacy(request: Request):
    return render(
        request,
        "privacy.html",
        title="Privacy Policy",
        description="Privacy policy explaining how this portfolio website handles personal information.",
    )


def _contact_page(request, *, status_code=200, sent=False, values=None, error=None):
    return render(request, "contact.html", status_code=status_code, csrf=True, sent=sent,
                  values=values or {}, error=error, **CONTACT_META)


def validate_contact(v: dict) -> str | None:
    if not all(v.values()):
        return "Please fill in all fields."
    if len(v["name"]) > 100 or len(v["subject"]) > 150:
        return "Name or subject is too long."
    if not validators.email_ok(v["email"]):
        return "Please enter a valid email address."
    if len(v["message"]) < 10:
        return "Your message is a bit short. Please add a few more details."
    if len(v["message"]) > 3000:
        return "Your message is too long (3000 characters max)."
    return None


@app.get("/contact")
def contact(request: Request, user: User | None = Depends(current_user_optional)):
    values = {"name": user.name, "email": user.email} if user else {}
    return _contact_page(request, sent=request.query_params.get("sent") == "1", values=values)


@app.post("/contact")
def submit_contact(
    request: Request,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User | None = Depends(current_user_optional),
    name: str = Form(""),
    email: str = Form(""),
    subject: str = Form(""),
    message: str = Form(""),
    website: str = Form(""),   # honeypot
    _csrf: None = Depends(csrf_protect),
):
    values = {"name": name.strip(), "email": email.strip(), "subject": subject.strip(), "message": message.strip()}

    # Honeypot: real visitors never see or fill this field. Pretend success to bots.
    if website.strip():
        return RedirectResponse("/contact?sent=1", status_code=303)

    error = validate_contact(values)
    if error:
        return _contact_page(request, status_code=400, values=values, error=error)

    key = f"contact:{client_ip(request)}"
    if ratelimit.is_blocked(key, CONTACT_LIMIT, CONTACT_WINDOW):
        return _contact_page(
            request, status_code=429, values=values,
            error="Too many messages from your connection. Please try again in a few minutes.",
        )
    ratelimit.record(key)

    try:
        db.add(ContactMessage(user_id=user.id if user else None, **values))
        db.commit()
        background.add_task(mailer.send_notification, values)
    except Exception:
        db.rollback()
        log.exception("Could not save contact message")
        if not mailer.send_notification(values):   # fall back to email if the DB is down
            return _contact_page(
                request, status_code=503, values=values,
                error=f"Sorry, your message could not be sent right now. Please email me directly at {get_site()['profile']['email']}.",
            )

    # Post/Redirect/Get: refreshing the page will not resubmit the form.
    return RedirectResponse("/contact?sent=1", status_code=303)
