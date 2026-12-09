"""Registration, login, logout, account page and a small JWT API."""
import logging

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import ratelimit
import security
import settings
import validators
from database import get_db, utcnow
from deps import claims_from_request, csrf_protect, require_user
from models import ContactMessage, User
from web import (client_ip, clear_auth_cookie, render, rotate_csrf, safe_next,
                 set_auth_cookie)

log = logging.getLogger("portfolio")
router = APIRouter()

LOGIN_LIMIT, LOGIN_WINDOW = 10, 600          # 10 failed logins per 10 minutes per IP
REGISTER_LIMIT, REGISTER_WINDOW = 5, 3600    # 5 sign-ups per hour per IP
DB_ERROR = "Sorry, the service is unavailable right now. Please try again later."


def _page(request, template, *, status_code=200, **ctx):
    return render(request, template, status_code=status_code, csrf=True, no_store=True, **ctx)


def authenticate(db: Session, email: str, password: str) -> User | None:
    """Check credentials. Always runs one bcrypt comparison so timing doesn't reveal valid emails."""
    user = db.scalar(select(User).where(User.email == validators.normalize_email(email)))
    stored = user.password_hash if user else security.DUMMY_HASH
    too_long = len(password.encode("utf-8")) > validators.MAX_PASSWORD_BYTES
    ok = security.verify_password(password, stored) and not too_long
    return user if (user and ok and user.is_active) else None


def _logged_in_redirect(user: User, target: str) -> RedirectResponse:
    response = RedirectResponse(target, status_code=303)
    set_auth_cookie(response, security.create_access_token(user))
    rotate_csrf(response)   # new CSRF secret after a privilege change
    return response


# ---------- Register ----------------------------------------------------------
@router.get("/register")
def register_page(request: Request):
    if claims_from_request(request):
        return RedirectResponse("/account", status_code=303)
    return _page(request, "register.html", title="Create account", values={}, error=None,
                 description="Create an account.")


@router.post("/register")
def register(
    request: Request,
    db: Session = Depends(get_db),
    name: str = Form(""),
    email: str = Form(""),
    password: str = Form(""),
    confirm: str = Form(""),
    website: str = Form(""),   # honeypot
    _csrf: None = Depends(csrf_protect),
):
    if website.strip():
        return RedirectResponse("/login", status_code=303)   # pretend success to bots

    def fail(message, status=400):
        return _page(request, "register.html", status_code=status, title="Create account",
                     values={"name": name, "email": email}, error=message,
                     description="Create an account.")

    ip_key = f"register:{client_ip(request)}"
    if ratelimit.is_blocked(ip_key, REGISTER_LIMIT, REGISTER_WINDOW):
        return fail("Too many sign-up attempts. Please try again later.", 429)
    ratelimit.record(ip_key)

    name, email = name.strip(), validators.normalize_email(email)
    if not name or len(name) > 100:
        return fail("Please enter your name (100 characters max).")
    if not validators.email_ok(email):
        return fail("Please enter a valid email address.")
    problem = validators.password_problem(password)
    if problem:
        return fail(problem)
    if password != confirm:
        return fail("The two passwords do not match.")

    try:
        if db.scalar(select(User.id).where(User.email == email)):
            return fail("An account with this email already exists.")
        user = User(name=name, email=email, password_hash=security.hash_password(password))
        db.add(user)
        db.commit()
    except IntegrityError:          # two sign-ups with the same email at the same moment
        db.rollback()
        return fail("An account with this email already exists.")
    except Exception:
        db.rollback()
        log.exception("Registration failed")
        return fail(DB_ERROR, 503)

    return _logged_in_redirect(user, "/account")


# ---------- Login -------------------------------------------------------------
@router.get("/login")
def login_page(request: Request, next: str = ""):
    if claims_from_request(request):
        return RedirectResponse("/account", status_code=303)
    return _page(request, "login.html", title="Log in", values={}, error=None,
                 next=safe_next(next, ""), description="Log in to your account.")


@router.post("/login")
def login(
    request: Request,
    db: Session = Depends(get_db),
    email: str = Form(""),
    password: str = Form(""),
    next: str = Form(""),
    _csrf: None = Depends(csrf_protect),
):
    def fail(message, status=400):
        return _page(request, "login.html", status_code=status, title="Log in",
                     values={"email": email}, error=message, next=safe_next(next, ""),
                     description="Log in to your account.")

    ip_key = f"login:{client_ip(request)}"
    if ratelimit.is_blocked(ip_key, LOGIN_LIMIT, LOGIN_WINDOW):
        return fail("Too many failed attempts. Please wait a few minutes and try again.", 429)

    try:
        user = authenticate(db, email, password)
        if user is None:
            ratelimit.record(ip_key)
            return fail("Invalid email or password.")   # same message for unknown email and wrong password
        user.last_login_at = utcnow()
        db.commit()
    except Exception:
        db.rollback()
        log.exception("Login failed")
        return fail(DB_ERROR, 503)

    return _logged_in_redirect(user, safe_next(next))


# ---------- Logout ------------------------------------------------------------
@router.post("/logout")
def logout(_csrf: None = Depends(csrf_protect)):
    response = RedirectResponse("/", status_code=303)
    clear_auth_cookie(response)
    rotate_csrf(response)
    return response


# ---------- Account page ------------------------------------------------------
@router.get("/account")
def account(request: Request, user: User = Depends(require_user), db: Session = Depends(get_db)):
    messages = db.scalars(
        select(ContactMessage).where(ContactMessage.user_id == user.id)
        .order_by(ContactMessage.id.desc()).limit(50)
    ).all()
    return _page(request, "account.html", title="Your account", user=user, messages=messages,
                 description="Your account.", noindex=True)


# ---------- JWT API (for scripts, Postman, mobile apps) ------------------------------
class LoginIn(BaseModel):
    email: str
    password: str


@router.post("/api/token")
def api_token(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    from fastapi import HTTPException

    ip_key = f"login:{client_ip(request)}"
    if ratelimit.is_blocked(ip_key, LOGIN_LIMIT, LOGIN_WINDOW):
        raise HTTPException(status_code=429, detail="Too many failed attempts. Try again later.")
    user = authenticate(db, body.email, body.password)
    if user is None:
        ratelimit.record(ip_key)
        raise HTTPException(status_code=401, detail="Invalid email or password.",
                            headers={"WWW-Authenticate": "Bearer"})
    return {
        "access_token": security.create_access_token(user),
        "token_type": "bearer",
        "expires_in": settings.ACCESS_TOKEN_MINUTES * 60,
    }


@router.get("/api/me")
def api_me(user: User = Depends(require_user)):
    return {"id": user.id, "name": user.name, "email": user.email, "role": user.role}
