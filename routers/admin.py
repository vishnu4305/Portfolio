"""Admin area: edit all portfolio content from the website. Every route needs an admin login.

Adding a new editable section later only needs a model plus one `Resource(...)` entry below:
the list page, the add/edit form, delete and move up/down are all generated from it.
"""
import logging
import re
from dataclasses import dataclass
from typing import Callable

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload
from starlette.datastructures import UploadFile

import content
import uploads
import validators
from database import SessionLocal, get_db
from deps import csrf_protect, require_admin
from models import (Certification, ContactMessage, Experience, Project, SiteSettings,
                    SkillGroup)
from web import render

log = logging.getLogger("portfolio")
router = APIRouter(prefix="/admin", dependencies=[Depends(require_admin)])

FLASH = {
    "saved": "Saved. Your website is updated.",
    "deleted": "Deleted.",
    "moved": "Order updated.",
}


# ---------------------------------------------------------------------------
# Describing what can be edited
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Field:
    name: str
    label: str
    # text | textarea | paragraphs | lines | csv | url | email | select | checkbox | image | pdf
    kind: str = "text"
    required: bool = False
    maxlen: int = 200
    hint: str = ""
    rows: int = 4
    choices: tuple = ()


@dataclass(frozen=True)
class Resource:
    key: str
    model: type
    singular: str
    plural: str
    intro: str
    fields: tuple
    title: str                                   # model attribute shown as the row title
    subtitle: Callable = lambda item: ""
    badge: Callable = lambda item: ""
    defaults: tuple = ()                         # (name, value) pairs for the "add" form


RESOURCES = {
    "projects": Resource(
        key="projects", model=Project, singular="Project", plural="Projects",
        intro="Projects shown on the Projects page. Tick “Show on home page” for the featured ones.",
        title="title",
        subtitle=lambda p: p.category + ("  ·  on home page" if p.featured else ""),
        badge=lambda p: p.status,
        defaults=(("featured", False),),
        fields=(
            Field("title", "Title", required=True, maxlen=120),
            Field("description", "Short description", "textarea", required=True, maxlen=500, rows=3),
            Field("category", "Category", required=True, maxlen=40,
                  hint="Used for the filter buttons, e.g. Python, Java, AI/ML, Frontend"),
            Field("status", "Status badge", maxlen=40, hint="Optional, e.g. In progress"),
            Field("tech", "Technologies", "csv", required=True, maxlen=300,
                  hint="Separate with commas: Python, FastAPI, MySQL"),
            Field("highlights", "Highlights", "lines", maxlen=1500, rows=5,
                  hint="One bullet per line: what it does, a challenge you solved"),
            Field("github", "GitHub link", "url", maxlen=300),
            Field("demo", "Live demo link", "url", maxlen=300),
            Field("image", "Screenshot", "image", hint="JPG, PNG or WebP. It is resized and compressed for you."),
            Field("featured", "Show on home page", "checkbox"),
        ),
    ),
    "experience": Resource(
        key="experience", model=Experience, singular="Experience entry", plural="Experience & education",
        intro="Internships, jobs, training and education. They appear on the Experience page.",
        title="title",
        subtitle=lambda e: f"{e.org}  ·  {e.period}",
        badge=lambda e: "Education" if e.kind == "education" else "",
        defaults=(("kind", "work"),),
        fields=(
            Field("kind", "Type", "select", required=True,
                  choices=(("work", "Experience / internship / training"), ("education", "Education"))),
            Field("title", "Title", required=True, maxlen=120, hint="e.g. Java Full Stack Developer Intern"),
            Field("org", "Organisation / institution", required=True, maxlen=160),
            Field("period", "Period", required=True, maxlen=60, hint="e.g. April 2026 - July 2026"),
            Field("points", "Details", "lines", maxlen=1500, rows=5, hint="One point per line"),
        ),
    ),
    "skills": Resource(
        key="skills", model=SkillGroup, singular="Skill group", plural="Skills",
        intro="Groups of skills shown on the Skills page.",
        title="name", subtitle=lambda g: g.items,
        fields=(
            Field("name", "Group name", required=True, maxlen=60, hint="e.g. Languages, Backend, Databases"),
            Field("items", "Skills", "csv", required=True, maxlen=400, hint="Separate with commas"),
        ),
    ),
    "certifications": Resource(
        key="certifications", model=Certification, singular="Certification", plural="Certifications",
        intro="Certificates and courses. The section appears on the Experience page once you add one.",
        title="title", subtitle=lambda c: f"{c.issuer}  {c.year}".strip(),
        fields=(
            Field("title", "Title", required=True, maxlen=160),
            Field("issuer", "Issued by", required=True, maxlen=120),
            Field("year", "Year", maxlen=10),
            Field("url", "Credential link", "url", maxlen=300),
        ),
    ),
}

