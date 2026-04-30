from __future__ import annotations

from collections import defaultdict
from io import BytesIO
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


RECOMMENDATION_LABELS = {
    "add_or_strengthen": "Add / strengthen content",
    "reframe_existing": "Reframe existing content",
    "reorder_or_emphasise": "Reorder or emphasise",
    "remove_or_deprioritise": "Remove or de-prioritise",
    "consider_before_applying": "Consider before applying",
}


def build_markdown_report(
    assessment: dict[str, Any],
    metadata: dict[str, Any],
) -> str:
    category_rows = []
    for key, item in assessment.get("category_scores", {}).items():
        category_rows.append(
            f"| {key.replace('_', ' ').title()} | {item.get('score', 0):.2f} | {item.get('weight', 0):.2f} |"
        )

    grouped_recommendations: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for rec in assessment.get("recommendations", []):
        grouped_recommendations[rec.get("type", "reframe_existing")].append(rec)

    lines = [
        "# JobFit Strategist Assessment Report",
        "",
        f"- Date: {metadata.get('date', '')}",
        f"- Resume file: {metadata.get('resume_filename', '')}",
        f"- Job title: {metadata.get('job_title', 'Unknown')}",
        f"- Company: {metadata.get('company', 'Unknown')}",
        "",
        "## Summary",
        "",
        f"- Overall match percentage: **{assessment.get('overall_match_percentage', 0):.2f}%**",
        f"- Must-have coverage: **{assessment.get('must_have_coverage', 0):.2f}**",
        f"- Penalty applied: **{assessment.get('penalty_applied', False)}**",
        "",
        assessment.get("rationale", ""),
        "",
        "## Category breakdown",
        "",
        "| Category | Score | Weight |",
        "|---|---:|---:|",
        *category_rows,
        "",
        "## Top strengths",
        "",
    ]

    for idx, strength in enumerate(assessment.get("strengths", [])[:10], start=1):
        lines.append(
            f"{idx}. **{strength.get('matches_jd_requirement', 'Requirement match')}**  \n"
            f"   Evidence: {strength.get('resume_excerpt', '')}"
        )

    lines.extend(["", "## Gaps", ""])
    for idx, gap in enumerate(assessment.get("gaps", []), start=1):
        lines.append(
            f"{idx}. **{gap.get('jd_requirement', '')}** "
            f"(must-have: {gap.get('is_must_have', False)}, severity: {gap.get('severity', 'medium')})"
        )
        lines.append(f"   Evidence in resume: {gap.get('evidence_in_resume', 'none')}")

    lines.extend(["", "## Recommendations", ""])
    for rec_type, recs in grouped_recommendations.items():
        lines.append(f"### {RECOMMENDATION_LABELS.get(rec_type, rec_type)}")
        for rec in recs:
            lines.append(f"- What: {rec.get('what', '')}")
            lines.append(f"  - Why: {rec.get('why', '')}")
            lines.append(f"  - Suggested wording: {rec.get('suggested_text', '')}")
            lines.append(f"  - Expected uplift: {rec.get('expected_uplift', 'medium')}")
        lines.append("")

    return "\n".join(lines).strip() + "\n"


def build_pdf_report(assessment: dict[str, Any], metadata: dict[str, Any]) -> bytes:
    styles = getSampleStyleSheet()
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, title="JobFit Strategist Report")
    elements = []

    elements.append(Paragraph("JobFit Strategist Assessment Report", styles["Heading1"]))
    elements.append(
        Paragraph(
            (
                f"Date: {metadata.get('date', '')}<br/>"
                f"Resume file: {metadata.get('resume_filename', '')}<br/>"
                f"Job title: {metadata.get('job_title', 'Unknown')}<br/>"
                f"Company: {metadata.get('company', 'Unknown')}"
            ),
            styles["Normal"],
        )
    )
    elements.append(Spacer(1, 12))

    elements.append(Paragraph("Summary", styles["Heading2"]))
    elements.append(
        Paragraph(
            (
                f"Overall match: <b>{assessment.get('overall_match_percentage', 0):.2f}%</b><br/>"
                f"Must-have coverage: <b>{assessment.get('must_have_coverage', 0):.2f}</b><br/>"
                f"Penalty applied: <b>{assessment.get('penalty_applied', False)}</b><br/>"
                f"{assessment.get('rationale', '')}"
            ),
            styles["BodyText"],
        )
    )
    elements.append(Spacer(1, 12))

    table_data = [["Category", "Score", "Weight"]]
    for key, item in assessment.get("category_scores", {}).items():
        table_data.append(
            [key.replace("_", " ").title(), f"{item.get('score', 0):.2f}", f"{item.get('weight', 0):.2f}"]
        )
    table = Table(table_data, hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(Paragraph("Category breakdown", styles["Heading2"]))
    elements.append(table)
    elements.append(Spacer(1, 12))

    elements.append(Paragraph("Top strengths", styles["Heading2"]))
    for strength in assessment.get("strengths", [])[:10]:
        elements.append(
            Paragraph(
                f"- <b>{strength.get('matches_jd_requirement', '')}</b>: {strength.get('resume_excerpt', '')}",
                styles["BodyText"],
            )
        )
    elements.append(Spacer(1, 8))

    elements.append(Paragraph("Recommendations", styles["Heading2"]))
    for rec in assessment.get("recommendations", []):
        label = RECOMMENDATION_LABELS.get(rec.get("type", ""), rec.get("type", ""))
        elements.append(
            Paragraph(
                (
                    f"- <b>{label}</b><br/>"
                    f"What: {rec.get('what', '')}<br/>"
                    f"Why: {rec.get('why', '')}<br/>"
                    f"Suggested wording: {rec.get('suggested_text', '')}<br/>"
                    f"Expected uplift: {rec.get('expected_uplift', '')}"
                ),
                styles["BodyText"],
            )
        )
        elements.append(Spacer(1, 6))

    doc.build(elements)
    return buffer.getvalue()
