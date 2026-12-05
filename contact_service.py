"""Contact form validation and optional external delivery service integration."""

from __future__ import annotations

import json
import os
import re
import smtplib
import urllib.error
import urllib.request
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Any, Mapping


EMAIL_REGEX = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$"
)

INQUIRY_TYPES: dict[str, str] = {
    "internship": "Internship / Co-op Opportunity",
    "fulltime": "Full-Time / New-Grad Role",
    "project": "Project Collaboration",
    "general": "General Question",
}


@dataclass(frozen=True)
class ContactSubmission:
    name: str
    email: str
    inquiry_type: str
    subject: str
    message: str


def validate_contact_form(form_data: Mapping[str, Any]) -> tuple[ContactSubmission | None, dict[str, str], bool]:
    """
    Validate contact form fields.

    Returns (submission_or_none, field_errors, is_honeypot_triggered).
    """
    honeypot = str(form_data.get("website", "") or "").strip()
    if honeypot:
        return None, {}, True

    name = str(form_data.get("name", "") or "").strip()
    email = str(form_data.get("email", "") or "").strip()
    inquiry_type = str(form_data.get("inquiry_type", "general") or "general").strip()
    subject = str(form_data.get("subject", "") or "").strip()
    message = str(form_data.get("message", "") or "").strip()

    errors: dict[str, str] = {}

    if not name:
        errors["name"] = "Please enter your name."
    elif len(name) < 2 or len(name) > 100:
        errors["name"] = "Name must be between 2 and 100 characters."

    if not email:
        errors["email"] = "Please enter your email address."
    elif len(email) > 254 or not EMAIL_REGEX.match(email):
        errors["email"] = "Please enter a valid email address."

    if inquiry_type not in INQUIRY_TYPES:
        errors["inquiry_type"] = "Please choose a valid inquiry type."

    if not subject:
        errors["subject"] = "Please enter a subject."
    elif len(subject) < 3 or len(subject) > 150:
        errors["subject"] = "Subject must be between 3 and 150 characters."

    if not message:
        errors["message"] = "Please enter a message."
    elif len(message) < 10 or len(message) > 3000:
        errors["message"] = "Message must be between 10 and 3000 characters."

    if errors:
        return None, errors, False

    return (
        ContactSubmission(
            name=name,
            email=email,
            inquiry_type=inquiry_type,
            subject=subject,
            message=message,
        ),
        {},
        False,
    )


def deliver_contact_notification(submission: ContactSubmission) -> tuple[str, str]:
    """
    Optionally forward a validated message to a configured delivery service.

    Modes (via CONTACT_DELIVERY_MODE):
      - 'sqlite' (default): stored locally in SQLite only.
      - 'smtp': send email notification via configured SMTP server.
      - 'webhook': POST JSON payload to CONTACT_WEBHOOK_URL.
    """
    mode = os.getenv("CONTACT_DELIVERY_MODE", "sqlite").strip().lower()

    if mode == "smtp":
        smtp_host = os.getenv("SMTP_HOST", "").strip()
        smtp_port = int(os.getenv("SMTP_PORT", "587"))
        smtp_user = os.getenv("SMTP_USER", "").strip()
        smtp_password = os.getenv("SMTP_PASSWORD", "").strip()
        recipient = os.getenv("CONTACT_RECIPIENT_EMAIL", "").strip()
        sender = os.getenv("SMTP_FROM_EMAIL", smtp_user or "portfolio@example.local").strip()

        if not smtp_host or not recipient:
            return "stored", "SMTP mode enabled without SMTP_HOST/CONTACT_RECIPIENT_EMAIL; stored in SQLite."

        msg = EmailMessage()
        msg["Subject"] = f"[Portfolio Contact] {submission.subject}"
        msg["From"] = sender
        msg["To"] = recipient
        msg["Reply-To"] = submission.email
        msg.set_content(
            f"Name: {submission.name}\n"
            f"Email: {submission.email}\n"
            f"Inquiry Type: {INQUIRY_TYPES.get(submission.inquiry_type, submission.inquiry_type)}\n\n"
            f"Message:\n{submission.message}\n"
        )
        try:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as client:
                if os.getenv("SMTP_USE_TLS", "true").strip().lower() in {"1", "true", "yes"}:
                    client.starttls()
                if smtp_user and smtp_password:
                    client.login(smtp_user, smtp_password)
                client.send_message(msg)
            return "delivered_smtp", f"Sent via SMTP host {smtp_host}"
        except Exception as exc:  # noqa: BLE001 - graceful fallback while message stays in SQLite
            return "stored_delivery_failed", f"SMTP delivery failed: {type(exc).__name__}"

    if mode == "webhook":
        webhook_url = os.getenv("CONTACT_WEBHOOK_URL", "").strip()
        if not webhook_url.startswith(("https://", "http://")):
            return "stored", "Webhook mode enabled without valid CONTACT_WEBHOOK_URL; stored in SQLite."

        payload = json.dumps(
            {
                "name": submission.name,
                "email": submission.email,
                "inquiry_type": submission.inquiry_type,
                "subject": submission.subject,
                "message": submission.message,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            webhook_url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return "delivered_webhook", f"Webhook status {resp.status}"
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            return "stored_delivery_failed", f"Webhook delivery failed: {type(exc).__name__}"

    return "stored", "Stored in SQLite"
