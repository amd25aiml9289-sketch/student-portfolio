"""Tests for contact form validation, SQLite persistence, privacy, and delivery modes."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from db import get_connection
from tests.conftest import extract_csrf_token


def test_contact_html_submission_persists_and_redirects(app, client):
    token = extract_csrf_token(client.get("/").data)

    resp = client.post(
        "/contact",
        data={
            "csrf_token": token,
            "name": "Morgan Ellis",
            "email": "morgan.ellis@example.com",
            "inquiry_type": "internship",
            "subject": "Summer Backend Internship",
            "message": "Hi Jordan, we loved your Flask and SQLite portfolio projects!",
            "website": "",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert "#contact" in resp.headers["Location"]

    with get_connection(Path(app.config["DATABASE_PATH"])) as conn:
        rows = conn.execute("SELECT * FROM contact_messages").fetchall()
        assert len(rows) == 1
        assert rows[0]["name"] == "Morgan Ellis"
        assert rows[0]["email"] == "morgan.ellis@example.com"
        assert rows[0]["inquiry_type"] == "internship"
        assert rows[0]["delivery_status"] == "stored"


def test_contact_ajax_json_submission(app, client):
    token = extract_csrf_token(client.get("/").data)

    resp = client.post(
        "/contact",
        data={
            "name": "Priya Patel",
            "email": "priya@example.org",
            "inquiry_type": "project",
            "subject": "Open Source Collaboration",
            "message": "Would you like to collaborate on a Python CLI tool this semester?",
            "website": "",
        },
        headers={
            "Accept": "application/json",
            "X-Requested-With": "fetch",
            "X-CSRFToken": token,
        },
    )
    assert resp.status_code == 201
    payload = resp.get_json()
    assert payload["ok"] is True

    with get_connection(Path(app.config["DATABASE_PATH"])) as conn:
        count = conn.execute("SELECT COUNT(*) FROM contact_messages").fetchone()[0]
        assert count == 1


def test_contact_validation_rejects_invalid_fields(app, client):
    token = extract_csrf_token(client.get("/").data)

    resp = client.post(
        "/contact",
        data={
            "name": "A",
            "email": "not-an-email",
            "inquiry_type": "invalid_choice",
            "subject": "Hi",
            "message": "Too short",
            "website": "",
        },
        headers={
            "Accept": "application/json",
            "X-Requested-With": "fetch",
            "X-CSRFToken": token,
        },
    )
    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["ok"] is False
    assert set(payload["errors"].keys()) == {
        "name",
        "email",
        "inquiry_type",
        "subject",
        "message",
    }

    with get_connection(Path(app.config["DATABASE_PATH"])) as conn:
        assert conn.execute("SELECT COUNT(*) FROM contact_messages").fetchone()[0] == 0


def test_contact_html_validation_preserves_inputs(client):
    token = extract_csrf_token(client.get("/").data)

    resp = client.post(
        "/contact",
        data={
            "csrf_token": token,
            "name": "Taylor Kim",
            "email": "bad-email",
            "inquiry_type": "general",
            "subject": "Question about your project",
            "message": "Here is a sufficiently long test message for validation.",
            "website": "",
        },
    )
    assert resp.status_code == 400
    html = resp.get_data(as_text=True)
    assert "Please enter a valid email address." in html
    assert 'value="Taylor Kim"' in html


def test_honeypot_blocks_spam_without_saving(app, client):
    token = extract_csrf_token(client.get("/").data)

    resp = client.post(
        "/contact",
        data={
            "name": "Bot User",
            "email": "bot@example.com",
            "inquiry_type": "general",
            "subject": "Buy something",
            "message": "Spam message content that should not be saved.",
            "website": "https://spam.example.com",
        },
        headers={
            "Accept": "application/json",
            "X-Requested-With": "fetch",
            "X-CSRFToken": token,
        },
    )
    assert resp.status_code == 201
    with get_connection(Path(app.config["DATABASE_PATH"])) as conn:
        assert conn.execute("SELECT COUNT(*) FROM contact_messages").fetchone()[0] == 0


def test_contact_messages_are_never_exposed_publicly(app, client):
    secret_message = "CONFIDENTIAL_RECRUITER_NOTE_987654"
    token = extract_csrf_token(client.get("/").data)

    resp = client.post(
        "/contact",
        data={
            "csrf_token": token,
            "name": "Recruiter One",
            "email": "recruiter@example.com",
            "inquiry_type": "fulltime",
            "subject": "Private Interview Invite",
            "message": secret_message,
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert secret_message not in resp.get_data(as_text=True)

    for path in ["/", "/messages", "/api/messages", "/contact/messages", "/admin"]:
        check = client.get(path)
        assert secret_message not in check.get_data(as_text=True)
        if path != "/":
            assert check.status_code in (404, 405)


def test_smtp_delivery_mode_when_configured(app, client, monkeypatch):
    monkeypatch.setenv("CONTACT_DELIVERY_MODE", "smtp")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.local")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("CONTACT_RECIPIENT_EMAIL", "owner@example.edu")

    mock_smtp = MagicMock()
    mock_smtp_cm = MagicMock()
    mock_smtp_cm.__enter__.return_value = mock_smtp
    monkeypatch.setattr("contact_service.smtplib.SMTP", lambda *_a, **_kw: mock_smtp_cm)

    token = extract_csrf_token(client.get("/").data)
    resp = client.post(
        "/contact",
        data={
            "name": "Samira Chen",
            "email": "samira@example.com",
            "inquiry_type": "general",
            "subject": "Testing SMTP delivery",
            "message": "Checking that SMTP delivery mode sends and records status.",
        },
        headers={
            "Accept": "application/json",
            "X-Requested-With": "fetch",
            "X-CSRFToken": token,
        },
    )
    assert resp.status_code == 201
    assert mock_smtp.send_message.called

    with get_connection(Path(app.config["DATABASE_PATH"])) as conn:
        row = conn.execute("SELECT delivery_status FROM contact_messages").fetchone()
        assert row["delivery_status"] == "delivered_smtp"
