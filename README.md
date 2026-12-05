# Student Portfolio Website

A responsive, accessible student portfolio web application built with **Python Flask**, **Jinja2**, **HTML/CSS/JavaScript**, and **SQLite**.

## Features

- **Complete Portfolio Sections**: Hero introduction with profile avatar, availability status, social links, education timeline, categorized technical skills, certifications, achievements, project showcase with category filtering, downloadable sample PDF resume, and a validated contact form.
- **Easy Customization**: All student details, education, skills, certifications, achievements, and projects live in [`student_profile.json`](student_profile.json). Updating that file automatically syncs into SQLite on startup without disturbing stored contact messages.
- **Persistent SQLite Storage**: Schema and sample-data initialization run idempotently on startup under `DATA_DIR` (default `./data`). Contact form submissions are stored privately in SQLite and are never exposed on public endpoints.
- **Optional Delivery Service**: Supports storing messages strictly in SQLite (`CONTACT_DELIVERY_MODE=sqlite`) or forwarding notifications via SMTP (`smtp`) or webhook (`webhook`).
- **Real Downloadable PDF Resume**: Generates and serves `static/files/sample-resume.pdf` via `GET /resume/download`.
- **Security Controls**:
  - Environment-based secrets loaded via `python-dotenv`
  - Secure session cookies (`HttpOnly`, `SameSite=Lax`, configurable `Secure`)
  - CSRF protection (`Flask-WTF` `CSRFProtect`) on state-changing requests
  - Server-side & client-side input validation + honeypot spam protection
  - Strict security headers (`Content-Security-Policy`, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`)
- **Health Check**: `GET /health` verifies SQLite connectivity.

## Quick Start

1. **Create a virtual environment and install dependencies:**

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Configure environment variables:**

   Copy `.env.example` to `.env` if `.env` does not already exist, and set a fresh `SECRET_KEY`:

   ```bash
   cp .env.example .env
   python3 -c 'import secrets; print(secrets.token_hex(32))'
   ```

3. **Run the application:**

   ```bash
   python app.py
   ```

   The server listens on `http://0.0.0.0:8000` with `debug=False`.

## Customizing Student Details

1. Edit [`student_profile.json`](student_profile.json) with your own name, bio, education, skills, certifications, achievements, and projects.
2. Replace `static/images/profile-avatar.svg` (or update `avatar_url`) and project screenshots in `static/images/`.
3. Regenerate the downloadable sample PDF resume if desired:

   ```bash
   python resume_pdf.py
   ```

4. Restart `app.py` — the updated `student_profile.json` hash triggers an idempotent sync into SQLite while preserving `contact_messages`.

## Running Tests

Run the `pytest` suite:

```bash
pytest -v
```

## Docker & Compose

The repository includes `Dockerfile`, `.dockerignore`, and `compose.yaml` configured to run Gunicorn (`app:app`) on `0.0.0.0:8000`, map `127.0.0.1:8080:8000`, read `.env`, and persist SQLite data in the `portfolio_data` named volume at `/app/data` (`DATA_DIR=/app/data`).

1. Ensure `.env` exists (created from `.env.example` with a strong `SECRET_KEY`).
2. Start the container with Docker Compose:

   ```bash
   docker compose up --build -d
   ```

3. Verify readiness via the health check:

   ```bash
   curl http://127.0.0.1:8080/health
   ```

   Contact messages and portfolio data stored in `/app/data/portfolio.db` are preserved across container restarts in the `portfolio_data` volume.

## Key Endpoints

- `GET /` — Portfolio home page
- `POST /contact` — CSRF-protected contact form submission (supports HTML form POST and JSON `fetch`)
- `GET /resume/download` — Downloads the sample PDF resume
- `GET /health` — Health and SQLite readiness check
