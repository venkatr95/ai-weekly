"""Errors raised by the explainer itself.

Project failures under diagnosis are data. They are not these exceptions.
"""

from __future__ import annotations


class ExplainerError(Exception):
    """The tool could not complete the requested command."""


class ConfigurationError(ExplainerError):
    """Settings or arguments are incomplete."""


class PatchError(ExplainerError):
    """A diff is invalid or cannot be applied inside the workspace."""


class IsolationError(ExplainerError):
    """The requested execution isolation is unavailable."""


class ExecutionRefused(ExplainerError):
    """A test command was refused because no execution mode was selected."""


class ProviderError(ExplainerError):
    """The model provider failed or returned a response the tool will not use."""
