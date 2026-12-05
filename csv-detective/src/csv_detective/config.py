"""Settings from the command line and the environment. Secrets stay out of reports."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

LINE = "__csv_line__"

DEFAULT_MARKERS = ("", "NA", "N/A", "NULL", "null", "NaN", "nan")
SENSITIVE_NAME_PARTS = (
    "password",
    "passwd",
    "secret",
    "ssn",
    "social_security",
    "credit_card",
    "card_number",
    "api_key",
    "token",
    "authorization",
)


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
class AnalysisSettings:
    delimiter: str | None = None
    encoding: str | None = None
    date_column: str | None = None
    target_column: str | None = None
    group_column: str | None = None
    key_column: str | None = None
    column_types: dict[str, str] = field(default_factory=dict)
    outlier_method: str = "iqr"
    outlier_threshold: float | None = None
    max_rows: int = 100_000
    sample_size: int | None = None
    seed: int = 0
    missing_markers: tuple[str, ...] = DEFAULT_MARKERS
    rare_category_threshold: float = 0.05
    high_missing_threshold: float = 0.2
    correlation_threshold: float = 0.7
    non_negative_columns: tuple[str, ...] = ()
    redact_columns: tuple[str, ...] = ()
    show_rows: bool = False
    hide_samples: bool = False
    no_llm: bool = False
    provider: str = "heuristic"
    xai_model: str = "grok-4.7"
    xai_base_url: str = "https://api.x.ai/v1"
    xai_api_key: str = ""
    request_timeout_seconds: float = 60.0
    minimum_trend_records: int = 12
    iqr_multiplier: float = 1.5
    z_threshold: float = 3.0
    modified_z_threshold: float = 3.5

    def resolved_provider(self) -> str:
        if self.no_llm:
            return "heuristic"
        return self.provider

    def apply_environment(self) -> None:
        self.provider = os.environ.get("CSV_DETECTIVE_PROVIDER", self.provider)
        self.xai_model = os.environ.get("XAI_MODEL", self.xai_model)
        self.xai_base_url = os.environ.get("XAI_BASE_URL", self.xai_base_url)
        self.xai_api_key = os.environ.get("XAI_API_KEY", "")

    def threshold_for(self, method: str) -> float:
        if self.outlier_threshold is not None:
            return self.outlier_threshold
        if method == "zscore":
            return self.z_threshold
        if method == "modified_zscore":
            return self.modified_z_threshold
        return self.iqr_multiplier

    def public_metadata(self) -> dict[str, object]:
        key_state = "set" if self.xai_api_key else "unset"
        return {
            "provider": self.resolved_provider(),
            "outlier_method": self.outlier_method,
            "outlier_threshold": self.outlier_threshold,
            "iqr_multiplier": self.threshold_for("iqr") if self.outlier_method in {"iqr", "all"} else self.iqr_multiplier,
            "z_threshold": self.threshold_for("zscore") if self.outlier_method in {"zscore", "all"} else self.z_threshold,
            "modified_z_threshold": self.threshold_for("modified_zscore")
            if self.outlier_method in {"modified_zscore", "all"}
            else self.modified_z_threshold,
            "max_rows": self.max_rows,
            "sample_size": self.sample_size,
            "seed": self.seed,
            "correlation_threshold": self.correlation_threshold,
            "rare_category_threshold": self.rare_category_threshold,
            "high_missing_threshold": self.high_missing_threshold,
            "minimum_trend_records": self.minimum_trend_records,
            "date_column": self.date_column,
            "target_column": self.target_column,
            "group_column": self.group_column,
            "key_column": self.key_column,
            "column_types": dict(self.column_types),
            "non_negative_columns": list(self.non_negative_columns),
            "XAI_MODEL": self.xai_model,
            "XAI_API_KEY": key_state,
        }
