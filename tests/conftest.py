"""Shared pytest fixtures for the student portfolio test suite."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app import create_app  # noqa: E402


CSRF_META_RE = re.compile(r'<meta name="csrf-token" content="([^"]+)">')


@pytest.fixture()
def app(tmp_path: Path):
    """Create an isolated Flask app backed by a temporary SQLite database."""
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    test_app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret-key-for-pytest-only-0123456789abcdef",
            "DATA_DIR": data_dir,
            "DATABASE_PATH": data_dir / "portfolio.db",
            "PROFILE_PATH": PROJECT_ROOT / "student_profile.json",
            "RESUME_PDF_PATH": tmp_path / "sample-resume.pdf",
        }
    )
    yield test_app


@pytest.fixture()
def client(app):
    """Return a Flask test client."""
    return app.test_client()


def extract_csrf_token(html_bytes: bytes) -> str:
    """Extract the CSRF token from the rendered HTML meta tag."""
    html = html_bytes.decode("utf-8")
    match = CSRF_META_RE.search(html)
    assert match is not None, "CSRF meta tag not found in rendered HTML"
    return match.group(1)
