from __future__ import annotations

from typing import Any

from jobfit.models import CATEGORY_KEYS, MATCH_LEVELS, RECENCY_BUCKETS


UPLIFT_RANK = {"high": 0, "medium": 1, "low": 2}
CATEGORY_FALLBACK = "type_of_experience"


def _normalize_category(value: str | None) -> str:
    if not value:
        return CATEGORY_FALLBACK
    normalized = value.strip().lower()
    aliases = {
        "years": "years_of_experience",
        "years_experience": "years_of_experience",
        "type_of_experience": "type_of_experience",
        "experience_type": "type_of_experience",
        "hard_skills": "hard_skills",
        "technical_skills": "hard_skills",
        "soft_skills": "soft_skills",
        "education": "education",
        "cultural_signals": "cultural_signals",
        "culture": "cultural_signals",
    }
    mapped = aliases.get(normalized, normalized)
    return mapped if mapped in CATEGORY_KEYS else CATEGORY_FALLBACK


def _normalize_match_level(value: str | None) -> str:
    if not value:
        return "none"
    normalized = value.strip().lower()
    return normalized if normalized in MATCH_LEVELS else "none"


def _normalize_recency_bucket(value: str | None) -> str:
    if not value:
        return "not_applicable"
    normalized = value.strip().lower()
    return normalized if normalized in RECENCY_BUCKETS else "not_applicable"


