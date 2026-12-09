"""Small input checks shared by the forms."""
import re

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_PASSWORD_BYTES = 72   # bcrypt only uses the first 72 bytes


def normalize_email(value: str) -> str:
    return value.strip().lower()


def email_ok(value: str) -> bool:
    return len(value) <= 254 and bool(EMAIL_RE.match(value))


def password_problem(password: str) -> str | None:
    if len(password) < 8:
        return "Password must be at least 8 characters."
    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        return "Password is too long (72 bytes maximum)."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "Password must include at least one letter and one number."
    return None


URL_RE = re.compile(r"^https?://[^\s<>\"']+$")


def url_ok(value: str) -> bool:
    """Only plain http(s) links: blocks javascript: and data: URLs."""
    return bool(URL_RE.match(value))
