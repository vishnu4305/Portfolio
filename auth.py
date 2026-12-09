"""Admin authentication: PBKDF2 password hashes + a JWT in an HttpOnly cookie."""
import hashlib
import hmac
import secrets
import time

import jwt
from fastapi import Request

import config

COOKIE = "admin_session"
ALGO = "HS256"


class NotAuthenticated(Exception):
    pass


def hash_password(password: str, iterations: int = 390_000) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), iterations)
    return f"pbkdf2_sha256${iterations}${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iterations, salt, expected = stored.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations))
        return hmac.compare_digest(digest.hex(), expected)
    except (ValueError, AttributeError):
        return False


def create_token(username: str) -> str:
    now = int(time.time())
    payload = {"sub": username, "iat": now, "exp": now + config.ADMIN_SESSION_HOURS * 3600}
    return jwt.encode(payload, config.SECRET_KEY, algorithm=ALGO)


def current_admin(request: Request):
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    try:
        data = jwt.decode(token, config.SECRET_KEY, algorithms=[ALGO])
    except jwt.PyJWTError:
        return None
    return data.get("sub") if data.get("sub") == config.ADMIN_USERNAME else None


def require_admin(request: Request) -> str:
    user = current_admin(request)
    if not user:
        raise NotAuthenticated()
    return user


def set_login_cookie(response, token: str):
    response.set_cookie(
        COOKIE, token,
        max_age=config.ADMIN_SESSION_HOURS * 3600,
        httponly=True,                # JavaScript cannot read it
        secure=config.IS_PROD,        # HTTPS only in production
        samesite="lax",               # not sent on cross-site POSTs
        path="/",
    )


def clear_login_cookie(response):
    response.delete_cookie(COOKIE, path="/")
