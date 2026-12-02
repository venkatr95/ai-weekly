"""Build a ProposedPatch from a checked edit."""

from __future__ import annotations

from ai_error_explainer.analysis.mutations import Edit
from ai_error_explainer.patches.diff_validator import make_unified_diff, patch_hash
from ai_error_explainer.schemas.patch import ProposedPatch


def patch_from_edit(edit: Edit, relative: str, before: str) -> ProposedPatch:
    diff = make_unified_diff(relative, before, edit.new_source)
    return ProposedPatch(
        summary=edit.summary,
        unified_diff=diff,
        affected_files=[relative],
        rationale=edit.rationale,
        risks=[
            "The edit was checked against the failing example.",
            "A passing targeted test does not show that every caller still behaves as intended.",
        ],
        applied=False,
        patch_hash=patch_hash(diff),
        applies_cleanly=True,
    )