def _safe_float(value: Any, fallback: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return fallback


def _sorted_recommendations(recommendations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        recommendations,
        key=lambda rec: (UPLIFT_RANK.get(str(rec.get("expected_uplift", "")).lower(), 99), rec.get("type", "")),
    )


def compute_assessment(
    stage1: dict[str, Any],
    stage2: dict[str, Any],
    config: dict[str, Any],
) -> dict[str, Any]:
    scoring = config.get("scoring", {})
    category_weights: dict[str, float] = {
        key: _safe_float(value) for key, value in scoring.get("category_weights", {}).items()
    }
    level_scores: dict[str, float] = {
        key: _safe_float(value) for key, value in scoring.get("match_level_scores", {}).items()
    }
    recency_modifiers: dict[str, float] = {
        key: _safe_float(value, 1.0) for key, value in scoring.get("recency_modifiers", {}).items()
    }
    recency_applies_to = set(scoring.get("recency_applies_to", []))

    must_have_multiplier = _safe_float(scoring.get("must_have_multiplier"), 3.0)
    nice_to_have_multiplier = _safe_float(scoring.get("nice_to_have_multiplier"), 1.0)
    penalty_cfg = scoring.get("must_have_penalty", {})
    penalty_base = _safe_float(penalty_cfg.get("base_cap"), 70.0)
    penalty_range = _safe_float(penalty_cfg.get("variable_cap_range"), 30.0)
    coverage_levels = {str(level).lower() for level in penalty_cfg.get("count_match_levels", ["strong", "partial"])}

    requirements = stage1.get("jd_profile", {}).get("requirements", []) or []
    match_items = stage2.get("requirement_matches", []) or []
    matches_by_id = {item.get("requirement_id"): item for item in match_items if item.get("requirement_id")}

    bucket = {category: {"numerator": 0.0, "denominator": 0.0} for category in CATEGORY_KEYS}
    normalized_matches: list[dict[str, Any]] = []

    matched_must_haves = 0
    total_must_haves = 0

    for idx, req in enumerate(requirements, start=1):
        requirement_id = str(req.get("id") or f"REQ-{idx}")
        linked_match = matches_by_id.get(requirement_id, {})

        category = _normalize_category(str(req.get("category") or linked_match.get("category") or ""))
        is_must_have = bool(req.get("is_must_have", linked_match.get("is_must_have", False)))
        requirement_weight = _safe_float(
            linked_match.get("requirement_weight", req.get("importance", 1.0)),
            1.0,
        )

        match_level = _normalize_match_level(str(linked_match.get("match_level", "none")))
        recency_bucket = _normalize_recency_bucket(str(linked_match.get("recency_bucket", "not_applicable")))
        resume_excerpt = linked_match.get("resume_excerpt")
        justification = str(linked_match.get("justification", "")).strip()

        priority_multiplier = must_have_multiplier if is_must_have else nice_to_have_multiplier
        recency_multiplier = 1.0
        if category in recency_applies_to:
            recency_multiplier = _safe_float(recency_modifiers.get(recency_bucket), 1.0)

        match_score = _safe_float(level_scores.get(match_level), 0.0)
        effective_weight = requirement_weight * priority_multiplier

        bucket[category]["numerator"] += effective_weight * match_score * recency_multiplier
        bucket[category]["denominator"] += effective_weight

        if is_must_have:
            total_must_haves += 1
            if match_level in coverage_levels:
                matched_must_haves += 1

        normalized_matches.append(
            {
                "requirement_id": requirement_id,
                "requirement_text": str(req.get("text") or linked_match.get("requirement_text") or ""),
                "category": category,
                "is_must_have": is_must_have,
                "match_level": match_level,
                "match_score": round(match_score, 3),
                "requirement_weight": round(requirement_weight, 3),
                "priority_multiplier": round(priority_multiplier, 3),
                "recency_bucket": recency_bucket,
                "recency_multiplier": round(recency_multiplier, 3),
                "resume_excerpt": resume_excerpt,
                "justification": justification,
            }
        )

    category_notes = stage2.get("category_notes", {}) or {}
    category_scores: dict[str, dict[str, Any]] = {}
    raw_overall = 0.0
    for category in CATEGORY_KEYS:
        denominator = bucket[category]["denominator"]
        score = (bucket[category]["numerator"] / denominator * 100.0) if denominator > 0 else 0.0
        weight = _safe_float(category_weights.get(category), 0.0)
        raw_overall += score * weight
        category_scores[category] = {
            "score": round(score, 2),
            "weight": round(weight, 4),
            "notes": str(category_notes.get(category, "")).strip(),
        }

    must_have_coverage = 1.0 if total_must_haves == 0 else (matched_must_haves / total_must_haves)
    must_have_cap = None
    if must_have_coverage < 1.0:
        must_have_cap = penalty_base + (must_have_coverage * penalty_range)
        final_score = min(raw_overall, must_have_cap)
    else:
        final_score = raw_overall

    penalty_applied = bool(must_have_cap is not None and final_score < raw_overall)

    strengths = stage2.get("strengths", []) or []
    if not strengths:
        strengths = [
            {
                "resume_excerpt": item.get("resume_excerpt", ""),
                "matches_jd_requirement": item.get("requirement_text", ""),
                "match_level": item.get("match_level", "partial"),
                "recency_multiplier": item.get("recency_multiplier", 1.0),
            }
            for item in normalized_matches
            if item.get("match_level") in {"strong", "partial"} and item.get("resume_excerpt")
        ]

    recommendations = _sorted_recommendations(stage2.get("recommendations", []) or [])
    gaps = stage2.get("gaps", []) or []
    rationale = str(stage2.get("rationale", "")).strip()

    return {
        "overall_match_percentage": round(final_score, 2),
        "rationale": rationale,
        "must_have_coverage": round(must_have_coverage, 4),
        "penalty_applied": penalty_applied,
        "category_scores": category_scores,
        "strengths": strengths,
        "gaps": gaps,
        "recommendations": recommendations,
        "raw_overall": round(raw_overall, 2),
        "must_have_cap": round(must_have_cap, 2) if must_have_cap is not None else None,
        "matched_must_haves": matched_must_haves,
        "total_must_haves": total_must_haves,
        "requirement_matches": normalized_matches,
        "recency_modifiers_applied": recency_modifiers,
    }
