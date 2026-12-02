"""Runtime configuration. The default provider does not call a network service."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from ai_error_explainer.errors import ConfigurationError

ProviderName = Literal["heuristic", "xai"]


def load_dotenv(path: Path) -> None:
    """Load KEY=VALUE pairs that are not already set in the environment."""

    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _env_str(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    return value.strip()


class Settings(BaseModel):
    provider: ProviderName = "heuristic"
    xai_api_key: str | None = None
    xai_model: str = "grok-4.7"
    xai_base_url: str = "https://api.x.ai/v1"
    request_timeout_seconds: float = 60
    secrets: list[str] = Field(default_factory=list)

    def require_xai(self) -> None:
        if not self.xai_api_key:
            raise ConfigurationError(
                "The xai provider requires XAI_API_KEY. "
                "The key is read from the environment and is not stored in reports."
            )

    @classmethod
    def from_env(
        cls,
        provider: str | None = None,
        model: str | None = None,
        env_file: Path | None = None,
    ) -> "Settings":
        load_dotenv(env_file or Path(".env"))
        chosen = provider or _env_str("EXPLAINER_PROVIDER", "heuristic")
        if chosen not in {"heuristic", "xai"}:
            raise ConfigurationError(
                "EXPLAINER_PROVIDER must be heuristic or xai. "
                f"Received {chosen!r}."
            )
        key = _env_str("XAI_API_KEY")
        secrets = [key] if key else []
        return cls(
            provider=chosen,  # type: ignore[arg-type]
            xai_api_key=key,
            xai_model=model or _env_str("XAI_MODEL", "grok-4.7") or "grok-4.7",
            xai_base_url=_env_str("XAI_BASE_URL", "https://api.x.ai/v1") or "https://api.x.ai/v1",
            secrets=secrets,
        )
