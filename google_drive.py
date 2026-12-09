
import logging

from cryptography.fernet import Fernet
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from sqlalchemy.orm import Session

import settings
from models import GoogleDriveCredential

log = logging.getLogger("portfolio.google_drive")

SCOPES = ["https://www.googleapis.com/auth/drive.file"]


def encrypt_token(token: str) -> str:
    if not settings.GOOGLE_TOKEN_ENCRYPTION_KEY:
        raise RuntimeError("Google token encryption key is not configured.")

    cipher = Fernet(
        settings.GOOGLE_TOKEN_ENCRYPTION_KEY.encode()
    )
    return cipher.encrypt(token.encode()).decode()


def decrypt_token(token: str) -> str:
    if not settings.GOOGLE_TOKEN_ENCRYPTION_KEY:
        raise RuntimeError("Google token encryption key is not configured.")

    cipher = Fernet(
        settings.GOOGLE_TOKEN_ENCRYPTION_KEY.encode()
    )
    return cipher.decrypt(token.encode()).decode()


def save_refresh_token(db: Session, refresh_token: str) -> None:
    encrypted = encrypt_token(refresh_token)

    credential = db.get(GoogleDriveCredential, 1)

    if credential:
        credential.refresh_token_encrypted = encrypted
    else:
        credential = GoogleDriveCredential(
            id=1,
            refresh_token_encrypted=encrypted,
        )
        db.add(credential)

    db.commit()


def get_drive_service(db: Session):
    credential = db.get(GoogleDriveCredential, 1)

    if not credential:
        raise RuntimeError(
            "Google Drive is not connected. Connect it from the admin area."
        )

    refresh_token = decrypt_token(
        credential.refresh_token_encrypted
    )

    credentials = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=settings.GOOGLE_CLIENT_ID,
        client_secret=settings.GOOGLE_CLIENT_SECRET,
        scopes=SCOPES,
    )

    return build(
        "drive",
        "v3",
        credentials=credentials,
        cache_discovery=False,
    )
