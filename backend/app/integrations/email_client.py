import smtplib
from email.message import EmailMessage
from typing import Any, Dict

from app.core.config import get_settings

settings = get_settings()


def send_email_notification(to_email: str, subject: str, body: str) -> Dict[str, Any]:
    """
    Send optional email via SMTP when configured; otherwise return an honest
    demonstration adapter status without claiming an external email was sent.
    """
    if not settings.EMAIL_NOTIFICATIONS_ENABLED or not settings.SMTP_HOST.strip():
        return {
            "dispatched": False,
            "mode": "in_app_only_smtp_not_configured",
            "recipient": to_email,
            "subject": subject,
        }

    msg = EmailMessage()
    msg["From"] = settings.SMTP_FROM_EMAIL
    msg["To"] = to_email
    msg["Subject"] = f"[CRISYNQ] {subject}"
    msg.set_content(body)

    try:
        with smtplib.SMTP(settings.SMTP_HOST.strip(), settings.SMTP_PORT, timeout=8) as server:
            server.starttls()
            if settings.SMTP_USER.strip() and settings.SMTP_PASSWORD.strip():
                server.login(settings.SMTP_USER.strip(), settings.SMTP_PASSWORD.strip())
            server.send_message(msg)
        return {
            "dispatched": True,
            "mode": "smtp_live",
            "recipient": to_email,
            "subject": subject,
        }
    except Exception as exc:
        return {
            "dispatched": False,
            "mode": f"smtp_error:{type(exc).__name__}",
            "recipient": to_email,
            "subject": subject,
        }
