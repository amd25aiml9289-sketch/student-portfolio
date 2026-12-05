"""Tests for core routes, portfolio rendering, health check, PDF resume, and DB idempotency."""

from __future__ import annotations

from pathlib import Path

from db import get_connection, init_db


def test_home_page_renders_all_portfolio_sections(client):
    resp = client.get("/")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    # Profile, photo, intro
    assert "Jordan Rivera" in body
    assert "/static/images/profile-avatar.svg" in body
    assert "Education Timeline" in body
    assert "Technical Skills" in body
    assert "Certifications" in body
    assert "Achievements" in body
    assert "Project Showcase" in body
    assert "Download Sample Resume" in body
    assert "Contact Me" in body

    # Project showcase details: description, technologies, screenshots, links
    assert "StudyPulse" in body
    assert "/static/images/project-studypulse.svg" in body
    assert "Live Demo" in body
    assert "Source Repository" in body
    assert "SQLite" in body


def test_health_endpoint_ok(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data == {"status": "ok", "database": "ok"}


def test_health_endpoint_reports_503_when_db_fails(app, client, monkeypatch):
    monkeypatch.setattr("app.check_database_health", lambda _path: False)
    resp = client.get("/health")
    assert resp.status_code == 503
    assert resp.get_json() == {"status": "error", "database": "unavailable"}


def test_resume_pdf_download(client):
    resp = client.get("/resume/download")
    assert resp.status_code == 200
    assert resp.mimetype == "application/pdf"
    content_disp = resp.headers.get("Content-Disposition", "")
    assert "attachment" in content_disp
    assert ".pdf" in content_disp.lower()
    assert resp.data.startswith(b"%PDF-1.4")
    assert b"%%EOF" in resp.data[-32:]


def test_init_db_is_idempotent(app):
    db_path = Path(app.config["DATABASE_PATH"])
    profile_path = Path(app.config["PROFILE_PATH"])

    with get_connection(db_path) as conn:
        initial_projects = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
        initial_edu = conn.execute("SELECT COUNT(*) FROM education").fetchone()[0]
        initial_skills = conn.execute("SELECT COUNT(*) FROM skills").fetchone()[0]
        conn.execute(
            "INSERT INTO contact_messages (name, email, inquiry_type, subject, message) "
            "VALUES ('Tester', 'tester@example.com', 'general', 'Hello', 'Preserved across init')"
        )
        conn.commit()

    # Re-run initialization multiple times (both normal and forced sync)
    init_db(db_path, profile_path, force_sync=False)
    init_db(db_path, profile_path, force_sync=True)

    with get_connection(db_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0] == initial_projects
        assert conn.execute("SELECT COUNT(*) FROM education").fetchone()[0] == initial_edu
        assert conn.execute("SELECT COUNT(*) FROM skills").fetchone()[0] == initial_skills
        assert conn.execute("SELECT COUNT(*) FROM contact_messages").fetchone()[0] == 1


def test_unknown_route_returns_404(client):
    resp = client.get("/does-not-exist")
    assert resp.status_code == 404
    assert "Page not found" in resp.get_data(as_text=True)
