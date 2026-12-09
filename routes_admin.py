import hmac
import uuid
from datetime import date, timedelta
from pathlib import Path

import mysql.connector
from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from starlette.concurrency import run_in_threadpool

import auth
import config
import database as db
import templating
from templating import render
from utils import RateLimiter, client_ip, slugify

login_router = APIRouter(prefix="/admin")
router = APIRouter(prefix="/admin", dependencies=[Depends(auth.require_admin)])
login_limiter = RateLimiter(limit=5, window_seconds=600)
PAGE_SIZE = 10


# --------------------------------------------------------------------- login
@login_router.get("/login")
def login_page(request: Request):
    if auth.current_admin(request):
        return RedirectResponse("/admin", status_code=303)
    return render(request, "admin/login.html", disabled=not config.ADMIN_PASSWORD_HASH)


@login_router.post("/login")
def login(request: Request, username: str = Form(""), password: str = Form("")):
    if not config.ADMIN_PASSWORD_HASH:
        return render(request, "admin/login.html", status_code=403, disabled=True)
    if not login_limiter.allow(client_ip(request)):
        return render(request, "admin/login.html", status_code=429,
                      error="Too many attempts. Try again in a few minutes.")
    user_ok = hmac.compare_digest(username.encode(), config.ADMIN_USERNAME.encode())
    pass_ok = auth.verify_password(password, config.ADMIN_PASSWORD_HASH)  # always evaluated
    if not (user_ok and pass_ok):
        return render(request, "admin/login.html", status_code=401, error="Wrong username or password.")
    response = RedirectResponse("/admin", status_code=303)
    auth.set_login_cookie(response, auth.create_token(config.ADMIN_USERNAME))
    return response


@router.post("/logout")
def logout():
    response = RedirectResponse("/admin/login", status_code=303)
    auth.clear_login_cookie(response)
    return response


# ----------------------------------------------------------------- dashboard
def _admin(request, name, **extra):
    extra["unread"] = db.scalar("SELECT COUNT(*) FROM contacts WHERE is_read = 0")
    extra["entities"] = ENTITIES
    return render(request, name, **extra)


@router.get("")
def dashboard(request: Request):
    views = {
        "total": db.scalar("SELECT COUNT(*) FROM page_views"),
        "d7": db.scalar("SELECT COUNT(*) FROM page_views WHERE created_at >= NOW() - INTERVAL 7 DAY"),
        "d30": db.scalar("SELECT COUNT(*) FROM page_views WHERE created_at >= NOW() - INTERVAL 30 DAY"),
        "visitors7": db.scalar("SELECT COUNT(DISTINCT visitor) FROM page_views "
                               "WHERE created_at >= NOW() - INTERVAL 7 DAY"),
    }
    per_day = {r["d"]: r["c"] for r in db.query(
        "SELECT DATE(created_at) AS d, COUNT(*) AS c FROM page_views "
        "WHERE created_at >= CURDATE() - INTERVAL 13 DAY GROUP BY d")}
    days = [date.today() - timedelta(days=i) for i in range(13, -1, -1)]
    series = [{"day": d, "count": per_day.get(d, 0)} for d in days]
    peak = max([s["count"] for s in series] + [1])
    top_pages = db.query(
        "SELECT path, COUNT(*) AS views, COUNT(DISTINCT visitor) AS visitors FROM page_views "
        "WHERE created_at >= NOW() - INTERVAL 30 DAY GROUP BY path ORDER BY views DESC LIMIT 10")
    referrers = db.query(
        "SELECT referrer, COUNT(*) AS views FROM page_views WHERE referrer <> '' "
        "AND created_at >= NOW() - INTERVAL 30 DAY GROUP BY referrer ORDER BY views DESC LIMIT 8")
    return _admin(request, "admin/dashboard.html", views=views, series=series, peak=peak,
                  top_pages=top_pages, referrers=referrers,
                  counts={k: db.scalar(f"SELECT COUNT(*) FROM {t}") for k, t in
                          [("projects", "projects"), ("posts", "posts"), ("messages", "contacts")]})


