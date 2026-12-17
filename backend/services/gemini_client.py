"""Google Gemini API client for grounded synthesis, comparison, and explanations.

Requires GEMINI_API_KEY in .env; never silently fabricates responses when missing.
"""
from __future__ import annotations

import json
import re
from typing import Any, Optional

import httpx

from backend.config import settings


class GeminiError(RuntimeError):
    """Raised when Gemini is unconfigured, unreachable, or returns invalid output."""

    def __init__(self, message: str, code: str = "GEMINI_ERROR", status_code: int = 503):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


def _extract_json_block(text: str) -> Any:
    cleaned = text.strip()
    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fenced:
        cleaned = fenced.group(1).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start_obj = cleaned.find("{")
        end_obj = cleaned.rfind("}")
        start_arr = cleaned.find("[")
        end_arr = cleaned.rfind("]")
        if start_obj != -1 and end_obj > start_obj and (start_arr == -1 or start_obj < start_arr):
            return json.loads(cleaned[start_obj : end_obj + 1])
        if start_arr != -1 and end_arr > start_arr:
            return json.loads(cleaned[start_arr : end_arr + 1])
        raise


class GeminiClient:
    """Thin async client calling the official Gemini REST API with strict validation."""

    def _require_key(self) -> str:
        key = (settings.gemini_api_key or "").strip()
        if not key:
            raise GeminiError(
                "GEMINI_API_KEY is not configured in .env. Please set GEMINI_API_KEY to enable AI synthesis, RAG explanations, comparisons, gap questions, and feasibility narratives.",
                code="GEMINI_KEY_MISSING",
                status_code=503,
            )
        return key

    async def generate_text(
        self,
        prompt: str,
        system_instruction: Optional[str] = None,
        temperature: float = 0.2,
        response_mime_type: Optional[str] = None,
    ) -> str:
        api_key = self._require_key()
        primary = settings.gemini_model or "gemini-3-flash-preview"
        candidates_models = list(
            dict.fromkeys(
                [primary, "gemini-3-flash-preview", "gemini-3.1-flash-lite-preview", "gemini-flash-latest"]
            )
        )

        payload: dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature},
        }
        if system_instruction:
            payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}
        if response_mime_type:
            payload["generationConfig"]["responseMimeType"] = response_mime_type

        last_err: Optional[GeminiError] = None
        for model in candidates_models:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            try:
                async with httpx.AsyncClient(timeout=60.0) as client:
                    resp = await client.post(url, params={"key": api_key}, json=payload)
            except httpx.HTTPError as exc:
                last_err = GeminiError(
                    f"Failed to reach Gemini API: {exc}",
                    code="GEMINI_NETWORK_ERROR",
                    status_code=502,
                )
                continue

            if resp.status_code in {404, 429, 503}:
                last_err = GeminiError(
                    f"Gemini API ({model}) returned HTTP {resp.status_code}: {resp.text[:300]}",
                    code="GEMINI_API_UNAVAILABLE",
                    status_code=503,
                )
                continue

            if resp.status_code >= 400:
                detail = resp.text[:400]
                raise GeminiError(
                    f"Gemini API returned HTTP {resp.status_code}: {detail}",
                    code="GEMINI_API_ERROR",
                    status_code=502 if resp.status_code >= 500 else resp.status_code,
                )

            data = resp.json()
            candidates = data.get("candidates") or []
            if not candidates:
                raise GeminiError(
                    "Gemini API returned no candidates.",
                    code="GEMINI_EMPTY_RESPONSE",
                    status_code=502,
                )
            parts = candidates[0].get("content", {}).get("parts", [])
            text = "".join(p.get("text", "") for p in parts).strip()
            if not text:
                raise GeminiError(
                    "Gemini API returned an empty text payload.",
                    code="GEMINI_EMPTY_RESPONSE",
                    status_code=502,
                )
            return text

        raise last_err or GeminiError("Gemini API call failed.", code="GEMINI_API_ERROR", status_code=502)

    async def generate_json(
        self,
        prompt: str,
        system_instruction: Optional[str] = None,
        temperature: float = 0.15,
    ) -> Any:
        raw = await self.generate_text(
            prompt=prompt,
            system_instruction=system_instruction,
            temperature=temperature,
            response_mime_type="application/json",
        )
        try:
            return _extract_json_block(raw)
        except Exception as exc:
            raise GeminiError(
                f"Gemini returned malformed JSON that failed schema validation: {exc}",
                code="GEMINI_INVALID_JSON",
                status_code=502,
            ) from exc


gemini_client = GeminiClient()
