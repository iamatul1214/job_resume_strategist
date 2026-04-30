from __future__ import annotations

from jobfit.models import CATEGORY_KEYS


CATEGORY_ENUM = list(CATEGORY_KEYS)

STAGE1_SCHEMA = {
    "type": "object",
    "required": ["jd_profile", "resume_profile"],
    "properties": {
        "jd_profile": {
            "type": "object",
            "required": [
                "role_title",
                "seniority",
                "required_years_of_experience",
                "requirements",
                "responsibilities",
                "domain_signals",
                "culture_signals",
            ],
            "properties": {
                "role_title": {"type": ["string", "null"]},
                "seniority": {"type": ["string", "null"]},
                "required_years_of_experience": {"type": ["number", "string", "null"]},
                "requirements": {
                    "type": "array",
                    "minItems": 1,
                    "items": {
                        "type": "object",
                        "required": ["id", "text", "category", "is_must_have", "importance"],
                        "properties": {
                            "id": {"type": "string"},
                            "text": {"type": "string"},
                            "category": {"type": "string", "enum": CATEGORY_ENUM},
                            "is_must_have": {"type": "boolean"},
                            "importance": {"type": "number"},
                        },
                    },
                },
                "responsibilities": {"type": "array", "items": {"type": "string"}},
                "domain_signals": {"type": "array", "items": {"type": "string"}},
                "culture_signals": {"type": "array", "items": {"type": "string"}},
                "must_haves": {"type": "array", "items": {"type": "string"}},
                "nice_to_haves": {"type": "array", "items": {"type": "string"}},
            },
        },
        "resume_profile": {
            "type": "object",
            "required": ["roles", "skills", "domains", "accomplishments", "education_credentials"],
            "properties": {
                "roles": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "required": ["title", "period", "summary"],
                        "properties": {
                            "title": {"type": "string"},
                            "company": {"type": ["string", "null"]},
                            "period": {"type": "string"},
                            "summary": {"type": "string"},
                            "team_size": {"type": ["number", "string", "null"]},
                        },
                    },
                },
                "skills": {"type": "array", "items": {"type": "string"}},
                "domains": {"type": "array", "items": {"type": "string"}},
                "accomplishments": {"type": "array", "items": {"type": "string"}},
                "education_credentials": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
}


STAGE2_SCHEMA = {
    "type": "object",
    "required": [
        "rationale",
        "category_notes",
        "requirement_matches",
        "strengths",
        "gaps",
        "recommendations",
    ],
    "properties": {
        "rationale": {"type": "string"},
        "category_notes": {
            "type": "object",
            "properties": {category: {"type": "string"} for category in CATEGORY_ENUM},
        },
        "requirement_matches": {
            "type": "array",
            "items": {
                "type": "object",
                "required": [
                    "requirement_id",
                    "requirement_text",
                    "category",
                    "is_must_have",
                    "requirement_weight",
                    "match_level",
                    "recency_bucket",
                    "resume_excerpt",
                    "justification",
                ],
                "properties": {
                    "requirement_id": {"type": "string"},
                    "requirement_text": {"type": "string"},
                    "category": {"type": "string", "enum": CATEGORY_ENUM},
                    "is_must_have": {"type": "boolean"},
                    "requirement_weight": {"type": "number"},
                    "match_level": {
                        "type": "string",
                        "enum": ["strong", "partial", "weak", "none"],
                    },
                    "recency_bucket": {
                        "type": "string",
                        "enum": [
                            "current_or_last_2_years",
                            "years_2_to_5",
                            "years_5_to_10",
                            "older_than_10",
                            "not_applicable",
                        ],
                    },
                    "resume_excerpt": {"type": ["string", "null"]},
                    "justification": {"type": "string"},
                },
            },
        },
        "strengths": {
            "type": "array",
            "items": {
                "type": "object",
                "required": [
                    "resume_excerpt",
                    "matches_jd_requirement",
                    "match_level",
                    "recency_multiplier",
                ],
                "properties": {
                    "resume_excerpt": {"type": "string"},
                    "matches_jd_requirement": {"type": "string"},
                    "match_level": {"type": "string", "enum": ["strong", "partial"]},
                    "recency_multiplier": {"type": "number"},
                },
            },
        },
        "gaps": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["jd_requirement", "is_must_have", "evidence_in_resume", "severity"],
                "properties": {
                    "jd_requirement": {"type": "string"},
                    "is_must_have": {"type": "boolean"},
                    "evidence_in_resume": {"type": ["string", "null"]},
                    "severity": {"type": "string", "enum": ["high", "medium", "low"]},
                },
            },
        },
        "recommendations": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["type", "what", "why", "suggested_text", "expected_uplift"],
                "properties": {
                    "type": {
                        "type": "string",
                        "enum": [
                            "add_or_strengthen",
                            "reframe_existing",
                            "reorder_or_emphasise",
                            "remove_or_deprioritise",
                            "consider_before_applying",
                        ],
                    },
                    "what": {"type": "string"},
                    "why": {"type": "string"},
                    "suggested_text": {"type": "string"},
                    "expected_uplift": {"type": "string", "enum": ["low", "medium", "high"]},
                },
            },
        },
    },
}


ASSESSMENT_OUTPUT_SCHEMA = {
    "type": "object",
    "required": [
        "overall_match_percentage",
        "rationale",
        "must_have_coverage",
        "penalty_applied",
        "category_scores",
        "strengths",
        "gaps",
        "recommendations",
    ],
    "properties": {
        "overall_match_percentage": {"type": "number"},
        "rationale": {"type": "string"},
        "must_have_coverage": {"type": "number"},
        "penalty_applied": {"type": "boolean"},
        "category_scores": {
            "type": "object",
            "required": CATEGORY_ENUM,
            "properties": {
                category: {
                    "type": "object",
                    "required": ["score", "weight", "notes"],
                    "properties": {
                        "score": {"type": "number"},
                        "weight": {"type": "number"},
                        "notes": {"type": "string"},
                    },
                }
                for category in CATEGORY_ENUM
            },
        },
        "strengths": {"type": "array"},
        "gaps": {"type": "array"},
        "recommendations": {"type": "array"},
    },
}
