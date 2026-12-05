"""Optional xAI Responses API call. The heuristic provider does not use the network."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Callable

from csv_detective.ai.prompt_templates import system_prompt, user_prompt
from csv_detective.config import AnalysisSettings
from csv_detective.errors import ProviderError
from csv_detective.schemas.finding import Finding

Transport = Callable[[str, dict, str, float], dict]


def complete(settings: AnalysisSettings, findings: list[Finding], transport: Transport | None = None) -> dict:
    if settings.resolved_provider() != "xai":
        return {}
    if not settings.xai_api_key:
        raise ProviderError("The xai provider requires XAI_API_KEY.")
    body = {
        "model": settings.xai_model,
        "store": False,
        "input": [
            {"role": "system", "content": system_prompt()},
            {"role": "user", "content": user_prompt(findings)},
        ],
    }
    url = settings.xai_base_url.rstrip("/") + "/responses"
    try:
        response = (transport or post_json)(url, body, settings.xai_api_key, settings.request_timeout_seconds)
    except ProviderError:
        raise
    except Exception as exc:
        raise ProviderError(f"The model request failed ({exc.__class__.__name__}).") from exc
    return _parse_object(extract_output_text(response))


def post_json(url: str, payload: dict, api_key: str, timeout: float) -> dict:
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        raise ProviderError(f"The model provider returned HTTP {exc.code}.") from exc
    except urllib.error.URLError as exc:
        raise ProviderError("The model provider could not be reached.") from exc
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ProviderError("The model provider returned invalid JSON.") from exc
    if not isinstance(parsed, dict):
        raise ProviderError("The model provider returned an unexpected payload.")
    return parsed


def extract_output_text(payload: dict) -> str:
    chunks: list[str] = []
    for item in payload.get("output") or []:
        if not isinstance(item, dict) or item.get("type") != "message":
            continue
        for part in item.get("content") or []:
            if isinstance(part, dict) and part.get("type") == "output_text" and isinstance(part.get("text"), str):
                chunks.append(part["text"])
    text = "\n".join(chunks).strip()
    if text:
        return text
    output_text = payload.get("output_text")
    if isinstance(output_text, str) and output_text.strip():
        return output_text.strip()
    raise ProviderError("The model response did not contain output text.")


def _parse_object(text: str) -> dict:
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, re.DOTALL)
    if fence:
        cleaned = fence.group(1)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start >= 0 and end > start:
        cleaned = cleaned[start : end + 1]
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ProviderError("The model response was not a JSON object.") from exc
    if not isinstance(parsed, dict):
        raise ProviderError("The model response was not a JSON object.")
    return parsed
