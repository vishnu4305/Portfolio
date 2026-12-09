"""Optional email notification when someone sends a contact message."""
import logging
import os
import smtplib
from email.message import EmailMessage

log = logging.getLogger("portfolio")


def smtp_configured() -> bool:
    return all(os.getenv(k) for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "NOTIFY_TO"))


def send_notification(v: dict) -> bool:
    """Email a copy of the message to the site owner. Never raises."""
    if not smtp_configured():
        return False
    try:
        msg = EmailMessage()
        msg["Subject"] = "Portfolio: " + " ".join(v["subject"].split())[:120]
        msg["From"] = os.environ["SMTP_USER"]
        msg["To"] = os.environ["NOTIFY_TO"]
        msg["Reply-To"] = v["email"]
        msg.set_content(f"From: {v['name']} <{v['email']}>\nSubject: {v['subject']}\n\n{v['message']}\n")
        host, port = os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT", "587"))
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=10) as s:
                s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
                s.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=10) as s:
                s.starttls()
                s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
                s.send_message(msg)
        return True
    except Exception:
        log.exception("Failed to send notification email")
        return False
