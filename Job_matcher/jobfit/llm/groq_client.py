from __future__ import annotations

import json
import logging
import os
import time
from typing import Any

import requests
from jsonschema import validate

from jobfit.storage.request_log import append_request_log

LOGGER = logging.getLogger("jobfit")


class LLMCallError(RuntimeError):
    """Raised when LLM calls fail after retries."""


def _extract_json_object(text: str) -> dict[str, Any]:
    text = (text or "").strip()
    if not text:
        raise ValueError("Empty response from model.")

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise ValueError("No JSON object found in model response.") from None
        return json.loads(text[start : end + 1])


class LLMClient:
    def __init__(self, config: dict[str, Any]):
        self.config = config
        llm_cfg = config.get("llm", {})
        self.mode = llm_cfg.get("mode", "hosted_groq")
        self.temperature = float(llm_cfg.get("temperature", 0.1))
        self.max_tokens = int(llm_cfg.get("max_tokens", 4096))
        self.timeout_seconds = int(llm_cfg.get("timeout_seconds", 45))

        self.groq_model = llm_cfg.get("groq_model", "llama-3.3-70b-versatile")
        self.ollama_model = llm_cfg.get("ollama_model", "llama3.1:8b")

        self._groq_client = None
        if self.mode == "hosted_groq":
            api_key = os.getenv("GROQ_API_KEY")
            if not api_key:
                raise LLMCallError(
                    "GROQ_API_KEY is not set. Export it in your environment before running the app."
                )
            try:
                from groq import Groq
            except Exception as exc:  # pragma: no cover - dependency issue
                raise LLMCallError(
                    "The groq package is not installed. Run: pip install -r requirements.txt"
                ) from exc
            self._groq_client = Groq(api_key=api_key)

    def complete_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, Any],
        max_retries: int = 2,
    ) -> dict[str, Any]:
        last_error: Exception | None = None
        for attempt in range(max_retries + 1):
            try:
                payload = self._single_completion(system_prompt=system_prompt, user_prompt=user_prompt)
                validate(instance=payload, schema=schema)
                return payload
            except Exception as exc:
                last_error = exc
                LOGGER.warning(
                    "LLM completion attempt %s/%s failed: %s",
                    attempt + 1,
                    max_retries + 1,
                    exc,
                    exc_info=True,
                )
                if attempt < max_retries:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                break

        LOGGER.error("LLM completion failed after all retries: %s", last_error)
        raise LLMCallError(f"Model response failed schema validation after retries: {last_error}")

    def _single_completion(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        if self.mode == "hosted_groq":
            return self._call_groq(system_prompt=system_prompt, user_prompt=user_prompt)
        if self.mode in {"offline_ollama", "hybrid_offline_fallback"}:
            return self._call_ollama(system_prompt=system_prompt, user_prompt=user_prompt)
        raise RuntimeError(f"Unsupported llm.mode value: {self.mode}")

    def _call_groq(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        if self._groq_client is None:
            raise RuntimeError("Groq client is not initialized.")

        append_request_log(
            config=self.config,
            component="llm",
            destination=f"groq:{self.groq_model}",
            mode=self.mode,
        )
        try:
            completion = self._groq_client.chat.completions.create(
                model=self.groq_model,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
            content = completion.choices[0].message.content or ""
            return _extract_json_object(content)
        except Exception:
            LOGGER.exception("Groq API call failed for model %s", self.groq_model)
            raise

    def _call_ollama(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        append_request_log(
            config=self.config,
            component="llm",
            destination=f"ollama:{self.ollama_model}",
            mode=self.mode,
        )
        try:
            response = requests.post(
                "http://localhost:11434/api/chat",
                timeout=self.timeout_seconds,
                json={
                    "model": self.ollama_model,
                    "stream": False,
                    "format": "json",
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            )
            response.raise_for_status()
            payload = response.json()
            content = payload.get("message", {}).get("content", "")
            return _extract_json_object(content)
        except Exception:
            LOGGER.exception("Ollama API call failed for model %s", self.ollama_model)
            raise
