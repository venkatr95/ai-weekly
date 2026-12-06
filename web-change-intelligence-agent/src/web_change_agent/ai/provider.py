"""Optional xAI Responses API call. The heuristic provider does not use the network."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

from web_change_agent.ai.prompts import system_prompt, user_prompt
from web_change_agent.config import Settings
from web_change_agent.errors import ProviderError
from web_change_agent.schemas.change import ChangeFinding
from web_change_agent.semantic.validate import explanation_is_faithful

Transport = Callable[[str, dict, str, float], dict]


def apply_explanations(
    settings: Settings,
    page_name: str,
    findings: list[ChangeFinding],
    transport: Transport | None = None,
) -> tuple[list[ChangeFinding], list[str]]:
    """Replace an explanation only when every number in it is already calculated."""

    notes: list[str] = []
    if settings.resolved_provider() != "xai" or not findings:
        return findings, notes
    if not settings.xai_api_key:
        notes.append("The xai provider was selected, but XAI_API_KEY is unset. Deterministic explanations were kept.")
        return findings, notes
    try:
        parsed = complete(settings, page_name, findings, transport)
    except ProviderError as exc:
        notes.append(f"{exc} Deterministic explanations were kept.")
        return findings, notes
    by_id = {item.get("finding_id"): item for item in parsed.get("explanations") or [] if isinstance(item, dict)}
    updated: list[ChangeFinding] = []
    for finding in findings:
        proposal = by_id.get(finding.finding_id)
        if not isinstance(proposal, dict) or not isinstance(proposal.get("explanation"), str):
            updated.append(finding)
            continue
        explanation = proposal["explanation"].strip()
        if not explanation or not explanation_is_faithful(explanation, finding):
            notes.append(f"{finding.finding_id} kept the deterministic explanation because the model text was not faithful.")
            updated.append(finding)
            continue
        uncertainty = proposal.get("uncertainty")
        limitations = list(finding.limitations)
        if isinstance(uncertainty, str) and uncertainty.strip() and uncertainty.strip() not in limitations:
            limitations.append(uncertainty.strip())
        impact = proposal.get("potential_impact")
        updated.append(
            finding.model_copy(
                update={
                    "explanation": explanation,
                    "limitations": limitations,
                    "potential_impact": impact.strip()
                    if isinstance(impact, str) and impact.strip()
                    else finding.potential_impact,
                }
            )
        )
    return updated, notes


def complete(
    settings: Settings,
    page_name: str,
    findings: list[ChangeFinding],
    transport: Transport | None = None,
) -> dict[str, Any]:
    body = {
        "model": settings.xai_model,
        "store": False,
        "input": [
            {"role": "system", "content": system_prompt()},
            {"role": "user", "content": user_prompt(page_name, findings)},
        ],
    }
    url = settings.xai_base_url.rstrip("/") + "/responses"
    response = (transport or post_json)(url, body, settings.xai_api_key, settings.llm_timeout_seconds)
    return _parse_object(extract_output_text(response))


def post_json(url: str, payload: dict, api_key: str, timeout: float) -> dict:
    import urllib.error
    import urllib.request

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


def _parse_object(text: str) -> dict[str, Any]:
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