# ------------------------------------------------------------------ messages
@router.get("/messages")
def messages(request: Request, page: int = 1, show: str = "all"):
    where = "WHERE is_read = 0" if show == "unread" else ""
    total = db.scalar(f"SELECT COUNT(*) FROM contacts {where}")
    pages = max(1, -(-total // PAGE_SIZE))
    page = min(max(page, 1), pages)
    rows = db.query(f"SELECT * FROM contacts {where} ORDER BY id DESC LIMIT %s OFFSET %s",
                    (PAGE_SIZE, (page - 1) * PAGE_SIZE))
    return _admin(request, "admin/messages.html", rows=rows, page=page, pages=pages,
                  total=total, show=show, msg=request.query_params.get("msg", ""))


def _back(page: int, show: str, msg: str):
    show = show if show in ("all", "unread") else "all"
    return RedirectResponse(f"/admin/messages?page={max(page, 1)}&show={show}&msg={msg}", status_code=303)


@router.post("/messages/{msg_id}/toggle-read")
def toggle_read(msg_id: int, page: int = Form(1), show: str = Form("all")):
    db.execute("UPDATE contacts SET is_read = 1 - is_read WHERE id = %s", (msg_id,))
    return _back(page, show, "Updated")


@router.post("/messages/{msg_id}/delete")
def delete_message(msg_id: int, page: int = Form(1), show: str = Form("all")):
    db.execute("DELETE FROM contacts WHERE id = %s", (msg_id,))
    return _back(page, show, "Deleted")


# ---------------------------------------------------------------- generic CRUD
def F(name, label, ftype="text", **kw):
    return {"name": name, "label": label, "type": ftype, **kw}


CATEGORY_CHOICES = [("python", "Python"), ("java", "Java"), ("ai", "AI/ML"),
                    ("frontend", "Frontend"), ("fullstack", "Full stack")]

ENTITIES = {
    "projects": {
        "table": "projects", "label": "Project", "plural": "Projects", "order": "sort_order, id",
        "list": [("title", "Title"), ("category", "Category"), ("featured", "On home"), ("is_published", "Live")],
        "slug_from": "title",
        "fields": [
            F("title", "Title", required=True), F("slug", "URL slug", help="Blank = made from the title"),
            F("summary", "Short summary", "textarea"),
            F("category", "Category", "select", choices=CATEGORY_CHOICES),
            F("tech", "Tech stack", help="Comma-separated, e.g. Python, FastAPI, MySQL"),
            F("github_url", "GitHub URL", "url"), F("live_url", "Live demo URL", "url"),
            F("screenshot", "Screenshot", "file", help="PNG, JPG, WEBP or GIF up to 3 MB"),
            F("problem", "Problem it solves", "textarea"), F("architecture", "Architecture", "textarea"),
            F("learned", "What I learned", "textarea"),
            F("featured", "Show on the home page", "checkbox"), F("is_published", "Published", "checkbox"),
            F("sort_order", "Order (smaller = first)", "number"),
        ],
    },
    "skills": {
        "table": "skills", "label": "Skill", "plural": "Skills", "order": "sort_order, id",
        "list": [("name", "Skill"), ("category", "Category"), ("level", "Level")],
        "fields": [
            F("name", "Skill", required=True),
            F("category", "Category", "combo", required=True,
              choices_sql="SELECT DISTINCT category FROM skills ORDER BY category"),
            F("level", "Level", "select", choices=[(v, v) for v in ("Learning", "Comfortable", "Strong")]),
            F("sort_order", "Order", "number"),
        ],
    },
    "experience": {
        "table": "experience", "label": "Entry", "plural": "Experience & education", "order": "sort_order, id",
        "list": [("title", "Title"), ("org", "Organisation"), ("kind", "Type"), ("period", "When")],
        "fields": [
            F("kind", "Type", "select", choices=[("work", "Work experience"), ("education", "Education"),
                                                 ("certification", "Certification / training")]),
            F("title", "Title", required=True), F("org", "Organisation"), F("period", "Period"),
            F("description", "Description", "textarea"), F("sort_order", "Order", "number"),
        ],
    },
    "posts": {
        "table": "posts", "label": "Post", "plural": "Blog posts", "order": "created_at DESC",
        "list": [("title", "Title"), ("is_published", "Live"), ("created_at", "Created")],
        "slug_from": "title",
        "fields": [
            F("title", "Title", required=True), F("slug", "URL slug", help="Blank = made from the title"),
            F("excerpt", "One-line summary"),
            F("body", "Body (Markdown)", "textarea", rows=18), F("is_published", "Published", "checkbox"),
        ],
    },
}

UPLOAD_TYPES = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
UPLOAD_MAX = 3 * 1024 * 1024


def _entity(key: str) -> dict:
    if key not in ENTITIES:
        raise HTTPException(status_code=404)
    return ENTITIES[key]


def _save_upload(upload) -> str:
    ext = Path(upload.filename).suffix.lower()
    if ext not in UPLOAD_TYPES:
        raise ValueError("Screenshot must be a PNG, JPG, WEBP or GIF image.")
    data = upload.file.read(UPLOAD_MAX + 1)
    if len(data) > UPLOAD_MAX:
        raise ValueError("Screenshot is larger than 3 MB.")
    config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}{ext}"
    (config.UPLOAD_DIR / name).write_bytes(data)
    return f"uploads/{name}"


def _collect(entity: dict, form) -> dict:
    values = {}
    for f in entity["fields"]:
        name, kind = f["name"], f["type"]
        if kind == "checkbox":
            values[name] = 1 if form.get(name) else 0
        elif kind == "number":
            try:
                values[name] = int(form.get(name) or 0)
            except ValueError:
                raise ValueError(f"{f['label']} must be a whole number.")
        elif kind == "file":
            upload = form.get(name)
            if upload is not None and getattr(upload, "filename", ""):
                values[name] = _save_upload(upload)
        else:
            text = (form.get(name) or "").strip()
            if f.get("required") and not text:
                raise ValueError(f"{f['label']} is required.")
            if kind == "url" and text and not text.startswith(("http://", "https://")):
                raise ValueError(f"{f['label']} must start with http:// or https://")
            values[name] = text
    if "slug_from" in entity:
        values["slug"] = slugify(values.get("slug") or values[entity["slug_from"]])
    return values


def _choices(entity: dict) -> dict:
    out = {}
    for f in entity["fields"]:
        if f.get("choices_sql"):
            out[f["name"]] = [r[next(iter(r))] for r in db.query(f["choices_sql"])]
    return out


@router.get("/{key}")
def list_items(request: Request, key: str):
    entity = _entity(key)
    rows = db.query(f"SELECT * FROM {entity['table']} ORDER BY {entity['order']}")
    return _admin(request, "admin/list.html", key=key, entity=entity, rows=rows,
                  msg=request.query_params.get("msg", ""))


@router.get("/{key}/new")
def new_item(request: Request, key: str):
    entity = _entity(key)
    defaults = {"is_published": 1 if key == "projects" else 0, "category": "fullstack", "level": "Comfortable"}
    return _admin(request, "admin/form.html", key=key, entity=entity, values=defaults,
                  item_id=None, combo=_choices(entity))


@router.get("/{key}/{item_id}/edit")
def edit_item(request: Request, key: str, item_id: int):
    entity = _entity(key)
    row = db.query(f"SELECT * FROM {entity['table']} WHERE id = %s", (item_id,), one=True)
    if not row:
        raise HTTPException(status_code=404)
    return _admin(request, "admin/form.html", key=key, entity=entity, values=row,
                  item_id=item_id, combo=_choices(entity))


async def _save(request: Request, key: str, item_id):
    entity = _entity(key)
    form = await request.form()
    try:
        values = await run_in_threadpool(_collect, entity, form)
        cols = list(values)  # column names come from the ENTITIES config, never from the request
        if item_id is None:
            sql = (f"INSERT INTO {entity['table']} ({', '.join(cols)}) "
                   f"VALUES ({', '.join(['%s'] * len(cols))})")
            await run_in_threadpool(db.execute, sql, tuple(values.values()))
        else:
            sql = f"UPDATE {entity['table']} SET {', '.join(c + ' = %s' for c in cols)} WHERE id = %s"
            await run_in_threadpool(db.execute, sql, (*values.values(), item_id))
    except (ValueError, mysql.connector.IntegrityError) as exc:
        message = str(exc) if isinstance(exc, ValueError) else "That URL slug is already used."
        shown = {f["name"]: form.get(f["name"]) for f in entity["fields"] if f["type"] != "file"}
        return await run_in_threadpool(
            lambda: _admin(request, "admin/form.html", status_code=400, key=key, entity=entity,
                           values=shown, item_id=item_id, error=message, combo=_choices(entity)))
    templating.clear_cache()
    return RedirectResponse(f"/admin/{key}?msg=Saved", status_code=303)


@router.post("/{key}/new")
async def create_item(request: Request, key: str):
    return await _save(request, key, None)


@router.post("/{key}/{item_id}/edit")
async def update_item(request: Request, key: str, item_id: int):
    return await _save(request, key, item_id)


@router.post("/{key}/{item_id}/delete")
def delete_item(key: str, item_id: int):
    entity = _entity(key)
    db.execute(f"DELETE FROM {entity['table']} WHERE id = %s", (item_id,))
    templating.clear_cache()
    return RedirectResponse(f"/admin/{key}?msg=Deleted", status_code=303)
