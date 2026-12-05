"""Security tests for CSRF protection, session cookies, headers, and XSS escaping."""

from __future__ import annotations

from pathlib import Path

from db import get_connection
from tests.conftest import extract_csrf_token


def test_contact_post_without_csrf_is_rejected(app, client):
    resp = client.post(
        "/contact",
        data={
            "name": "No CSRF",
            "email": "nocsrf@example.com",
            "inquiry_type": "general",
            "subject": "Missing Token",
            "message": "This request has no CSRF token and should fail.",
        },
        headers={"Accept": "application/json", "X-Requested-With": "fetch"},
    )
    assert resp.status_code == 400
    assert resp.get_json()["ok"] is False

    with get_connection(Path(app.config["DATABASE_PATH"])) as conn:
        assert conn.execute("SELECT COUNT(*) FROM contact_messages").fetchone()[0] == 0


def test_contact_post_with_invalid_csrf_is_rejected(client):
    client.get("/")
    resp = client.post(
        "/contact",
        data={
            "csrf_token": "tampered-invalid-token",
            "name": "Bad CSRF",
            "email": "badcsrf@example.com",
            "inquiry_type": "general",
            "subject": "Bad Token",
            "message": "This request has an invalid CSRF token.",
        },
    )
    assert resp.status_code == 400


def test_security_headers_and_session_cookie_flags(client):
    resp = client.get("/")
    assert resp.status_code == 200

    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "SAMEORIGIN"
    assert resp.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
    csp = resp.headers.get("Content-Security-Policy", "")
    assert "script-src 'self'" in csp
    assert "style-src 'self'" in csp

    set_cookie_headers = resp.headers.getlist("Set-Cookie")
    assert any("HttpOnly" in cookie and "SameSite=Lax" in cookie for cookie in set_cookie_headers)


def test_xss_payload_is_escaped_on_validation_rerender(client):
    token = extract_csrf_token(client.get("/").data)
    xss_payload = '<script>alert("xss")</script>'

    resp = client.post(
        "/contact",
        data={
            "csrf_token": token,
            "name": xss_payload,
            "email": "invalid-email",
            "inquiry_type": "general",
            "subject": "XSS Escape Check",
            "message": "Validation fails on email so form re-renders with escaped name.",
        },
    )
    assert resp.status_code == 400
    html = resp.get_data(as_text=True)
    assert '<script>alert("xss")</script>' not in html
    assert "&lt;script&gt;alert(&#34;xss&#34;)&lt;/script&gt;" in html
