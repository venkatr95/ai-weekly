"""Failures the command line can explain without a traceback."""


class AgentError(Exception):
    """A user-facing monitoring error."""


class UrlGuardError(AgentError):
    """The URL is not an allowed public HTTP or HTTPS destination."""


class RetrievalError(AgentError):
    """The page could not be retrieved under the configured access rules."""


class ProviderError(AgentError):
    """The optional model provider failed. Deterministic results stay usable."""
