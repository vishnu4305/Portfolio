"""Privacy-friendly page-view logging. No cookies; the visitor id is a salted hash
of IP + user agent + date, so it cannot be traced back and rotates daily."""
import hashlib
import logging
import re
from datetime import date
from urllib.parse import urlparse

from fastapi import BackgroundTasks, Request

import auth
import config
import database as db
from utils import client_ip

log = logging.getLogger("portfolio.analytics")
BOT_RE = re.compile(r"bot|crawl|spider|slurp|preview|monitor|uptime|curl|python-requests", re.I)


def _log_view(path: str, referrer: str, visitor: str):
    try:
        db.execute("INSERT INTO page_views (path, referrer, visitor) VALUES (%s,%s,%s)",
                   (path[:255], referrer[:255], visitor))
    except Exception:  # noqa: BLE001
        log.exception("Could not record page view")


def track_view(request: Request, background_tasks: BackgroundTasks):
    """FastAPI dependency: record GET page views, skip bots and the admin."""
    ua = request.headers.get("user-agent", "")
    if request.method != "GET" or not ua or BOT_RE.search(ua) or auth.current_admin(request):
        return
    ref_host = urlparse(request.headers.get("referer", "")).netloc
    if ref_host == request.url.netloc:
        ref_host = ""
    visitor = hashlib.sha256(
        f"{client_ip(request)}|{ua}|{date.today()}|{config.SECRET_KEY}".encode()
    ).hexdigest()[:16]
    background_tasks.add_task(_log_view, request.url.path, ref_host, visitor)
