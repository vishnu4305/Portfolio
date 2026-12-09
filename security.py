
"""Password hashing (bcrypt), JWT access tokens (PyJWT) and CSRF tokens."""

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

import settings


# ---------- Password hashing -----------------------------------------------
def hash_password(password: str) -> str:
    """bcrypt adds a random salt and stores it inside the hash string."""
    return bcrypt.hashpw(
        password.encode("utf-8"),
        bcrypt.gensalt(rounds=settings.BCRYPT_ROUNDS)
    ).decode()


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(
            password.encode("utf-8"),
            password_hash.encode("utf-8")
        )
    except ValueError:
        return False


# Used when the email is unknown, so login attempts take similar time.
DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


# ---------- JWT access tokens ----------------------------------------------
def create_access_token(user, expires_minutes: int | None = None) -> str:
    now = datetime.now(timezone.utc)

    minutes = (
        settings.ACCESS_TOKEN_MINUTES
        if expires_minutes is None
        else expires_minutes
    )

    payload = {
        "sub": str(user.id),
        "name": user.name,
        "role": user.role,
        "type": "access",
        "iss": settings.JWT_ISSUER,
        "iat": now,
        "exp": now + timedelta(minutes=minutes),
        "jti": secrets.token_hex(8),
    }

    return jwt.encode(
        payload,
        settings.SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM
    )


def decode_access_token(token: str | None) -> dict | None:
    """Return claims if the token is valid; otherwise return None."""

    if not token:
        return None

    try:
        claims = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            issuer=settings.JWT_ISSUER,
            leeway=5,
            options={"require": ["exp", "iat", "sub", "iss"]},
        )
    except jwt.PyJWTError:
        return None

    return claims if claims.get("type") == "access" else None


# ---------- CSRF protection -----------------------------------------------
def new_csrf_value() -> str:
    return secrets.token_urlsafe(32)


def csrf_token_for(cookie_value: str) -> str:
    """Create an HMAC token from the CSRF cookie."""

    return hmac.new(
        settings.SECRET_KEY.encode(),
        f"csrf:{cookie_value}".encode(),
        hashlib.sha256
    ).hexdigest()


def csrf_valid(cookie_value: str, form_token: str) -> bool:
    if not cookie_value or not form_token:
        return False

    return hmac.compare_digest(
        csrf_token_for(cookie_value),
        form_token
    )
