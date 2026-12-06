"""Settings from the command line and the environment. Secrets stay out of reports."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

USER_AGENT = "web-change-intelligence-agent/1.0"


def load_dotenv(path: Path) -> None:
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass
class Settings:
    provider: str = "heuristic"
    no_llm: bool = False
    xai_api_key: str = ""
    xai_model: str = "grok-4.7"
    xai_base_url: str = "https://api.x.ai/v1"
    timeout_seconds: float = 20.0
    llm_timeout_seconds: float = 60.0
    max_bytes: int = 2_000_000
    max_redirects: int = 5
    retries: int = 2
    min_interval_seconds: float = 1.0
    allow_private: bool = False
    user_agent: str = USER_AGENT

    def resolved_provider(self) -> str:
        if self.no_llm or self.provider != "xai":
            return "heuristic"
        return "xai"

    def public_metadata(self) -> dict[str, str]:
        return {
            "provider": self.resolved_provider(),
            "xai_model": self.xai_model,
            "xai_api_key": "set" if self.xai_api_key else "unset",
        }


def settings_from_env() -> Settings:
    provider = os.environ.get("WEB_CHANGE_PROVIDER", "heuristic").strip().lower() or "heuristic"
    return Settings(
        provider=provider,
        xai_api_key=os.environ.get("XAI_API_KEY", ""),
        xai_model=os.environ.get("XAI_MODEL", "grok-4.7").strip() or "grok-4.7",
        xai_base_url=os.environ.get("XAI_BASE_URL", "https://api.x.ai/v1").strip()
        or "https://api.x.ai/v1",
    )