PROFILE = Resource(
    key="profile", model=SiteSettings, singular="Profile", plural="Profile & about",
    intro="Your name, headline, contact links, about text, photo and resume.",
    title="name",
    fields=(
        Field("name", "Full name", required=True, maxlen=100),
        Field("short_name", "Short name", required=True, maxlen=60, hint="Shown in the logo and hero"),
        Field("initials", "Initials", required=True, maxlen=4, hint="Shown until you upload a photo"),
        Field("role", "Professional title", required=True, maxlen=100),
        Field("tagline", "Hero description", "textarea", required=True, maxlen=300, rows=3,
              hint="One or two sentences under your title. Also used for search results."),
        Field("open_to", "Availability tag", maxlen=120, hint="e.g. Open to fresher software engineering roles. Leave empty to hide."),
        Field("email", "Public email", "email", required=True, maxlen=254),
        Field("github", "GitHub link", "url", maxlen=300),
        Field("linkedin", "LinkedIn link", "url", maxlen=300),
        Field("about", "About me", "paragraphs", required=True, maxlen=3000, rows=10,
              hint="Separate paragraphs with a blank line"),
        Field("strip", "Technology strip", "csv", maxlen=300,
              hint="The row of technologies under the hero, separated by commas"),
        Field("photo", "Profile photo", "image", hint="A clear, friendly headshot works best. It is resized for you."),
        Field("resume", "Resume (PDF)", "pdf", hint="Adds Download resume buttons to the site."),
    ),
)

URL_MAX_LINE = 300


def get_resource(key: str) -> Resource:
    res = RESOURCES.get(key)
    if res is None:
        raise HTTPException(status_code=404)
    return res


# ---------------------------------------------------------------------------
# Reading and checking a submitted form
# ---------------------------------------------------------------------------
def _clean(field: Field, raw: str) -> str:
    raw = raw.replace("\r\n", "\n").replace("\r", "\n")
    if field.kind == "textarea":
        return raw.strip()
    if field.kind == "paragraphs":
        return "\n\n".join(content.split_paragraphs(raw))
    if field.kind == "lines":
        return "\n".join(content.split_lines(raw))
    if field.kind == "csv":
        seen, out = set(), []
        for part in content.split_csv(raw.replace("\n", ",")):
            if part.lower() not in seen:
                seen.add(part.lower())
                out.append(part)
        return ", ".join(out)
    return " ".join(raw.split())            # single-line fields: collapse whitespace and newlines


def parse_form(fields, form):
    values, files = {}, {}
    for f in fields:
        if f.kind == "checkbox":
            values[f.name] = bool(form.get(f.name))
        elif f.kind in ("image", "pdf"):
            upload = form.get(f"{f.name}_file")
            if not (isinstance(upload, UploadFile) and upload.filename):
                upload = None
            files[f.name] = (upload, bool(form.get(f"{f.name}_remove")))
        else:
            values[f.name] = _clean(f, str(form.get(f.name) or ""))
    return values, files


