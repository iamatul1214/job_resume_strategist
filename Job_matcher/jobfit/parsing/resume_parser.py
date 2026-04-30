from __future__ import annotations

import io
import re
from pathlib import Path

import pdfplumber
from docx import Document

from jobfit.models import ParsedResume


SECTION_ALIASES = {
    "summary": "summary",
    "professional summary": "summary",
    "experience": "experience",
    "work experience": "experience",
    "professional experience": "experience",
    "employment history": "experience",
    "education": "education",
    "skills": "skills",
    "technical skills": "skills",
    "projects": "projects",
    "certifications": "certifications",
    "awards": "awards",
    "publications": "publications",
}


def _extract_pdf_text(file_bytes: bytes) -> str:
    pages: list[str] = []
    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            if text.strip():
                pages.append(text.strip())
    return "\n\n".join(pages).strip()


def _extract_docx_text(file_bytes: bytes) -> str:
    doc = Document(io.BytesIO(file_bytes))
    lines = [paragraph.text.strip() for paragraph in doc.paragraphs if paragraph.text.strip()]
    return "\n".join(lines).strip()


def _normalize_heading(line: str) -> str:
    clean = re.sub(r"[:\-]+$", "", line.strip().lower())
    clean = re.sub(r"\s+", " ", clean)
    return clean


def split_resume_sections(text: str) -> dict[str, str]:
    sections: dict[str, list[str]] = {}
    current_section = "general"
    sections[current_section] = []

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        normalized = _normalize_heading(line)
        is_heading = normalized in SECTION_ALIASES and len(line) <= 60
        if is_heading:
            current_section = SECTION_ALIASES[normalized]
            sections.setdefault(current_section, [])
            continue

        sections.setdefault(current_section, []).append(line)

    finalized = {name: "\n".join(lines).strip() for name, lines in sections.items() if lines}
    if not finalized:
        return {"general": text.strip()}
    return finalized


def _detect_parse_warning(text: str) -> str | None:
    if len(text.strip()) < 150:
        return "Parsed text is very short. Parsing may have failed."

    replacement_count = text.count("\ufffd")
    if replacement_count and replacement_count / max(len(text), 1) > 0.01:
        return "Parsed text contains encoding artifacts. Consider manual paste fallback."

    alpha_count = sum(ch.isalpha() for ch in text)
    if alpha_count / max(len(text), 1) < 0.35:
        return "Parsed text looks noisy. Consider manual paste fallback."

    return None


def parse_resume(file_name: str, file_bytes: bytes, pasted_text: str | None = None) -> ParsedResume:
    if pasted_text and pasted_text.strip():
        text = pasted_text.strip()
        return ParsedResume(
            file_name=file_name or "manual_input.txt",
            text=text,
            sections=split_resume_sections(text),
            parse_warning=None,
            source="manual_paste",
        )

    extension = Path(file_name).suffix.lower()
    if extension == ".pdf":
        text = _extract_pdf_text(file_bytes)
    elif extension == ".docx":
        text = _extract_docx_text(file_bytes)
    else:
        raise ValueError("Unsupported resume format. Please upload a PDF or DOCX file.")

    if not text.strip():
        raise ValueError("No text could be extracted from the uploaded resume.")

    return ParsedResume(
        file_name=file_name,
        text=text,
        sections=split_resume_sections(text),
        parse_warning=_detect_parse_warning(text),
        source="file",
    )
