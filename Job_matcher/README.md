# JobFit Strategist (Local v1)

JobFit Strategist is a local Python + Streamlit application for resume-to-job fit assessment.
It uses a two-stage LLM pipeline for semantic matching and a deterministic Python formula for
reproducible match percentages.

## Quick start

1. Create and activate a virtual environment.
2. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

3. Create a `.env` file in the project root:

   ```env
   GROQ_API_KEY="your_key_here"
   ```

4. Run:

   ```bash
   python app.py
   ```

The browser opens to the Streamlit UI.

## Core behavior

- Resume input: PDF/DOCX upload with manual text fallback.
- Job input: paste JD text or URL fetch (best effort).
- LLM analysis:
  - Stage 1: decomposition (JD + resume structure extraction).
  - Stage 2: evidence matching + strengths/gaps/recommendations.
- Scoring:
  - Deterministic category scoring with weights from `config.yaml`.
  - Must-have coverage cap logic.
  - Recency modifiers in experience/skills categories.
- Output views:
  - Match summary with scoring disclosure.
  - Highlighted resume strengths.
  - Grouped recommendations.
  - Markdown and PDF export.

## Privacy and local data

- Local history and consent are stored under `logger/`.
- Outbound model-call events are logged to `logger/request_log.jsonl`.
- Application errors and tracebacks are logged to `logger/app.log`.
- "Delete all local data" in sidebar clears local history/consent.
- In hosted Groq mode, user consent is required once before assessment.

To inspect logs while running:

```bash
tail -f logger/app.log
```

## Configuration

All scoring and model settings live in `config.yaml`.
- `llm.mode`: `hosted_groq` (default) or `offline_ollama`.
- Weights, match-level scores, must-have multipliers, and penalty curve are configurable.


## UI Preview

![JobFit Strategist UI - Match Summary](docs/images/ui-match-summary.png)

<p align="center">
  <img src="docs/images/ui-match-summary.png" alt="JobFit Strategist UI" width="900" />
</p>