def validate(fields, values) -> list[str]:
    errors = []
    for f in fields:
        if f.kind in ("image", "pdf", "checkbox"):
            continue
        v = values[f.name]
        if f.required and not v:
            errors.append(f"{f.label} is required.")
            continue
        if not v:
            continue
        if len(v) > f.maxlen:
            errors.append(f"{f.label} is too long (maximum {f.maxlen} characters).")
        if f.kind == "url" and not validators.url_ok(v):
            errors.append(f"{f.label} must be a full link starting with http:// or https://")
        elif f.kind == "email" and not validators.email_ok(v):
            errors.append(f"{f.label} must be a valid email address.")
        elif f.kind == "select" and v not in dict(f.choices):
            errors.append(f"{f.label}: please choose one of the options.")
        elif f.kind == "lines":
            lines = v.split("\n")
            if len(lines) > 15 or any(len(line) > URL_MAX_LINE for line in lines):
                errors.append(f"{f.label}: use at most 15 lines of {URL_MAX_LINE} characters.")
        elif f.kind == "csv":
            items = v.split(", ")
            if len(items) > 20 or any(len(i) > 60 for i in items):
                errors.append(f"{f.label}: use at most 20 items of 60 characters.")
    return errors


async def apply_uploads(fields, values, files, current):
    """Save new files / handle 'remove'. Returns (errors, new_urls, old_urls_to_delete_after_save)."""
    errors, new_urls, old_urls = [], [], []
    for f in fields:
        if f.kind not in ("image", "pdf"):
            continue
        upload, remove = files[f.name]
        existing = current.get(f.name, "") or ""
        values[f.name] = existing
        if upload is not None:
            limit = uploads.MAX_IMAGE_BYTES if f.kind == "image" else uploads.MAX_PDF_BYTES
            data = await upload.read(limit + 1)             # never read more than the limit
            saver = uploads.save_image if f.kind == "image" else uploads.save_pdf
            try:
                url = await run_in_threadpool(saver, data)
            except uploads.UploadError as exc:
                errors.append(f"{f.label}: {exc}")
                continue
            values[f.name] = url
            new_urls.append(url)
            if existing:
                old_urls.append(existing)
        elif remove and existing:
            values[f.name] = ""
            old_urls.append(existing)
    return errors, new_urls, old_urls


def _delete_files(urls):
    for url in urls:
        uploads.delete_upload(url)


# ---------------------------------------------------------------------------
# Database work (runs in a worker thread, with its own session)
# ---------------------------------------------------------------------------
def _item_values(res: Resource, item) -> dict:
    return {f.name: getattr(item, f.name) for f in res.fields}


def load_values(res: Resource, item_id: int) -> dict | None:
    with SessionLocal() as db:
        item = db.get(res.model, item_id)
        return _item_values(res, item) if item else None


def save_item(res: Resource, item_id: int | None, values: dict) -> bool:
    with SessionLocal() as db:
        if item_id is None:
            item = res.model()
            top = db.scalar(select(func.max(res.model.position))) or 0
            item.position = top + 1                       # new items go to the end
        else:
            item = db.get(res.model, item_id)
            if item is None:
                return False
        for f in res.fields:
            setattr(item, f.name, values[f.name])
        db.add(item)
        db.commit()
    content.refresh()
    return True


def save_profile(values: dict) -> None:
    with SessionLocal() as db:
        settings_row = db.get(SiteSettings, 1) or SiteSettings(id=1)
        for f in PROFILE.fields:
            setattr(settings_row, f.name, values[f.name])
        db.add(settings_row)
        db.commit()
    content.refresh()


# ---------------------------------------------------------------------------
# Page helpers
# ---------------------------------------------------------------------------
def _page(request, template, *, status_code=200, **ctx):
    return render(request, template, status_code=status_code, csrf=True, no_store=True,
                  noindex=True, **ctx)


def _form_page(request, res, values, errors, *, action, item_id=None, status_code=200):
    editing = item_id is not None or res is PROFILE
    return _page(
        request, "admin_form.html", status_code=status_code, res=res, values=values, errors=errors,
        action=action, item_id=item_id, singleton=res is PROFILE,
        title=("Edit " if editing else "Add ") + res.singular.lower() if res is not PROFILE else "Profile & about",
        back_url="/admin" if res is PROFILE else f"/admin/{res.key}",
    )


def _redirect(url: str, flash: str) -> RedirectResponse:
    return RedirectResponse(f"{url}?flash={flash}", status_code=303)


