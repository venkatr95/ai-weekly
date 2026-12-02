"""Propose a reproducible fix for a failing pytest test and show the evidence."""

from ai_error_explainer.pipeline import (
    apply_patch,
    diagnose,
    discard_session,
    inspect_project,
    propose_fix,
    verify_session,
)

__version__ = "0.1.0"

__all__ = [
    "apply_patch",
    "diagnose",
    "discard_session",
    "inspect_project",
    "propose_fix",
    "verify_session",
]
