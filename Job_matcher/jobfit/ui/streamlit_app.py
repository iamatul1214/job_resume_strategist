from __future__ import annotations

import html
import logging
import re
from datetime import datetime
from typing import Any

import streamlit as st
from jsonschema import ValidationError, validate

from jobfit.config import load_config
from jobfit.llm.pipeline import run_matching_pipeline
from jobfit.llm.schema import ASSESSMENT_OUTPUT_SCHEMA
from jobfit.logging_utils import configure_app_logging
from jobfit.models import ParsedJob, ParsedResume
from jobfit.parsing.job_parser import parse_job_input
from jobfit.parsing.resume_parser import parse_resume
from jobfit.reporting.export import RECOMMENDATION_LABELS, build_markdown_report, build_pdf_report
from jobfit.scoring.scorer import compute_assessment
from jobfit.storage.history import HistoryStore

LOGGER = logging.getLogger("jobfit")


def _init_state() -> None:
    defaults = {
        "parsed_resume": None,
        "parsed_job": None,
        "assessment_result": None,
        "stage1_result": None,
        "stage2_result": None,
        "resume_text_for_render": "",
        "report_metadata": {},
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def _reset_run_state() -> None:
    st.session_state["parsed_resume"] = None
    st.session_state["parsed_job"] = None
    st.session_state["assessment_result"] = None
    st.session_state["stage1_result"] = None
    st.session_state["stage2_result"] = None
    st.session_state["resume_text_for_render"] = ""
    st.session_state["report_metadata"] = {}
    for widget_key in [
        "resume_upload",
        "resume_use_manual",
        "resume_manual_text",
        "job_input_mode",
        "job_url_text",
        "job_description_text",
    ]:
        st.session_state.pop(widget_key, None)


def _load_resume_from_widgets(config: dict[str, Any]) -> ParsedResume:
    max_mb = int(config.get("app", {}).get("max_resume_file_mb", 10))
    max_bytes = max_mb * 1024 * 1024

    uploaded_file = st.session_state.get("resume_upload")
    use_manual = bool(st.session_state.get("resume_use_manual", False))
    manual_resume_text = (st.session_state.get("resume_manual_text") or "").strip()

    if use_manual:
        if not manual_resume_text:
            raise ValueError("Manual resume mode is enabled, but no resume text was pasted.")
        file_name = uploaded_file.name if uploaded_file else "manual_resume.txt"
        return parse_resume(file_name=file_name, file_bytes=b"", pasted_text=manual_resume_text)

    if uploaded_file is None:
        if manual_resume_text:
            return parse_resume(file_name="manual_resume.txt", file_bytes=b"", pasted_text=manual_resume_text)
        raise ValueError("Upload a resume file (PDF/DOCX) or paste resume text.")

    file_bytes = uploaded_file.getvalue()
    if len(file_bytes) > max_bytes:
        raise ValueError(f"Resume file exceeds {max_mb} MB limit.")

    return parse_resume(file_name=uploaded_file.name, file_bytes=file_bytes)


def _load_job_from_widgets(config: dict[str, Any]) -> ParsedJob:
    input_mode = st.session_state.get("job_input_mode", "Paste description")
    if input_mode == "Paste URL":
        job_url = (st.session_state.get("job_url_text") or "").strip()
        if not job_url:
            raise ValueError("Please paste a job posting URL.")
        return parse_job_input(job_url=job_url, config=config)

    job_text = (st.session_state.get("job_description_text") or "").strip()
    if not job_text:
        raise ValueError("Please paste the target job description text.")
    return parse_job_input(job_text=job_text, config=config)


def _render_job_preview(job: ParsedJob) -> None:
    st.caption("Parsed job attributes")
    st.write(
        {
            "title": job.title,
            "company": job.company,
            "seniority": job.seniority,
            "location": job.location,
            "employment_type": job.employment_type,
        }
    )
    st.text_area("Parsed JD preview", value=job.text, height=220, disabled=True)


def _token_overlap(line: str, excerpt: str) -> float:
    line_tokens = {token for token in re.findall(r"[a-zA-Z0-9_]+", line.lower()) if len(token) > 2}
    excerpt_tokens = {token for token in re.findall(r"[a-zA-Z0-9_]+", excerpt.lower()) if len(token) > 2}
    if not excerpt_tokens:
        return 0.0
    shared = line_tokens.intersection(excerpt_tokens)
    return len(shared) / len(excerpt_tokens)


def _highlight_resume_lines(resume_text: str, strengths: list[dict[str, Any]]) -> str:
    lines = resume_text.splitlines() or [resume_text]
    annotations: dict[int, list[str]] = {}

    for strength in strengths[:20]:
        excerpt = str(strength.get("resume_excerpt", "")).strip()
        jd_match = str(strength.get("matches_jd_requirement", "")).strip()
        if len(excerpt) < 8:
            continue

        direct_snippet = excerpt[:80].lower()
        chosen_index = None
        for idx, line in enumerate(lines):
            if direct_snippet and direct_snippet in line.lower():
                chosen_index = idx
                break
            if _token_overlap(line, excerpt) >= 0.55:
                chosen_index = idx
                break
        if chosen_index is None:
            continue
        annotations.setdefault(chosen_index, []).append(jd_match)

    html_lines = []
    for idx, line in enumerate(lines):
        safe_line = html.escape(line) if line else "&nbsp;"
        if idx in annotations:
            tooltip = " | ".join(annotations[idx])
            html_lines.append(
                "<div style='background:#d8f5d2;padding:2px 6px;border-radius:4px;margin-bottom:2px;' "
                f"title='{html.escape(tooltip)}'>{safe_line}</div>"
            )
        else:
            html_lines.append(
                "<div style='padding:2px 6px;border-radius:4px;margin-bottom:2px;'>"
                f"{safe_line}</div>"
            )

    return (
        "<div style='font-family:Menlo,Consolas,monospace;font-size:13px;line-height:1.45;"
        "border:1px solid #d9d9d9;padding:8px;border-radius:8px;max-height:560px;overflow:auto;'>"
        + "".join(html_lines)
        + "</div>"
    )


def _render_sidebar(store: HistoryStore, config: dict[str, Any], log_file_path: str) -> None:
    with st.sidebar:
        st.subheader("Run settings")
        llm_cfg = config.get("llm", {})
        st.write(f"Mode: `{llm_cfg.get('mode', 'hosted_groq')}`")
        model = llm_cfg.get("groq_model") if llm_cfg.get("mode") == "hosted_groq" else llm_cfg.get("ollama_model")
        st.write(f"Model: `{model}`")
        st.caption(f"Error log: `{log_file_path}`")

        if st.button("Reset current assessment"):
            _reset_run_state()
            st.rerun()

        if st.button("Delete all local data", type="secondary"):
            store.clear_all_data()
            _reset_run_state()
            st.success("All local data deleted.")
            st.rerun()

        st.divider()
        st.subheader("Past assessments")
        recent = store.list_recent(limit=15)
        if not recent:
            st.caption("No saved assessments yet.")
            return

        labels: list[str] = []
        id_lookup: dict[str, int] = {}
        for row in recent:
            overall_match = float(row.get("overall_match") or 0.0)
            label = (
                f"#{row['id']} | {overall_match:.1f}% | "
                f"{row.get('job_title') or 'Untitled role'}"
            )
            labels.append(label)
            id_lookup[label] = int(row["id"])

        selected_label = st.selectbox("Select assessment", options=["(none)"] + labels, index=0)
        if st.button("Load selected assessment"):
            if selected_label == "(none)":
                st.info("Choose one saved assessment first.")
            else:
                record = store.load_assessment(id_lookup[selected_label])
                if not record:
                    st.error("Could not load the selected record.")
                else:
                    payload = record.get("payload", {})
                    st.session_state["assessment_result"] = payload.get("assessment")
                    st.session_state["stage1_result"] = payload.get("stage1")
                    st.session_state["stage2_result"] = payload.get("stage2")
                    st.session_state["resume_text_for_render"] = payload.get("resume_text", "")
                    st.session_state["report_metadata"] = record.get("metadata", {})
                    st.success("Loaded assessment from local history.")
                    st.rerun()


def _render_input_tab(config: dict[str, Any], store: HistoryStore) -> None:
    st.markdown("### Page 1 - Input")
    left, right = st.columns(2)

    with left:
        st.markdown("#### Resume input")
        st.file_uploader("Upload resume (PDF/DOCX)", type=["pdf", "docx"], key="resume_upload")
        st.checkbox("Use manual pasted resume text", key="resume_use_manual")
        st.text_area(
            "Manual resume text fallback",
            key="resume_manual_text",
            height=180,
            placeholder="Paste resume text here if parsing fails or format is unsupported.",
        )

        if st.button("Parse resume preview"):
            try:
                parsed_resume = _load_resume_from_widgets(config)
                st.session_state["parsed_resume"] = parsed_resume
                st.success("Resume parsed successfully.")
            except Exception as exc:
                LOGGER.exception("Resume preview parsing failed")
                st.error(str(exc))

        parsed_resume = st.session_state.get("parsed_resume")
        if parsed_resume:
            if parsed_resume.parse_warning:
                st.warning(parsed_resume.parse_warning)
            st.text_area("Parsed resume preview", value=parsed_resume.text, height=230, disabled=True)

    with right:
        st.markdown("#### Job input")
        st.radio("Job source", ["Paste description", "Paste URL"], key="job_input_mode", horizontal=True)
        if st.session_state.get("job_input_mode") == "Paste URL":
            st.text_input("Job URL", key="job_url_text", placeholder="https://...")
        else:
            st.text_area(
                "Job description text",
                key="job_description_text",
                height=220,
                placeholder="Paste the full job description here.",
            )

        if st.button("Parse job preview"):
            try:
                parsed_job = _load_job_from_widgets(config)
                st.session_state["parsed_job"] = parsed_job
                st.success("Job description parsed successfully.")
            except Exception as exc:
                LOGGER.exception("Job preview parsing failed")
                st.error(
                    f"{exc} If URL fetch fails because of login, anti-bot, or JS rendering, paste the JD manually."
                )

        parsed_job = st.session_state.get("parsed_job")
        if parsed_job:
            _render_job_preview(parsed_job)

    st.divider()

    hosted_mode = config.get("llm", {}).get("mode") == "hosted_groq"
    has_consent = store.read_hosted_mode_consent()
    if hosted_mode and not has_consent:
        st.warning(
            "Hosted Groq mode sends resume/JD text to Groq API. "
            "Approve once to continue, or switch to offline mode in config.yaml."
        )
        consent = st.checkbox("I understand and approve hosted LLM processing for this machine.")
        if st.button("Save consent"):
            store.write_hosted_mode_consent(consent)
            if consent:
                st.success("Consent saved.")
            else:
                st.info("Consent not granted yet.")
            st.rerun()

    run_clicked = st.button("Run assessment", type="primary", use_container_width=True)
    if not run_clicked:
        return

    if hosted_mode and not store.read_hosted_mode_consent():
        st.error("Hosted mode consent is required before running analysis.")
        return

    try:
        parsed_resume = _load_resume_from_widgets(config)
        parsed_job = _load_job_from_widgets(config)
        st.session_state["parsed_resume"] = parsed_resume
        st.session_state["parsed_job"] = parsed_job
    except Exception as exc:
        LOGGER.exception("Input validation failed before running assessment")
        st.error(str(exc))
        return

    with st.spinner("Running two-stage LLM analysis and deterministic scoring..."):
        try:
            stage1, stage2 = run_matching_pipeline(
                resume_text=parsed_resume.text,
                job_text=parsed_job.text,
                config=config,
            )
            assessment = compute_assessment(stage1=stage1, stage2=stage2, config=config)
            validate(instance=assessment, schema=ASSESSMENT_OUTPUT_SCHEMA)
        except ValidationError as exc:
            LOGGER.exception("Assessment output failed schema validation")
            st.error(f"Assessment output failed schema validation: {exc.message}")
            return
        except Exception as exc:
            LOGGER.exception("Assessment pipeline failed")
            st.error(f"Assessment failed: {exc}")
            return

    metadata = {
        "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "resume_filename": parsed_resume.file_name,
        "job_title": parsed_job.title or "Unknown role",
        "company": parsed_job.company or "Unknown company",
        "source": parsed_job.source,
        "url": parsed_job.url,
    }

    st.session_state["assessment_result"] = assessment
    st.session_state["stage1_result"] = stage1
    st.session_state["stage2_result"] = stage2
    st.session_state["resume_text_for_render"] = parsed_resume.text
    st.session_state["report_metadata"] = metadata

    try:
        store.save_assessment(
            metadata=metadata,
            payload={
                "assessment": assessment,
                "stage1": stage1,
                "stage2": stage2,
                "resume_text": parsed_resume.text,
            },
        )
    except Exception:
        LOGGER.exception("Failed to save assessment in local history store")
        st.warning("Assessment completed, but saving to local history failed. Check app.log for details.")

    st.success("Assessment complete. Review tabs 2-4 for details.")


def _render_summary_tab(config: dict[str, Any]) -> None:
    st.markdown("### Page 2 - Match summary")
    result = st.session_state.get("assessment_result")
    if not result:
        st.info("Run an assessment on Page 1 to see summary results.")
        return

    left, right = st.columns([1, 2])
    with left:
        st.metric("Overall match", f"{result.get('overall_match_percentage', 0):.2f}%")
        st.metric("Must-have coverage", f"{result.get('must_have_coverage', 0):.2f}")
        st.metric("Penalty applied", "Yes" if result.get("penalty_applied") else "No")
    with right:
        st.markdown("**Rationale**")
        st.write(result.get("rationale", ""))

    rows = []
    for category, data in result.get("category_scores", {}).items():
        rows.append(
            {
                "Category": category.replace("_", " ").title(),
                "Score": f"{float(data.get('score', 0.0)):.2f}",
                "Weight": f"{float(data.get('weight', 0.0)):.2f}",
                "Notes": data.get("notes", ""),
            }
        )
    st.table(rows)

    with st.expander("How is this calculated?"):
        st.markdown(
            "`raw_overall = Σ(category_weight × category_score)`  \n"
            "`must_have_coverage = matched_must_haves / total_must_haves`  \n"
            "If coverage < 1.0, cap is applied: `cap = 70 + (coverage × 30)` and "
            "`final_score = min(raw_overall, cap)`."
        )
        st.write(
            {
                "raw_overall": result.get("raw_overall"),
                "must_have_cap": result.get("must_have_cap"),
                "matched_must_haves": result.get("matched_must_haves"),
                "total_must_haves": result.get("total_must_haves"),
                "recency_modifiers": config.get("scoring", {}).get("recency_modifiers", {}),
            }
        )


def _render_strengths_tab() -> None:
    st.markdown("### Page 3 - Strengths")
    result = st.session_state.get("assessment_result")
    if not result:
        st.info("Run an assessment first.")
        return

    resume_text = st.session_state.get("resume_text_for_render") or ""
    strengths = result.get("strengths", []) or []

    left, right = st.columns([2, 1])
    with left:
        if not resume_text:
            st.warning("Resume text not available in session.")
        else:
            highlighted = _highlight_resume_lines(resume_text, strengths)
            st.markdown(highlighted, unsafe_allow_html=True)
            st.caption("Highlighted lines show strongest matches. Hover to see mapped JD requirement.")

    with right:
        st.markdown("#### Top strengths")
        if not strengths:
            st.write("No explicit strengths were returned.")
        for idx, item in enumerate(strengths[:10], start=1):
            st.markdown(
                f"**{idx}. {item.get('matches_jd_requirement', 'Requirement')}**\n\n"
                f"`{item.get('match_level', 'partial')}` - "
                f"{item.get('resume_excerpt', '')[:220]}"
            )


def _render_recommendations_tab() -> None:
    st.markdown("### Page 4 - Recommendations")
    result = st.session_state.get("assessment_result")
    metadata = st.session_state.get("report_metadata") or {}
    if not result:
        st.info("Run an assessment first.")
        return

    grouped: dict[str, list[dict[str, Any]]] = {}
    for rec in result.get("recommendations", []):
        grouped.setdefault(rec.get("type", "reframe_existing"), []).append(rec)

    for rec_type, label in RECOMMENDATION_LABELS.items():
        recs = grouped.get(rec_type, [])
        if not recs:
            continue
        st.markdown(f"#### {label}")
        for rec in recs:
            st.markdown(
                f"- **What to change:** {rec.get('what', '')}\n"
                f"- **Why:** {rec.get('why', '')}\n"
                f"- **Suggested wording:** {rec.get('suggested_text', '')}\n"
                f"- **Expected uplift:** `{rec.get('expected_uplift', 'medium')}`"
            )

    st.divider()
    markdown_report = build_markdown_report(result, metadata)
    pdf_bytes = build_pdf_report(result, metadata)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    st.download_button(
        "Export Markdown report",
        data=markdown_report,
        file_name=f"jobfit_report_{timestamp}.md",
        mime="text/markdown",
    )
    st.download_button(
        "Export PDF report",
        data=pdf_bytes,
        file_name=f"jobfit_report_{timestamp}.pdf",
        mime="application/pdf",
    )


def main() -> None:
    st.set_page_config(page_title="JobFit Strategist", layout="wide")
    st.title("JobFit Strategist")
    st.caption(
        "Local resume-job match assessment with Groq-powered semantic analysis and "
        "deterministic, transparent scoring."
    )

    config = load_config()
    log_path = configure_app_logging(config)
    LOGGER.info("JobFit Strategist UI session initialized")
    store = HistoryStore(config)
    store.ensure_ready()

    _init_state()
    _render_sidebar(store=store, config=config, log_file_path=str(log_path))

    tabs = st.tabs(["1. Input", "2. Match summary", "3. Strengths", "4. Recommendations"])
    with tabs[0]:
        _render_input_tab(config=config, store=store)
    with tabs[1]:
        _render_summary_tab(config=config)
    with tabs[2]:
        _render_strengths_tab()
    with tabs[3]:
        _render_recommendations_tab()


if __name__ == "__main__":
    main()
