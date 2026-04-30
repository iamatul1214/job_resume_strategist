from __future__ import annotations

import re
from typing import Any

import requests
from bs4 import BeautifulSoup

from jobfit.models import ParsedJob
from jobfit.storage.request_log import append_request_log


DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    )
}


def _compact(text: str) -> str:
    """This function replaces any sequence of whitespace characters (spaces, tabs, newlines, etc.)
        with a single space, and then removes any leading or trailing whitespace from the input text.
        This effectively "compacts" the text by eliminating extra whitespace,
        so that each word is separated by just a single space.
    """
    return re.sub(r"\s+", " ", text).strip()


def _normalize_lines(text: str) -> list[str]:
    lines = [_compact(line) for line in text.splitlines()]
    return [line for line in lines if line]


def _extract_from_html(html: str) -> tuple[str, str | None]:
    soup = BeautifulSoup(html, "html.parser")
    page_title = soup.title.get_text(strip=True) if soup.title else None

    for tag in soup(["script", "style", "noscript", "svg", "footer", "nav"]):
        tag.decompose()

    candidates: list[str] = []
    for selector in ["article", "main", '[role="main"]']:
        for node in soup.select(selector):
            text = node.get_text("\n", strip=True)
            if text:
                candidates.append(text)

    if not candidates:
        body = soup.get_text("\n", strip=True)
        if body:
            candidates.append(body)

    best = max(candidates, key=len) if candidates else ""
    lines = _normalize_lines(best)
    return "\n".join(lines), page_title


def fetch_job_description(
    url: str,
    timeout_seconds: int = 15,
    config: dict[str, Any] | None = None,
) -> tuple[str, dict[str, Any]]:
    append_request_log(
        config=config or {},
        component="job_url_fetch",
        destination=url,
        mode="url_fetch",
    )
    response = requests.get(url, headers=DEFAULT_HEADERS, timeout=timeout_seconds)
    response.raise_for_status()

    text, title = _extract_from_html(response.text)
    if len(text) < 200:
        raise ValueError(
            "Could not extract enough job description text from URL. "
            "Please paste the job description manually."
        )
    return text, {"title_hint": title}


def _first_regex_group(pattern: str, text: str) -> str | None:
    match = re.search(pattern, text, flags=re.IGNORECASE | re.MULTILINE)
    if not match:
        return None
    return _compact(match.group(1))


def _extract_skill_lines(lines: list[str], positive_markers: tuple[str, ...]) -> list[str]:
    matched: list[str] = []
    for line in lines:
        lower = line.lower()
        if any(marker in lower for marker in positive_markers):
            matched.append(line)
    return matched[:10]


def extract_job_attributes(job_text: str, title_hint: str | None = None) -> dict[str, Any]:
    lines = _normalize_lines(job_text)
    first_line = lines[0] if lines else None

    title = title_hint or first_line
    if title and len(title) > 140:
        title = title[:140]

    company = _first_regex_group(r"^company\s*[:\-]\s*(.+)$", job_text)
    seniority = _first_regex_group(
        r"\b(intern|junior|associate|mid|senior|lead|principal|manager|director|vp)\b",
        job_text,
    )
    location = _first_regex_group(r"^location\s*[:\-]\s*(.+)$", job_text)
    employment_type = _first_regex_group(
        r"\b(full[- ]time|part[- ]time|contract|internship|temporary|freelance)\b",
        job_text,
    )

    must_have = _extract_skill_lines(lines, ("required", "must have", "must-have"))
    nice_to_have = _extract_skill_lines(lines, ("preferred", "good to have", "nice to have", "plus"))
    responsibilities = _extract_skill_lines(
        lines,
        ("responsibil", "you will", "you'll", "what you'll do", "key duties"),
    )
    qualifications = _extract_skill_lines(lines, ("qualification", "requirements", "criteria"))

    return {
        "title": title,
        "company": company,
        "seniority": seniority,
        "must_have_skills": must_have,
        "nice_to_have_skills": nice_to_have,
        "responsibilities": responsibilities[:7],
        "qualifications": qualifications[:7],
        "location": location,
        "employment_type": employment_type,
    }


def parse_job_input(
    job_text: str | None = None,
    job_url: str | None = None,
    config: dict[str, Any] | None = None,
) -> ParsedJob:
    if job_url and job_url.strip():
        fetched_text, metadata = fetch_job_description(job_url.strip(), config=config)
        attributes = extract_job_attributes(fetched_text, metadata.get("title_hint"))
        return ParsedJob(
            source="url",
            text=fetched_text,
            url=job_url.strip(),
            title=attributes["title"],
            company=attributes["company"],
            seniority=attributes["seniority"],
            must_have_skills=attributes["must_have_skills"],
            nice_to_have_skills=attributes["nice_to_have_skills"],
            responsibilities=attributes["responsibilities"],
            qualifications=attributes["qualifications"],
            location=attributes["location"],
            employment_type=attributes["employment_type"],
        )

    if not job_text or not job_text.strip():
        raise ValueError("Please provide either a job description text or a job URL.")

    attributes = extract_job_attributes(job_text)
    return ParsedJob(
        source="manual_text",
        text=job_text.strip(),
        title=attributes["title"],
        company=attributes["company"],
        seniority=attributes["seniority"],
        must_have_skills=attributes["must_have_skills"],
        nice_to_have_skills=attributes["nice_to_have_skills"],
        responsibilities=attributes["responsibilities"],
        qualifications=attributes["qualifications"],
        location=attributes["location"],
        employment_type=attributes["employment_type"],
    )
