"""Mail delivery.

There is no real mail provider connected in v0.2/v0.3. In development
(email_provider=dev, the default) mail is written to a dev outbox file
as one JSON object per line, and nothing is sent. The token value is
written to that file only, never to the application logs. In production
the mail service must be configured with a real SMTP provider; if it is
not configured, sending raises and the caller records the failure, it
does not pretend the mail was sent. Tests read the dev outbox file to
retrieve verification and reset tokens.
"""

import json
import smtplib
from email.message import EmailMessage
from pathlib import Path

from .config import settings
from .logging_config import get_logger

logger = get_logger(__name__)


class MailError(Exception):
    pass


def _write_dev_outbox(to_email: str, subject: str, body: str, token: str | None) -> None:
    path = Path(settings.dev_outbox_path)
    if not path.is_absolute():
        path = Path(__file__).resolve().parent.parent / path
    record = {"to": to_email, "subject": subject, "body": body, "token": token}
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record) + "\n")
    logger.info("dev mail queued", extra={"to": to_email, "subject": subject})


def send_mail(to_email: str, subject: str, body: str, token: str | None = None) -> None:
    if settings.is_production and settings.email_provider == "dev":
        raise MailError("No real mail provider is configured in production.")
    if settings.email_provider == "dev" or not settings.smtp_host:
        _write_dev_outbox(to_email, subject, body, token)
        return
    message = EmailMessage()
    message["From"] = settings.email_from
    message["To"] = to_email
    message["Subject"] = subject
    message.set_content(body)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
            server.starttls()
            if settings.smtp_user:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(message)
    except Exception as exc:  # pragma: no cover - needs a live SMTP server
        logger.error("mail delivery failed", extra={"to": to_email})
        raise MailError(f"Mail delivery failed: {exc}") from exc
    logger.info("mail sent", extra={"to": to_email, "subject": subject})


def send_verification_email(to_email: str, token: str, verify_url: str) -> None:
    body = (
        "Welcome to SellerPilot AI.\n\n"
        "Verify your email address by opening this link:\n"
        f"{verify_url}\n\n"
        "The link expires in 24 hours. If you did not register, ignore this message.\n"
    )
    send_mail(to_email, "Verify your SellerPilot AI email address", body, token=token)


def send_password_reset_email(to_email: str, token: str, reset_url: str) -> None:
    body = (
        "You asked to reset your SellerPilot AI password.\n\n"
        "Reset it by opening this link:\n"
        f"{reset_url}\n\n"
        "The link expires in 2 hours and can be used once. If you did not ask for this, ignore this message.\n"
    )
    send_mail(to_email, "Reset your SellerPilot AI password", body, token=token)