# ---------------------------------------------------------------------------
# Dashboard and messages
# ---------------------------------------------------------------------------
@router.get("")
def dashboard(request: Request, db: Session = Depends(get_db)):
    def count(model):
        return db.scalar(select(func.count()).select_from(model)) or 0

    tiles = [
        {"label": "Profile & about", "url": "/admin/profile", "count": None, "hint": "Name, headline, photo, resume"},
        {"label": "Projects", "url": "/admin/projects", "count": count(Project), "hint": "Add, edit, reorder"},
        {"label": "Experience & education", "url": "/admin/experience", "count": count(Experience), "hint": "Internships, jobs, degree"},
        {"label": "Skills", "url": "/admin/skills", "count": count(SkillGroup), "hint": "Skill groups"},
        {"label": "Certifications", "url": "/admin/certifications", "count": count(Certification), "hint": "Courses and certificates"},
        {"label": "Messages", "url": "/admin/messages", "count": count(ContactMessage), "hint": "From your contact form"},
    ]
    return _page(request, "admin_dashboard.html", title="Admin dashboard", tiles=tiles)


@router.get("/messages")
def messages(request: Request, db: Session = Depends(get_db), flash: str = ""):
    try:
        items = db.scalars(
            select(ContactMessage).options(joinedload(ContactMessage.user))
            .order_by(ContactMessage.id.desc()).limit(200)
        ).all()
        error = None
    except Exception:
        log.exception("Could not load messages")
        items, error = [], "Could not connect to the database."
    return _page(request, "admin.html", title="Messages", messages=items, error=error,
                 flash=FLASH.get(flash))


@router.post("/messages/{message_id}/delete")
def delete_message(message_id: int, db: Session = Depends(get_db), _csrf: None = Depends(csrf_protect)):
    item = db.get(ContactMessage, message_id)
    if item:
        db.delete(item)
        db.commit()
    return _redirect("/admin/messages", "deleted")


# ---------------------------------------------------------------------------
# Profile (a single record)
# ---------------------------------------------------------------------------
@router.get("/profile")
def profile_form(request: Request, db: Session = Depends(get_db)):
    row = db.get(SiteSettings, 1)
    values = _item_values(PROFILE, row) if row else {}
    return _form_page(request, PROFILE, values, [], action="/admin/profile")


@router.post("/profile")
async def profile_save(request: Request, _csrf: None = Depends(csrf_protect)):
    form = await request.form()
    values, files = parse_form(PROFILE.fields, form)
    errors = validate(PROFILE.fields, values)
    current = await run_in_threadpool(_current_profile)
    new_urls, old_urls = [], []
    if not errors:
        file_errors, new_urls, old_urls = await apply_uploads(PROFILE.fields, values, files, current)
        errors += file_errors
    if errors:
        _delete_files(new_urls)
        for f in PROFILE.fields:                      # keep showing the current files while fixing errors
            if f.kind in ("image", "pdf"):
                values[f.name] = current.get(f.name, "")
        return _form_page(request, PROFILE, values, errors, action="/admin/profile", status_code=400)
    try:
        await run_in_threadpool(save_profile, values)
    except Exception:
        log.exception("Could not save profile")
        _delete_files(new_urls)
        return _form_page(request, PROFILE, values, ["Could not save. Please try again."],
                          action="/admin/profile", status_code=503)
    _delete_files(old_urls)
    return _redirect("/admin/profile", "saved")


def _current_profile() -> dict:
    with SessionLocal() as db:
        row = db.get(SiteSettings, 1)
        return {"photo": row.photo, "resume": row.resume} if row else {}


# ---------------------------------------------------------------------------
# Generic list / add / edit / delete / move  (projects, experience, skills, certifications)
# ---------------------------------------------------------------------------
@router.get("/{resource}")
def list_items(request: Request, resource: str, db: Session = Depends(get_db), flash: str = ""):
    res = get_resource(resource)
    items = db.scalars(select(res.model).order_by(res.model.position, res.model.id)).all()
    rows = [{"id": i.id, "title": getattr(i, res.title), "subtitle": res.subtitle(i).strip(),
             "badge": res.badge(i)} for i in items]
    return _page(request, "admin_list.html", title=res.plural, res=res, rows=rows, flash=FLASH.get(flash))


@router.get("/{resource}/new")
def new_form(request: Request, resource: str):
    res = get_resource(resource)
    return _form_page(request, res, dict(res.defaults), [], action=f"/admin/{res.key}/new")


