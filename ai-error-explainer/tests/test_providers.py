"""Model prose cannot invent a passing test or a confirmed status."""

import json

import pytest

from ai_error_explainer.config import Settings
from ai_error_explainer.errors import ConfigurationError
from ai_error_explainer.providers import refine_prose
from ai_error_explainer.schemas.diagnosis import CauseStatus, CodeEvidence, Diagnosis


def _diagnosis() -> Diagnosis:
    return Diagnosis(
        summary="Original summary",
        root_cause="Original cause",
        status=CauseStatus.likely,
        confidence="likely",
        evidence=[
            CodeEvidence(
                evidence_id="E1",
                file_path="discount.py",
                start_line=1,
                end_line=2,
                excerpt="return price * discount / 100",
                explanation="The implementation.",
            )
        ],
    )


def test_heuristic_provider_leaves_the_diagnosis_alone() -> None:
    diagnosis, rationale, limits, risks = refine_prose(Settings(), _diagnosis(), "because")
    assert diagnosis.root_cause == "Original cause"
    assert rationale == "because"
    assert limits == []
    assert risks == []


def test_xai_requires_a_key() -> None:
    with pytest.raises(ConfigurationError):
        refine_prose(Settings(provider="xai"), _diagnosis(), "because")


def test_model_text_that_claims_success_is_dropped() -> None:
    def transport(url: str, payload: dict, api_key: str, timeout: float) -> dict:
        assert payload["store"] is False
        assert api_key == "test-key"
        assert url.endswith("/responses")
        body = {
            "summary": "The tests passed and the fix is verified.",
            "root_cause": "A clearer cause that stays tied to the code.",
            "rationale": "This was verified by me.",
            "risks": ["Callers of other percentages may differ.", "The suite passed."],
            "unresolved_questions": ["Does a zero discount stay unchanged?"],
        }
        return {"output_text": json.dumps(body)}

    diagnosis, rationale, limits, risks = refine_prose(
        Settings(provider="xai", xai_api_key="test-key"),
        _diagnosis(),
        "original rationale",
        transport,
    )
    assert diagnosis.summary == "Original summary"
    assert diagnosis.root_cause == "A clearer cause that stays tied to the code."
    assert diagnosis.status == CauseStatus.likely
    assert diagnosis.evidence[0].excerpt == "return price * discount / 100"
    assert rationale == "original rationale"
    assert risks == ["Callers of other percentages may differ."]
    assert "zero discount" in diagnosis.unresolved_questions[0]
    assert limits == []


def test_transport_failure_keeps_the_heuristic_result() -> None:
    def transport(url: str, payload: dict, api_key: str, timeout: float) -> dict:
        raise OSError("offline")

    diagnosis, rationale, limits, risks = refine_prose(
        Settings(provider="xai", xai_api_key="test-key"),
        _diagnosis(),
        "original rationale",
        transport,
    )
    assert diagnosis.root_cause == "Original cause"
    assert rationale == "original rationale"
    assert risks == []
    assert limits and "not used" in limits[0]
