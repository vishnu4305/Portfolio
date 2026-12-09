"""Safe handling of files uploaded from the admin pages (images and the resume PDF)."""
import io
import re
import uuid
from pathlib import Path

from PIL import Image, ImageOps

import settings

MAX_IMAGE_BYTES = 10 * 1024 * 1024   # raw upload limit; the saved copy is resized and much smaller
MAX_PDF_BYTES = 5 * 1024 * 1024
MAX_SIDE = 1600                       # longest side of saved images, in pixels
Image.MAX_IMAGE_PIXELS = 40_000_000   # refuse "decompression bomb" images

_NAME_RE = re.compile(r"^[0-9a-f]{32}\.(jpg|png|pdf)$")


class UploadError(ValueError):
    """Raised with a message that is safe to show to the admin."""


def _write(data: bytes, ext: str) -> str:
    settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}{ext}"          # random name: never trust the uploaded filename
    (settings.UPLOAD_DIR / name).write_bytes(data)
    return f"/uploads/{name}"


def save_image(data: bytes) -> str:
    """Validate by actually decoding the image, strip metadata, resize, re-encode, save."""
    if not data:
        raise UploadError("The file is empty.")
    if len(data) > MAX_IMAGE_BYTES:
        raise UploadError("The image is too large (10 MB maximum).")
    try:
        Image.open(io.BytesIO(data)).verify()
        img = Image.open(io.BytesIO(data))
        if img.format not in ("JPEG", "PNG", "WEBP"):
            raise UploadError("Please upload a JPG, PNG or WebP image.")
        img = ImageOps.exif_transpose(img)     # fix phone-photo rotation
        has_alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
        img.thumbnail((MAX_SIDE, MAX_SIDE))
        out = io.BytesIO()
        if has_alpha:
            img.convert("RGBA").save(out, "PNG", optimize=True)
            ext = ".png"
        else:
            img.convert("RGB").save(out, "JPEG", quality=85, optimize=True, progressive=True)
            ext = ".jpg"                       # re-encoding also removes EXIF data such as GPS location
    except UploadError:
        raise
    except Exception:
        raise UploadError("That file is not a valid image.")
    return _write(out.getvalue(), ext)


def save_pdf(data: bytes) -> str:
    if not data:
        raise UploadError("The file is empty.")
    if len(data) > MAX_PDF_BYTES:
        raise UploadError("The PDF is too large (5 MB maximum).")
    if not data.startswith(b"%PDF-"):
        raise UploadError("That file is not a valid PDF.")
    return _write(data, ".pdf")


def delete_upload(url: str | None) -> None:
    """Delete an uploaded file. Only files this module created can ever be removed."""
    if not url or not url.startswith("/uploads/"):
        return
    name = url.rsplit("/", 1)[-1]
    if _NAME_RE.match(name):
        (settings.UPLOAD_DIR / name).unlink(missing_ok=True)


def media_path(url: str | None) -> Path | None:
    """Map a public URL (/uploads/x.jpg or /static/...) to a file path, staying inside those folders."""
    if not url:
        return None
    for prefix, root in (("/uploads/", settings.UPLOAD_DIR), ("/static/", settings.STATIC_DIR)):
        if url.startswith(prefix):
            path = (root / url[len(prefix):]).resolve()
            if root.resolve() in path.parents:
                return path
    return None
