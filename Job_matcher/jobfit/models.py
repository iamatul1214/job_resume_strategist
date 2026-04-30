from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


CATEGORY_KEYS = [
    "years_of_experience",
    "type_of_experience",
    "hard_skills",
    "soft_skills",
    "education",
    "cultural_signals",
]

MATCH_LEVELS = ["strong", "partial", "weak", "none"]

RECENCY_BUCKETS = [
    "current_or_last_2_years",
    "years_2_to_5",
    "years_5_to_10",
    "older_than_10",
    "not_applicable",
]


@dataclass(slots=True)
class ParsedResume:
    file_name: str
    text: str
    sections: dict[str, str] = field(default_factory=dict)
    parse_warning: str | None = None
    source: str = "file"


@dataclass(slots=True)
class ParsedJob:
    source: str
    text: str
    url: str | None = None
    title: str | None = None
    company: str | None = None
    seniority: str | None = None
    must_have_skills: list[str] = field(default_factory=list)
    nice_to_have_skills: list[str] = field(default_factory=list)
    responsibilities: list[str] = field(default_factory=list)
    qualifications: list[str] = field(default_factory=list)
    location: str | None = None
    employment_type: str | None = None


@dataclass(slots=True)
class AssessmentArtifacts:
    stage1: dict[str, Any]
    stage2: dict[str, Any]
    assessment: dict[str, Any]
