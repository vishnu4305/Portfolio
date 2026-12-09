import re
from collections import OrderedDict
from urllib.parse import urlparse

import markdown
from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse

import config
import database as db
import mailer
from analytics import track_view
from templating import render
from utils import RateLimiter, client_ip

router = APIRouter(dependencies=[Depends(track_view)])
contact_limiter = RateLimiter(limit=3, window_seconds=3600)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
CATEGORY_LABELS = {"python": "Python", "java": "Java", "ai": "AI/ML",
                   "frontend": "Frontend", "fullstack": "Full stack"}
TIER_RANK = {"Learning": 1, "Comfortable": 2, "Strong": 3}


def _prep_project(p: dict) -> dict:
    p["tech_list"] = [t.strip() for t in (p.get("tech") or "").split(",") if t.strip()]
    return p


def _published_projects(where: str = "", limit: int = 0) -> list:
    sql = "SELECT * FROM projects WHERE is_published = 1 " + where + " ORDER BY sort_order, id"
    if limit:
        sql += f" LIMIT {int(limit)}"
    return [_prep_project(p) for p in db.query(sql)]


@router.get("/")
def home(request: Request):
    skills = db.query("SELECT name FROM skills ORDER BY sort_order, id LIMIT 8")
    stats = {
        "projects": db.scalar("SELECT COUNT(*) FROM projects WHERE is_published = 1"),
        "skills": db.scalar("SELECT COUNT(*) FROM skills"),
        "internships": db.scalar("SELECT COUNT(*) FROM experience WHERE kind = 'work'"),
    }
    return render(request, "home.html",
                  projects=_published_projects("AND featured = 1", limit=3),
                  strip=[s["name"] for s in skills], stats=stats)


@router.get("/about")
def about(request: Request):
    groups = OrderedDict()
    for s in db.query("SELECT * FROM skills ORDER BY sort_order, id"):
        s["rank"] = TIER_RANK.get(s["level"], 2)
        groups.setdefault(s["category"], []).append(s)
    rows = db.query("SELECT * FROM experience ORDER BY sort_order, id")
    by_kind = lambda k: [r for r in rows if r["kind"] == k]  # noqa: E731
    return render(request, "about.html", skill_groups=groups, work=by_kind("work"),
                  education=by_kind("education"), certs=by_kind("certification"))


@router.get("/skills")
def skills_redirect():
    return RedirectResponse("/about#skills", status_code=301)


@router.get("/experience")
def experience_redirect():
    return RedirectResponse("/about#experience", status_code=301)


@router.get("/projects")
def projects(request: Request):
    items = _published_projects()
    cats = list(OrderedDict.fromkeys(p["category"] for p in items))
    return render(request, "projects.html", projects=items,
                  categories=[(c, CATEGORY_LABELS.get(c, c.title())) for c in cats])


@router.get("/projects/{slug}")
def project_detail(request: Request, slug: str):
    p = db.query("SELECT * FROM projects WHERE slug = %s AND is_published = 1", (slug,), one=True)
    if not p:
        raise HTTPException(status_code=404)
    return render(request, "project_detail.html", p=_prep_project(p))


@router.get("/blog")
def blog(request: Request):
    posts = db.query("SELECT slug, title, excerpt, created_at FROM posts "
                     "WHERE is_published = 1 ORDER BY created_at DESC")
    return render(request, "blog.html", posts=posts)


@router.get("/blog/{slug}")
def post(request: Request, slug: str):
    p = db.query("SELECT * FROM posts WHERE slug = %s AND is_published = 1", (slug,), one=True)
    if not p:
        raise HTTPException(status_code=404)
    body = p["body"] or ""
    html = markdown.markdown(body, extensions=["fenced_code", "tables", "sane_lists"])
    minutes = max(1, round(len(body.split()) / 200))
    return render(request, "post.html", p=p, content=html, minutes=minutes)


@router.get("/contact")
def contact(request: Request, sent: int = 0):
    return render(request, "contact.html", success=bool(sent), form={})


@router.post("/contact")
def submit_contact(
    request: Request,
    background_tasks: BackgroundTasks,
    name: str = Form(""), email: str = Form(""), subject: str = Form(""),
    message: str = Form(""), website: str = Form(""),   # "website" is a honeypot field
):
    if website:  # bots fill the hidden field; pretend it worked
        return RedirectResponse("/contact?sent=1", status_code=303)

    form = {"name": name.strip(), "email": email.strip(),
            "subject": subject.strip(), "message": message.strip()}
    error = None
    if not all(form.values()):
        error = "All fields are required."
    elif not EMAIL_RE.match(form["email"]) or len(form["email"]) > 190:
        error = "Please enter a valid email address."
    elif len(form["name"]) > 120 or len(form["subject"]) > 200 or len(form["message"]) > 5000:
        error = "One of the fields is too long."
    elif not contact_limiter.allow(client_ip(request)):
        error = "Too many messages from this connection. Please try again later."
    if error:
        return render(request, "contact.html", status_code=400, error=error, form=form, success=False)

    db.execute("INSERT INTO contacts (name, email, subject, message) VALUES (%s,%s,%s,%s)",
               (form["name"], form["email"], form["subject"], form["message"]))
    background_tasks.add_task(mailer.send_contact_notification, **form)
    return RedirectResponse("/contact?sent=1", status_code=303)  # POST/redirect/GET


@router.get("/resume")
def resume():
    if not config.RESUME_PATH.exists():
        raise HTTPException(status_code=404, detail="Resume not uploaded yet")
    return FileResponse(config.RESUME_PATH, media_type="application/pdf",
                        filename=f"{config.OWNER_NAME.replace(' ', '_')}_Resume.pdf")


@router.post("/set-theme")
def set_theme(request: Request):
    new_theme = "light" if request.cookies.get("theme", "dark") == "dark" else "dark"
    target = "/"
    referer = request.headers.get("referer")
    if referer:
        parsed = urlparse(referer)
        if parsed.netloc == request.url.netloc:
            target = (parsed.path or "/") + (f"?{parsed.query}" if parsed.query else "")
    response = RedirectResponse(target, status_code=303)
    response.set_cookie("theme", new_theme, max_age=60 * 60 * 24 * 30,
                        httponly=True, samesite="lax", path="/", secure=config.IS_PROD)
    return response
