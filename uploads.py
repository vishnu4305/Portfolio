
"""Safe validation and Google Drive storage for portfolio uploads."""

import io
import logging
import re
import uuid
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from PIL import Image, ImageOps
from googleapiclient.http import MediaIoBaseUpload

import settings
import google_drive
from database import SessionLocal

log = logging.getLogger("portfolio.uploads")

MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_PDF_BYTES = 5 * 1024 * 1024
MAX_SIDE = 1600

Image.MAX_IMAGE_PIXELS = 40_000_000

_NAME_RE = re.compile(r"^[0-9a-f]{32}\.(jpg|png|pdf)$")
_DRIVE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{10,}$")


class UploadError(ValueError):
    """Raised with a message safe to show to the admin."""


def _upload_to_drive(data: bytes, ext: str, mime_type: str) -> str:
    if not settings.GOOGLE_DRIVE_FOLDER_ID:
        raise UploadError("Google Drive folder is not configured.")

    name = f"{uuid.uuid4().hex}{ext}"

    with SessionLocal() as db:
        service = google_drive.get_drive_service(db)

        uploaded = service.files().create(
            body={
                "name": name,
                "parents": [settings.GOOGLE_DRIVE_FOLDER_ID],
            },
            media_body=MediaIoBaseUpload(
                io.BytesIO(data),
                mimetype=mime_type,
                resumable=False,
            ),
            fields="id",
        ).execute()

        file_id = uploaded["id"]

        try:
            service.permissions().create(
                fileId=file_id,
                body={
                    "type": "anyone",
                    "role": "reader",
                },
                fields="id",
            ).execute()
        except Exception:
            try:
                service.files().delete(fileId=file_id).execute()
            except Exception:
                log.exception("Could not clean up an incompletely shared Drive upload.")
            raise

    if ext == ".pdf":
        return f"https://drive.google.com/uc?export=download&id={file_id}"

    return f"https://drive.google.com/thumbnail?id={file_id}&sz=w1600"


def save_image(data: bytes) -> str:
    """Validate, remove metadata, resize and upload an image to Google Drive."""

    if not data:
        raise UploadError("The file is empty.")

    if len(data) > MAX_IMAGE_BYTES:
        raise UploadError("The image is too large (10 MB maximum).")

    try:
        Image.open(io.BytesIO(data)).verify()

        img = Image.open(io.BytesIO(data))

        if img.format not in ("JPEG", "PNG", "WEBP"):
            raise UploadError("Please upload a JPG, PNG or WebP image.")

        img = ImageOps.exif_transpose(img)

        has_alpha = (
            img.mode in ("RGBA", "LA")
            or (img.mode == "P" and "transparency" in img.info)
        )

        img.thumbnail((MAX_SIDE, MAX_SIDE))

        out = io.BytesIO()

        if has_alpha:
            img.convert("RGBA").save(out, "PNG", optimize=True)
            ext = ".png"
            mime_type = "image/png"
        else:
            img.convert("RGB").save(
                out,
                "JPEG",
                quality=85,
                optimize=True,
                progressive=True,
            )
            ext = ".jpg"
            mime_type = "image/jpeg"

    except UploadError:
        raise
    except Exception:
        raise UploadError("That file is not a valid image.")

    return _upload_to_drive(out.getvalue(), ext, mime_type)


def save_pdf(data: bytes) -> str:
    """Validate and upload a PDF to Google Drive."""

    if not data:
        raise UploadError("The file is empty.")

    if len(data) > MAX_PDF_BYTES:
        raise UploadError("The PDF is too large (5 MB maximum).")

    if not data.startswith(b"%PDF-"):
        raise UploadError("That file is not a valid PDF.")

    return _upload_to_drive(data, ".pdf", "application/pdf")


def delete_upload(url: str | None) -> None:
    """Delete only known local uploads or files stored in Google Drive."""

    if not url:
        return

    # Support old local uploads.
    if url.startswith("/uploads/"):
        name = url.rsplit("/", 1)[-1]

        if _NAME_RE.fullmatch(name):
            (settings.UPLOAD_DIR / name).unlink(missing_ok=True)

        return

    # Only accept the Google Drive URL formats generated above.
    parsed = urlparse(url)

    if parsed.scheme != "https" or parsed.hostname != "drive.google.com":
        return

    if parsed.path not in ("/thumbnail", "/uc"):
        return

    file_id = parse_qs(parsed.query).get("id", [""])[0]

    if not _DRIVE_ID_RE.fullmatch(file_id):
        return

    try:
        with SessionLocal() as db:
            service = google_drive.get_drive_service(db)
            service.files().delete(fileId=file_id).execute()
    except Exception:
        log.exception("Could not delete an old Google Drive upload.")


def media_path(url: str | None) -> Path | None:
    """Resolve legacy local upload and static URLs safely."""

    if not url:
        return None

    for prefix, root in (
        ("/uploads/", settings.UPLOAD_DIR),
        ("/static/", settings.STATIC_DIR),
    ):
        if url.startswith(prefix):
            path = (root / url[len(prefix):]).resolve()

            if root.resolve() in path.parents:
                return path

    return None
