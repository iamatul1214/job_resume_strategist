from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jobfit.llm.groq_client import LLMClient
from jobfit.llm.schema import STAGE1_SCHEMA, STAGE2_SCHEMA


PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"


def _load_prompt(name: str) -> str:
    prompt_path = PROMPTS_DIR / name   #joining the path of the prompts directory with the name of the prompt
    if not prompt_path.exists():
        raise FileNotFoundError(f"Prompt file not found: {prompt_path}")
    return prompt_path.read_text(encoding="utf-8")


def _stage1_user_prompt(resume_text: str, job_text: str) -> str:
    return (
        "Analyze the provided resume and job description.\n"
        "Return only valid JSON that satisfies the expected schema.\n\n"
        "JOB_DESCRIPTION:\n"
        f"{job_text}\n\n"
        "RESUME:\n"
        f"{resume_text}\n"
    )


def _stage2_user_prompt(stage1_data: dict[str, Any], resume_text: str, job_text: str) -> str:
    stage1_json = json.dumps(stage1_data, indent=2, ensure_ascii=False)
    return (
        "Use the Stage 1 decomposition and the original texts to produce requirement-level evidence matching.\n"
        "Return only valid JSON that satisfies the expected schema.\n\n"
        "STAGE1_DECOMPOSITION_JSON:\n"
        f"{stage1_json}\n\n"
        "JOB_DESCRIPTION:\n"
        f"{job_text}\n\n"
        "RESUME:\n"
        f"{resume_text}\n"
    )


def run_matching_pipeline(
    resume_text: str,
    job_text: str,
    config: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    client = LLMClient(config)
    max_retries = int(config.get("app", {}).get("max_retries", 2))

    stage1_system_prompt = _load_prompt("stage1_decomposition.md")
    stage1 = client.complete_json(
        system_prompt=stage1_system_prompt,
        user_prompt=_stage1_user_prompt(resume_text=resume_text, job_text=job_text),
        schema=STAGE1_SCHEMA,
        max_retries=max_retries,
    )

    stage2_system_prompt = _load_prompt("stage2_matching.md")
    stage2 = client.complete_json(
        system_prompt=stage2_system_prompt,
        user_prompt=_stage2_user_prompt(stage1_data=stage1, resume_text=resume_text, job_text=job_text),
        schema=STAGE2_SCHEMA,
        max_retries=max_retries,
    )

    return stage1, stage2