@router.post("/{resource}/new")
async def create_item(request: Request, resource: str, _csrf: None = Depends(csrf_protect)):
    res = get_resource(resource)
    action = f"/admin/{res.key}/new"
    form = await request.form()
    values, files = parse_form(res.fields, form)
    errors = validate(res.fields, values)
    new_urls = []
    if not errors:
        file_errors, new_urls, _old = await apply_uploads(res.fields, values, files, {})
        errors += file_errors
    if errors:
        _delete_files(new_urls)
        for f in res.fields:
            if f.kind in ("image", "pdf"):
                values[f.name] = ""
        return _form_page(request, res, values, errors, action=action, status_code=400)
    try:
        await run_in_threadpool(save_item, res, None, values)
    except Exception:
        log.exception("Could not create %s", res.key)
        _delete_files(new_urls)
        return _form_page(request, res, values, ["Could not save. Please try again."],
                          action=action, status_code=503)
    return _redirect(f"/admin/{res.key}", "saved")


@router.get("/{resource}/{item_id}/edit")
def edit_form(request: Request, resource: str, item_id: int, db: Session = Depends(get_db)):
    res = get_resource(resource)
    item = db.get(res.model, item_id)
    if item is None:
        raise HTTPException(status_code=404)
    return _form_page(request, res, _item_values(res, item), [],
                      action=f"/admin/{res.key}/{item_id}/edit", item_id=item_id)


@router.post("/{resource}/{item_id}/edit")
async def update_item(request: Request, resource: str, item_id: int, _csrf: None = Depends(csrf_protect)):
    res = get_resource(resource)
    action = f"/admin/{res.key}/{item_id}/edit"
    current = await run_in_threadpool(load_values, res, item_id)
    if current is None:
        raise HTTPException(status_code=404)
    form = await request.form()
    values, files = parse_form(res.fields, form)
    errors = validate(res.fields, values)
    new_urls, old_urls = [], []
    if not errors:
        file_errors, new_urls, old_urls = await apply_uploads(res.fields, values, files, current)
        errors += file_errors
    if errors:
        _delete_files(new_urls)
        for f in res.fields:
            if f.kind in ("image", "pdf"):
                values[f.name] = current.get(f.name, "")
        return _form_page(request, res, values, errors, action=action, item_id=item_id, status_code=400)
    try:
        found = await run_in_threadpool(save_item, res, item_id, values)
    except Exception:
        log.exception("Could not update %s %s", res.key, item_id)
        _delete_files(new_urls)
        return _form_page(request, res, values, ["Could not save. Please try again."],
                          action=action, item_id=item_id, status_code=503)
    if not found:
        _delete_files(new_urls)
        raise HTTPException(status_code=404)
    _delete_files(old_urls)
    return _redirect(f"/admin/{res.key}", "saved")


@router.post("/{resource}/{item_id}/delete")
def delete_item(resource: str, item_id: int, db: Session = Depends(get_db),
                _csrf: None = Depends(csrf_protect)):
    res = get_resource(resource)
    item = db.get(res.model, item_id)
    if item is None:
        raise HTTPException(status_code=404)
    files = [getattr(item, f.name) for f in res.fields if f.kind in ("image", "pdf")]
    db.delete(item)
    db.commit()
    content.refresh()
    _delete_files(files)
    return _redirect(f"/admin/{res.key}", "deleted")


@router.post("/{resource}/{item_id}/move")
def move_item(resource: str, item_id: int, direction: str = Form(""), db: Session = Depends(get_db),
              _csrf: None = Depends(csrf_protect)):
    res = get_resource(resource)
    if direction not in ("up", "down"):
        raise HTTPException(status_code=400, detail="Bad direction")
    items = db.scalars(select(res.model).order_by(res.model.position, res.model.id)).all()
    for number, item in enumerate(items, 1):          # make positions 1..n so swapping is always safe
        item.position = number
    index = next((n for n, item in enumerate(items) if item.id == item_id), None)
    if index is None:
        raise HTTPException(status_code=404)
    other = index - 1 if direction == "up" else index + 1
    if 0 <= other < len(items):
        items[index].position, items[other].position = items[other].position, items[index].position
    db.commit()
    content.refresh()
    return _redirect(f"/admin/{res.key}", "moved")
