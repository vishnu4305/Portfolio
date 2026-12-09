"""FastAPI dependencies: who is the user, are they an admin, is the CSRF token valid."""
import logging

from fastapi import Depends, Form, HTTPException, Request
from sqlalchemy.orm import Session
import security
import settings
from database import get_db
from models import User

log = logging.getLogger("portfolio")


def token_from_request(request: Request) -> str | None:
    """Browsers send the JWT in an HttpOnly cookie; API clients send 'Authorization: Bearer'."""
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return request.cookies.get(settings.ACCESS_COOKIE)


def claims_from_request(request: Request) -> dict | None:
    return security.decode_access_token(token_from_request(request))


def current_user_optional(request: Request, db: Session = Depends(get_db)) -> User | None:
    claims = claims_from_request(request)
    if not claims:
        return None
    try:
        user = db.get(User, int(claims["sub"]))
    except Exception:
        log.warning("Could not load user from token", exc_info=True)
        return None
    return user if user and user.is_active else None


def require_user(user: User | None = Depends(current_user_optional)) -> User:
    if user is None:
        raise HTTPException(status_code=401, detail="Login required",
                            headers={"WWW-Authenticate": "Bearer"})
    return user


def require_admin(user: User = Depends(require_user)) -> User:
    # Authorization reads the role from the database, not from the token.
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="You don't have access to this page.")
    return user


def csrf_protect(request: Request, csrf_token: str = Form("")) -> None:
    cookie = request.cookies.get(settings.CSRF_COOKIE, "")
    if not security.csrf_valid(cookie, csrf_token):
        raise HTTPException(
            status_code=403,
            detail="Security check failed. Please reload the page and try again.",
        )
