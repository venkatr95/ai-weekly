"""Run ingestion, deterministic checks, explanations, and the report."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

from csv_detective.ai.explanation_generator import apply_explanations
from csv_detective.ai.question_generator import suggest_questions
from csv_detective.comparison.row_comparator import compare_tables
from csv_detective.config import AnalysisSettings
from csv_detective.errors import DetectiveError
from csv_detective.findings.finding_builder import build_finding
from csv_detective.findings.finding_prioritizer import prioritize
from csv_detective.findings.from_statistics import outlier_findings, relationship_findings
from csv_detective.ingestion.csv_loader import analysis_frame, load_csv
from csv_detective.profiling.dataset_profiler import profile_dataset
from csv_detective.quality.category_normalizer import category_findings
from csv_detective.quality.duplicate_detector import duplicate_findings
from csv_detective.quality.missing_value_detector import missing_findings
from csv_detective.quality.type_consistency import type_findings
from csv_detective.quality.value_validator import validation_findings
from csv_detective.schemas.finding import FindingCategory, Severity
from csv_detective.schemas.report import AnalysisReport
from csv_detective.storage.session_store import SessionStore
from csv_detective.trends.trend_detector import trend_findings


def analyze_file(
    path: Path,
    settings: AnalysisSettings,
    store: SessionStore | None = None,
    transport=None,
) -> AnalysisReport:
    loaded = load_csv(path, settings)
    try:
        profile = profile_dataset(loaded, settings)
    except ValueError as exc:
        raise DetectiveError(str(exc)) from exc
    statistical = analysis_frame(loaded, settings)
    statistical_loaded = loaded
    if statistical is not loaded.frame:
        statistical_loaded = _with_frame(loaded, statistical)
    findings = []
    findings.extend(_parse_findings(loaded, profile))
    findings.extend(missing_findings(loaded, profile, settings))
    findings.extend(duplicate_findings(loaded, profile, settings))
    findings.extend(type_findings(loaded, profile, settings))
    findings.extend(validation_findings(loaded, profile, settings))
    findings.extend(category_findings(loaded, profile, settings))
    findings.extend(outlier_findings(statistical_loaded, profile, settings))
    findings.extend(relationship_findings(statistical_loaded, profile, settings))
    findings.extend(trend_findings(statistical_loaded, profile, settings))
    if profile.sampled:
        for index, finding in enumerate(findings):
            if finding.category.value in {"outlier", "distribution", "relationship", "trend"}:
                note = f"This check used a random sample of {profile.sample_size} rows with seed {profile.sample_seed}."
                if note not in finding.limitations:
                    findings[index] = finding.model_copy(update={"limitations": finding.limitations + [note]})
    findings = prioritize(findings, settings)
    questions = suggest_questions(findings, profile, settings)
    findings, provider_notes = apply_explanations(findings, settings, transport)
    report = AnalysisReport(
        session_id=_session_id(),
        created_at=_now(),
        dataset_profile=profile,
        findings=findings,
        suggested_questions=questions,
        analysis_metadata=settings.public_metadata(),
        limitations=_limitations(profile, provider_notes),
        provider=settings.resolved_provider(),
    )
    if store is not None:
        store.save(report, str(path))
    return report


def inspect_file(path: Path, settings: AnalysisSettings) -> str:
    loaded = load_csv(path, settings)
    profile = profile_dataset(loaded, settings)
    lines = [
        f"{profile.filename}: {profile.row_count} rows, {profile.column_count} columns",
        f"Encoding {profile.encoding}, delimiter {profile.delimiter}",
        f"Missing cells {profile.missing_cells} ({profile.missing_percentage:.2%})",
        f"Duplicate extra rows {profile.duplicate_rows}",
        f"Rejected rows {profile.rejected_rows}",
        f"Fingerprint {profile.fingerprint}",
        "",
    ]
    for column in profile.columns:
        lines.append(
            f"- {column.name}: {column.inferred_type.value}, missing {column.null_count}, unique {column.unique_count}"
        )
    for warning in profile.warnings:
        lines.append(f"warning: {warning}")
    return "\n".join(lines)


def compare_files(left: Path, right: Path, settings: AnalysisSettings, store: SessionStore | None = None) -> AnalysisReport:
    loaded, profile, findings, summary, right_profile = compare_tables(left, right, settings)
    findings = prioritize(findings, settings)
    report = AnalysisReport(
        session_id=_session_id(),
        created_at=_now(),
        dataset_profile=profile,
        findings=findings,
        suggested_questions=[],
        analysis_metadata={
            **settings.public_metadata(),
            "right_filename": right_profile.filename,
            "right_fingerprint": right_profile.fingerprint,
            "right_row_count": right_profile.row_count,
        },
        limitations=[
            summary.key_note,
            "Comparison describes differences between the two files. It does not say which file is correct.",
        ],
        comparison=summary,
        provider="heuristic",
    )
    if store is not None:
        store.save(report, f"{left} -> {right}")
    _ = loaded
    return report


def _parse_findings(loaded, profile):
    findings = []
    if profile.row_count == 0 and not loaded.rejected:
        findings.append(
            build_finding(
                finding_id="empty-file",
                category=FindingCategory.overview,
                severity=Severity.high,
                title="The file has no data rows",
                description="No data rows were loaded.",
                method="empty_file",
                columns=[],
                rows=[],
                parameters={},
                calculated_values={"row_count": 0},
                limitations=["An empty extract cannot support a statistical finding."],
                sample_size=0,
                fingerprint=profile.fingerprint,
            )
        )
    if loaded.rejected:
        reasons: dict[str, int] = {}
        for item in loaded.rejected:
            reasons[item.reason] = reasons.get(item.reason, 0) + 1
        findings.append(
            build_finding(
                finding_id="rejected-rows",
                category=FindingCategory.quality,
                severity=Severity.high,
                title="Some rows were rejected",
                description=f"{len(loaded.rejected)} rows were not loaded. The reasons are listed in the calculated values.",
                method="malformed_row",
                columns=[],
                rows=[item.line_number for item in loaded.rejected],
                parameters={},
                calculated_values={"rejected_count": len(loaded.rejected), "reasons": reasons},
                limitations=["Rejected rows are excluded from later calculations and are still listed here."],
                sample_size=profile.row_count,
                fingerprint=profile.fingerprint,
            )
        )
    return findings


def _limitations(profile, provider_notes: list[str]) -> list[str]:
    notes = [
        "Figures in this report come from the Python calculations stored on each finding.",
        "Descriptive statistics are not statistical inference.",
        "An unusual value is not automatically an error.",
        "A correlation does not establish causation.",
        "The language model, when used, may rephrase a finding. It does not replace the calculated values.",
    ]
    notes.extend(profile.warnings)
    notes.extend(provider_notes)
    if profile.rows_not_loaded:
        notes.append(f"{profile.rows_not_loaded} data rows were not loaded because of the row limit.")
    if profile.sampled and profile.sample_size is not None:
        notes.append(
            f"Outliers, relationships, and trends used a sample of {profile.sample_size} rows with seed {profile.sample_seed}."
        )
    return notes


def _with_frame(loaded, frame):
    from dataclasses import replace

    return replace(loaded, frame=frame)


def _session_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}-{uuid.uuid4().hex[:8]}"


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
