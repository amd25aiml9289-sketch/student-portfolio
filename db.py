"""SQLite database initialization, idempotent sample seeding, and query helpers."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS app_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS portfolio_profile (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    site_title TEXT NOT NULL,
    site_description TEXT NOT NULL,
    is_sample_notice TEXT NOT NULL,
    full_name TEXT NOT NULL,
    initials TEXT NOT NULL,
    headline TEXT NOT NULL,
    tagline TEXT NOT NULL,
    location TEXT NOT NULL,
    availability TEXT NOT NULL,
    email TEXT NOT NULL,
    phone TEXT NOT NULL,
    avatar_url TEXT NOT NULL,
    avatar_alt TEXT NOT NULL,
    resume_filename TEXT NOT NULL,
    intro_paragraphs_json TEXT NOT NULL,
    highlights_json TEXT NOT NULL,
    social_links_json TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS education (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT UNIQUE NOT NULL,
    degree TEXT NOT NULL,
    institution TEXT NOT NULL,
    location TEXT NOT NULL DEFAULT '',
    period TEXT NOT NULL,
    gpa TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    coursework_json TEXT NOT NULL DEFAULT '[]',
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS skills (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT UNIQUE NOT NULL,
    category TEXT NOT NULL,
    items_json TEXT NOT NULL DEFAULT '[]',
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS certifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    issuer TEXT NOT NULL,
    issued_date TEXT NOT NULL,
    credential_id TEXT NOT NULL DEFAULT '',
    credential_url TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS achievements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    organization TEXT NOT NULL,
    date TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    period TEXT NOT NULL DEFAULT '',
    featured INTEGER NOT NULL DEFAULT 0,
    summary TEXT NOT NULL,
    description TEXT NOT NULL,
    technologies_json TEXT NOT NULL DEFAULT '[]',
    screenshot_url TEXT NOT NULL DEFAULT '',
    screenshot_alt TEXT NOT NULL DEFAULT '',
    demo_url TEXT NOT NULL DEFAULT '',
    repo_url TEXT NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS contact_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    inquiry_type TEXT NOT NULL DEFAULT 'general',
    subject TEXT NOT NULL,
    message TEXT NOT NULL,
    delivery_status TEXT NOT NULL DEFAULT 'stored',
    delivery_detail TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


def get_connection(db_path: Path) -> sqlite3.Connection:
    """Open a SQLite connection with Row factory and foreign keys enabled."""
    conn = sqlite3.connect(db_path, detect_types=sqlite3.PARSE_DECLTYPES, timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _compute_file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def init_db(
    db_path: Path,
    profile_path: Path,
    force_sync: bool = False,
) -> None:
    """Initialize SQLite schema and idempotently seed sample data from student_profile.json."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with get_connection(db_path) as conn:
        conn.executescript(SCHEMA_SQL)

        if not profile_path.exists():
            conn.commit()
            return

        current_hash = _compute_file_sha256(profile_path)
        row = conn.execute(
            "SELECT value FROM app_meta WHERE key = 'profile_seed_hash'"
        ).fetchone()
        existing_hash = row["value"] if row else None

        if existing_hash == current_hash and not force_sync:
            conn.commit()
            return

        with profile_path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)

        _seed_portfolio_data(conn, data)
        conn.execute(
            """
            INSERT INTO app_meta (key, value) VALUES ('profile_seed_hash', ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (current_hash,),
        )
        conn.commit()


def _seed_portfolio_data(conn: sqlite3.Connection, data: dict[str, Any]) -> None:
    """Upsert portfolio content idempotently without touching contact_messages."""
    meta = data.get("meta", {})
    profile = data.get("profile", {})

    conn.execute(
        """
        INSERT INTO portfolio_profile (
            id, site_title, site_description, is_sample_notice,
            full_name, initials, headline, tagline, location, availability,
            email, phone, avatar_url, avatar_alt, resume_filename,
            intro_paragraphs_json, highlights_json, social_links_json, updated_at
        ) VALUES (
            1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP
        )
        ON CONFLICT(id) DO UPDATE SET
            site_title = excluded.site_title,
            site_description = excluded.site_description,
            is_sample_notice = excluded.is_sample_notice,
            full_name = excluded.full_name,
            initials = excluded.initials,
            headline = excluded.headline,
            tagline = excluded.tagline,
            location = excluded.location,
            availability = excluded.availability,
            email = excluded.email,
            phone = excluded.phone,
            avatar_url = excluded.avatar_url,
            avatar_alt = excluded.avatar_alt,
            resume_filename = excluded.resume_filename,
            intro_paragraphs_json = excluded.intro_paragraphs_json,
            highlights_json = excluded.highlights_json,
            social_links_json = excluded.social_links_json,
            updated_at = CURRENT_TIMESTAMP
        """,
        (
            meta.get("site_title", "Student Portfolio"),
            meta.get("site_description", ""),
            meta.get("is_sample_notice", ""),
            profile.get("full_name", "Student Name"),
            profile.get("initials", "SN"),
            profile.get("headline", ""),
            profile.get("tagline", ""),
            profile.get("location", ""),
            profile.get("availability", ""),
            profile.get("email", ""),
            profile.get("phone", ""),
            profile.get("avatar_url", "/static/images/profile-avatar.svg"),
            profile.get("avatar_alt", "Student profile portrait"),
            profile.get("resume_filename", "Sample_Resume.pdf"),
            json.dumps(profile.get("intro_paragraphs", [])),
            json.dumps(profile.get("highlights", [])),
            json.dumps(profile.get("social_links", [])),
        ),
    )

    for idx, edu in enumerate(data.get("education", [])):
        conn.execute(
            """
            INSERT INTO education (
                slug, degree, institution, location, period, gpa, summary, coursework_json, sort_order
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(slug) DO UPDATE SET
                degree = excluded.degree,
                institution = excluded.institution,
                location = excluded.location,
                period = excluded.period,
                gpa = excluded.gpa,
                summary = excluded.summary,
                coursework_json = excluded.coursework_json,
                sort_order = excluded.sort_order
            """,
            (
                edu["slug"],
                edu["degree"],
                edu["institution"],
                edu.get("location", ""),
                edu["period"],
                edu.get("gpa", ""),
                edu.get("summary", ""),
                json.dumps(edu.get("coursework", [])),
                idx,
            ),
        )

    for idx, skill_group in enumerate(data.get("skills", [])):
        conn.execute(
            """
            INSERT INTO skills (slug, category, items_json, sort_order)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(slug) DO UPDATE SET
                category = excluded.category,
                items_json = excluded.items_json,
                sort_order = excluded.sort_order
            """,
            (
                skill_group["slug"],
                skill_group["category"],
                json.dumps(skill_group.get("items", [])),
                idx,
            ),
        )

    for idx, cert in enumerate(data.get("certifications", [])):
        conn.execute(
            """
            INSERT INTO certifications (
                slug, title, issuer, issued_date, credential_id, credential_url, description, sort_order
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(slug) DO UPDATE SET
                title = excluded.title,
                issuer = excluded.issuer,
                issued_date = excluded.issued_date,
                credential_id = excluded.credential_id,
                credential_url = excluded.credential_url,
                description = excluded.description,
                sort_order = excluded.sort_order
            """,
            (
                cert["slug"],
                cert["title"],
                cert["issuer"],
                cert["issued_date"],
                cert.get("credential_id", ""),
                cert.get("credential_url", ""),
                cert.get("description", ""),
                idx,
            ),
        )

    for idx, ach in enumerate(data.get("achievements", [])):
        conn.execute(
            """
            INSERT INTO achievements (
                slug, title, organization, date, category, description, sort_order
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(slug) DO UPDATE SET
                title = excluded.title,
                organization = excluded.organization,
                date = excluded.date,
                category = excluded.category,
                description = excluded.description,
                sort_order = excluded.sort_order
            """,
            (
                ach["slug"],
                ach["title"],
                ach["organization"],
                ach["date"],
                ach.get("category", ""),
                ach.get("description", ""),
                idx,
            ),
        )

    for idx, proj in enumerate(data.get("projects", [])):
        conn.execute(
            """
            INSERT INTO projects (
                slug, title, category, period, featured, summary, description,
                technologies_json, screenshot_url, screenshot_alt, demo_url, repo_url, sort_order
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(slug) DO UPDATE SET
                title = excluded.title,
                category = excluded.category,
                period = excluded.period,
                featured = excluded.featured,
                summary = excluded.summary,
                description = excluded.description,
                technologies_json = excluded.technologies_json,
                screenshot_url = excluded.screenshot_url,
                screenshot_alt = excluded.screenshot_alt,
                demo_url = excluded.demo_url,
                repo_url = excluded.repo_url,
                sort_order = excluded.sort_order
            """,
            (
                proj["slug"],
                proj["title"],
                proj["category"],
                proj.get("period", ""),
                1 if proj.get("featured") else 0,
                proj["summary"],
                proj["description"],
                json.dumps(proj.get("technologies", [])),
                proj.get("screenshot_url", ""),
                proj.get("screenshot_alt", ""),
                proj.get("demo_url", ""),
                proj.get("repo_url", ""),
                idx,
            ),
        )


def fetch_portfolio_context(db_path: Path) -> dict[str, Any]:
    """Load all public portfolio sections from SQLite (never returns contact_messages)."""
    with get_connection(db_path) as conn:
        profile_row = conn.execute(
            "SELECT * FROM portfolio_profile WHERE id = 1"
        ).fetchone()
        profile: dict[str, Any] = {}
        meta: dict[str, Any] = {}
        if profile_row:
            meta = {
                "site_title": profile_row["site_title"],
                "site_description": profile_row["site_description"],
                "is_sample_notice": profile_row["is_sample_notice"],
            }
            profile = {
                "full_name": profile_row["full_name"],
                "initials": profile_row["initials"],
                "headline": profile_row["headline"],
                "tagline": profile_row["tagline"],
                "location": profile_row["location"],
                "availability": profile_row["availability"],
                "email": profile_row["email"],
                "phone": profile_row["phone"],
                "avatar_url": profile_row["avatar_url"],
                "avatar_alt": profile_row["avatar_alt"],
                "resume_filename": profile_row["resume_filename"],
                "intro_paragraphs": json.loads(profile_row["intro_paragraphs_json"]),
                "highlights": json.loads(profile_row["highlights_json"]),
                "social_links": json.loads(profile_row["social_links_json"]),
            }

        education_rows = conn.execute(
            "SELECT * FROM education ORDER BY sort_order ASC, id ASC"
        ).fetchall()
        education = [
            {
                "slug": row["slug"],
                "degree": row["degree"],
                "institution": row["institution"],
                "location": row["location"],
                "period": row["period"],
                "gpa": row["gpa"],
                "summary": row["summary"],
                "coursework": json.loads(row["coursework_json"]),
            }
            for row in education_rows
        ]

        skill_rows = conn.execute(
            "SELECT * FROM skills ORDER BY sort_order ASC, id ASC"
        ).fetchall()
        skills = [
            {
                "slug": row["slug"],
                "category": row["category"],
                "items": json.loads(row["items_json"]),
            }
            for row in skill_rows
        ]

        cert_rows = conn.execute(
            "SELECT * FROM certifications ORDER BY sort_order ASC, id ASC"
        ).fetchall()
        certifications = [dict(row) for row in cert_rows]

        ach_rows = conn.execute(
            "SELECT * FROM achievements ORDER BY sort_order ASC, id ASC"
        ).fetchall()
        achievements = [dict(row) for row in ach_rows]

        project_rows = conn.execute(
            "SELECT * FROM projects ORDER BY sort_order ASC, id ASC"
        ).fetchall()
        projects = [
            {
                "slug": row["slug"],
                "title": row["title"],
                "category": row["category"],
                "period": row["period"],
                "featured": bool(row["featured"]),
                "summary": row["summary"],
                "description": row["description"],
                "technologies": json.loads(row["technologies_json"]),
                "screenshot_url": row["screenshot_url"],
                "screenshot_alt": row["screenshot_alt"],
                "demo_url": row["demo_url"],
                "repo_url": row["repo_url"],
            }
            for row in project_rows
        ]

        categories: list[str] = []
        for proj in projects:
            if proj["category"] not in categories:
                categories.append(proj["category"])

    return {
        "meta": meta,
        "profile": profile,
        "education": education,
        "skills": skills,
        "certifications": certifications,
        "achievements": achievements,
        "projects": projects,
        "project_categories": categories,
    }


def save_contact_message(
    db_path: Path,
    *,
    name: str,
    email: str,
    inquiry_type: str,
    subject: str,
    message: str,
    delivery_status: str,
    delivery_detail: str = "",
) -> int:
    """Persist a validated contact submission into SQLite."""
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO contact_messages (
                name, email, inquiry_type, subject, message, delivery_status, delivery_detail
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (name, email, inquiry_type, subject, message, delivery_status, delivery_detail),
        )
        conn.commit()
        return int(cursor.lastrowid)


def check_database_health(db_path: Path) -> bool:
    """Run a lightweight SQLite readiness check."""
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT 1 AS ok").fetchone()
        return bool(row and row["ok"] == 1)
