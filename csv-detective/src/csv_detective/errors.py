"""Errors a caller can catch. They do not include file contents or secrets."""


class DetectiveError(Exception):
    """The analysis cannot continue because the input or the settings are unusable."""


class ProviderError(DetectiveError):
    """The language-model request failed. Deterministic findings stay usable."""
