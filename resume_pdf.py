"""Pure-Python generator for a clean, valid single-page sample PDF resume."""

from __future__ import annotations

import json
import textwrap
from pathlib import Path
from typing import Any


def _escape_pdf_text(text: str) -> str:
    """Escape characters special to PDF string literals and normalize ASCII."""
    normalized = (
        text.replace("\u2013", "-")
        .replace("\u2014", "--")
        .replace("\u2022", "*")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
    )
    ascii_text = normalized.encode("latin-1", "replace").decode("latin-1")
    return ascii_text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_resume_pdf_bytes(profile_data: dict[str, Any]) -> bytes:
    """Render a structured single-page US Letter PDF resume from student_profile.json."""
    profile = profile_data.get("profile", {})
    education = profile_data.get("education", [])
    skills = profile_data.get("skills", [])
    projects = profile_data.get("projects", [])
    certifications = profile_data.get("certifications", [])
    achievements = profile_data.get("achievements", [])

    commands: list[str] = []
    y = 752
    left = 48
    max_width_chars = 92

    def add_text(
        text: str,
        x: int = left,
        font: str = "F1",
        size: int = 10,
        color: tuple[float, float, float] = (0.12, 0.16, 0.23),
        line_gap: int = 14,
    ) -> None:
        nonlocal y
        if y < 44:
            return
        r, g, b = color
        escaped = _escape_pdf_text(text)
        commands.append(
            f"BT /{font} {size} Tf {r:.3f} {g:.3f} {b:.3f} rg 1 0 0 1 {x} {y} Tm ({escaped}) Tj ET"
        )
        y -= line_gap

    def add_wrapped(
        text: str,
        indent: int = 0,
        font: str = "F1",
        size: int = 9,
        color: tuple[float, float, float] = (0.20, 0.25, 0.33),
        line_gap: int = 12,
    ) -> None:
        width = max(40, max_width_chars - (indent // 5))
        for line in textwrap.wrap(text, width=width):
            add_text(line, x=left + indent, font=font, size=size, color=color, line_gap=line_gap)

    def add_section_heading(title: str) -> None:
        nonlocal y
        y -= 6
        add_text(title.upper(), font="F2", size=10, color=(0.05, 0.46, 0.43), line_gap=5)
        commands.append(f"0.05 0.46 0.43 RG 0.8 w {left} {y} m 564 {y} l S")
        y -= 13

    # Header
    add_text(profile.get("full_name", "Student Name"), font="F2", size=20, color=(0.06, 0.09, 0.16), line_gap=20)
    add_text(profile.get("headline", ""), font="F1", size=11, color=(0.05, 0.46, 0.43), line_gap=15)
    contact_line = " | ".join(
        part
        for part in [
            profile.get("location", ""),
            profile.get("email", ""),
            profile.get("phone", ""),
        ]
        if part
    )
    add_text(contact_line, font="F1", size=9, color=(0.30, 0.35, 0.44), line_gap=14)

    # Summary
    add_section_heading("Profile Summary")
    for para in profile.get("intro_paragraphs", [])[:2]:
        add_wrapped(para, size=9, line_gap=12)
        y -= 2

    # Education
    add_section_heading("Education")
    for edu in education[:2]:
        header = f"{edu.get('degree', '')} - {edu.get('institution', '')} ({edu.get('period', '')})"
        add_wrapped(header, font="F2", size=10, color=(0.12, 0.16, 0.23), line_gap=13)
        details = []
        if edu.get("gpa"):
            details.append(f"GPA: {edu['gpa']}")
        if edu.get("summary"):
            details.append(edu["summary"])
        if details:
            add_wrapped(" | ".join(details), indent=8, size=9, line_gap=12)
        if edu.get("coursework"):
            add_wrapped(
                "Coursework: " + ", ".join(edu["coursework"][:6]),
                indent=8,
                size=8,
                color=(0.33, 0.39, 0.49),
                line_gap=11,
            )
        y -= 3

    # Technical Skills
    add_section_heading("Technical Skills")
    for group in skills[:4]:
        names = ", ".join(item.get("name", "") for item in group.get("items", []))
        add_wrapped(f"{group.get('category', '')}: {names}", size=9, line_gap=12)

    # Selected Projects
    add_section_heading("Projects")
    for proj in projects[:4]:
        techs = ", ".join(proj.get("technologies", []))
        add_text(f"{proj.get('title', '')} ({proj.get('period', '')})", font="F2", size=10, line_gap=12)
        add_wrapped(proj.get("summary", ""), indent=8, size=9, line_gap=11)
        if techs:
            add_wrapped(f"Technologies: {techs}", indent=8, size=8, color=(0.33, 0.39, 0.49), line_gap=11)
        y -= 2

    # Certifications & Achievements
    add_section_heading("Certifications & Achievements")
    for cert in certifications[:3]:
        add_wrapped(
            f"* {cert.get('title', '')} - {cert.get('issuer', '')} ({cert.get('issued_date', '')})",
            size=9,
            line_gap=11,
        )
    for ach in achievements[:3]:
        add_wrapped(
            f"* {ach.get('title', '')} - {ach.get('organization', '')} ({ach.get('date', '')})",
            size=9,
            line_gap=11,
        )

    stream_data = "\n".join(commands).encode("latin-1")

    objects: list[bytes] = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>\nendobj\n"
        ),
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>\nendobj\n",
        (
            f"6 0 obj\n<< /Length {len(stream_data)} >>\nstream\n".encode("latin-1")
            + stream_data
            + b"\nendstream\nendobj\n"
        ),
    ]

    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(len(output))
        output.extend(obj)

    xref_offset = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode("latin-1"))

    output.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("latin-1")
    )
    return bytes(output)


def ensure_sample_resume_pdf(profile_path: Path, pdf_path: Path, force: bool = False) -> Path:
    """Generate the sample PDF resume from student_profile.json if missing or forced."""
    if pdf_path.exists() and not force:
        return pdf_path
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    with profile_path.open("r", encoding="utf-8") as fh:
        profile_data = json.load(fh)
    pdf_bytes = build_resume_pdf_bytes(profile_data)
    pdf_path.write_bytes(pdf_bytes)
    return pdf_path


if __name__ == "__main__":
    base_dir = Path(__file__).resolve().parent
    out = ensure_sample_resume_pdf(
        base_dir / "student_profile.json",
        base_dir / "static" / "files" / "sample-resume.pdf",
        force=True,
    )
    print(f"Generated {out} ({out.stat().st_size} bytes)")
