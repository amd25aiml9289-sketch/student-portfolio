"""Flask application factory and routes for the student portfolio website."""

from __future__ import annotations

import os
import secrets
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from flask import (
    Flask,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from flask_wtf.csrf import CSRFError, CSRFProtect

from contact_service import INQUIRY_TYPES, deliver_contact_notification, validate_contact_form
from db import (
    check_database_health,
    fetch_portfolio_context,
    init_db,
    save_contact_message,
)
from resume_pdf import ensure_sample_resume_pdf

BASE_DIR = Path(__file__).resolve().parent

csrf = CSRFProtect()


def _parse_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    """Create, configure, and initialize the Flask portfolio application."""
    load_dotenv(BASE_DIR / ".env")

    application = Flask(
        __name__,
        template_folder=str(BASE_DIR / "templates"),
        static_folder=str(BASE_DIR / "static"),
    )

    secret_key = (os.environ.get("SECRET_KEY") or "").strip() or secrets.token_hex(32)
    raw_data_dir = (os.environ.get("DATA_DIR") or "").strip() or "./data"
    data_dir = Path(raw_data_dir)
    if not data_dir.is_absolute():
        data_dir = (BASE_DIR / data_dir).resolve()

    profile_path = Path(
        os.environ.get("PROFILE_PATH") or str(BASE_DIR / "student_profile.json")
    )
    resume_pdf_path = Path(
        os.environ.get("RESUME_PDF_PATH")
        or str(BASE_DIR / "static" / "files" / "sample-resume.pdf")
    )

    application.config.update(
        SECRET_KEY=secret_key,
        DATA_DIR=str(data_dir),
        DATABASE_PATH=str(data_dir / "portfolio.db"),
        PROFILE_PATH=str(profile_path),
        RESUME_PDF_PATH=str(resume_pdf_path),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=_parse_bool(os.environ.get("SESSION_COOKIE_SECURE"), False),
        WTF_CSRF_TIME_LIMIT=3600,
        MAX_CONTENT_LENGTH=64 * 1024,
    )

    if test_config:
        application.config.update(test_config)
        # Keep DATA_DIR and DATABASE_PATH aligned if only one was overridden in tests
        if "DATA_DIR" in test_config and "DATABASE_PATH" not in test_config:
            application.config["DATABASE_PATH"] = str(Path(application.config["DATA_DIR"]) / "portfolio.db")

    db_path = Path(application.config["DATABASE_PATH"])
    prof_path = Path(application.config["PROFILE_PATH"])
    pdf_path = Path(application.config["RESUME_PDF_PATH"])

    csrf.init_app(application)

    force_sync = _parse_bool(os.environ.get("PORTFOLIO_SYNC_ON_STARTUP"), False)
    init_db(db_path, prof_path, force_sync=force_sync)
    if prof_path.exists():
        ensure_sample_resume_pdf(prof_path, pdf_path, force=False)

    def _wants_json() -> bool:
        return (
            request.headers.get("X-Requested-With") in {"fetch", "XMLHttpRequest"}
            or request.accept_mimetypes.best == "application/json"
        )

    def _render_home(
        form_data: dict[str, Any] | None = None,
        errors: dict[str, str] | None = None,
        status_code: int = 200,
    ):
        context = fetch_portfolio_context(Path(application.config["DATABASE_PATH"]))
        return (
            render_template(
                "index.html",
                meta=context["meta"],
                profile=context["profile"],
                education=context["education"],
                skills=context["skills"],
                certifications=context["certifications"],
                achievements=context["achievements"],
                projects=context["projects"],
                project_categories=context["project_categories"],
                inquiry_types=INQUIRY_TYPES,
                form_data=form_data or {},
                errors=errors or {},
            ),
            status_code,
        )

    @application.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "object-src 'none'; base-uri 'self'; frame-ancestors 'self'; form-action 'self'",
        )
        return response

    @application.errorhandler(CSRFError)
    def handle_csrf_error(error: CSRFError):
        if _wants_json():
            return (
                jsonify(
                    {
                        "ok": False,
                        "message": "Security verification failed. Please reload and try again.",
                        "errors": {"form": error.description},
                    }
                ),
                400,
            )
        return _render_home(
            form_data=request.form,
            errors={"form": "Security verification failed. Please reload the page and submit again."},
            status_code=400,
        )

    @application.errorhandler(404)
    def handle_not_found(_error):
        context = fetch_portfolio_context(Path(application.config["DATABASE_PATH"]))
        return render_template("404.html", meta=context["meta"], profile=context["profile"]), 404

    @application.errorhandler(500)
    def handle_internal_error(_error):
        return render_template("500.html"), 500

    @application.get("/")
    def index():
        return _render_home()

    @application.get("/health")
    def health():
        try:
            db_ok = check_database_health(Path(application.config["DATABASE_PATH"]))
        except Exception:  # noqa: BLE001
            db_ok = False
        if db_ok:
            return jsonify({"status": "ok", "database": "ok"}), 200
        return jsonify({"status": "error", "database": "unavailable"}), 503

    @application.get("/resume/download")
    def download_resume():
        target_pdf = Path(application.config["RESUME_PDF_PATH"])
        target_profile = Path(application.config["PROFILE_PATH"])
        if not target_pdf.is_file() and target_profile.is_file():
            ensure_sample_resume_pdf(target_profile, target_pdf, force=False)
        if not target_pdf.is_file():
            return jsonify({"error": "Resume PDF not found."}), 404

        context = fetch_portfolio_context(Path(application.config["DATABASE_PATH"]))
        download_name = context.get("profile", {}).get(
            "resume_filename", "Jordan_Rivera_Sample_Resume.pdf"
        )
        inline = request.args.get("inline") == "1"
        return send_file(
            target_pdf,
            mimetype="application/pdf",
            as_attachment=not inline,
            download_name=download_name,
        )

    @application.post("/contact")
    def submit_contact():
        submission, errors, is_honeypot = validate_contact_form(request.form)

        if is_honeypot:
            success_msg = "Thanks for reaching out! Your message has been received."
            if _wants_json():
                return jsonify({"ok": True, "message": success_msg}), 201
            flash(success_msg, "success")
            return redirect(url_for("index") + "#contact")

        if errors or submission is None:
            if _wants_json():
                return (
                    jsonify(
                        {
                            "ok": False,
                            "message": "Please correct the highlighted fields below.",
                            "errors": errors,
                        }
                    ),
                    400,
                )
            return _render_home(form_data=request.form, errors=errors, status_code=400)

        delivery_status, delivery_detail = deliver_contact_notification(submission)
        save_contact_message(
            Path(application.config["DATABASE_PATH"]),
            name=submission.name,
            email=submission.email,
            inquiry_type=submission.inquiry_type,
            subject=submission.subject,
            message=submission.message,
            delivery_status=delivery_status,
            delivery_detail=delivery_detail,
        )

        success_msg = "Thanks for reaching out! Your message has been received."
        if _wants_json():
            return jsonify({"ok": True, "message": success_msg}), 201

        flash(success_msg, "success")
        return redirect(url_for("index") + "#contact")

    return application


app = create_app()

if __name__ == "__main__":
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8000"))
    app.run(host=host, port=port, debug=False)
