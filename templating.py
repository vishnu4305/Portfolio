from datetime import datetime

from fastapi import Request
from fastapi.templating import Jinja2Templates

import config
import database as db
from utils import TTLCache

templates = Jinja2Templates(directory=config.BASE_DIR / "templates")
_cache = TTLCache(ttl=60)


def _datefmt(value, fmt="%d %b %Y"):
    return value.strftime(fmt) if hasattr(value, "strftime") else value


templates.env.filters["datefmt"] = _datefmt


def _has_blog() -> bool:
    return bool(_cache.get("has_blog", lambda: db.scalar(
        "SELECT COUNT(*) FROM posts WHERE is_published = 1")))


def base_context(request: Request) -> dict:
    return {
        "request": request,
        "theme": request.cookies.get("theme", "dark"),
        "year": datetime.now().year,
        "site": config,
        "has_blog": _has_blog(),
        "chat_enabled": config.CHAT_ENABLED,
    }


def render(request: Request, name: str, status_code: int = 200, **extra):
    ctx = base_context(request)
    ctx.update(extra)
    return templates.TemplateResponse(request=request, name=name, context=ctx, status_code=status_code)


def clear_cache():
    _cache.clear()
