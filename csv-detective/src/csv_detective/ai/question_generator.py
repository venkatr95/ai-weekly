"""Follow-up questions that name the finding they come from."""

from __future__ import annotations

from csv_detective.config import AnalysisSettings
from csv_detective.schemas.dataset import DatasetProfile
from csv_detective.schemas.finding import Finding, FindingCategory, SuggestedQuestion


def suggest_questions(findings: list[Finding], profile: DatasetProfile, settings: AnalysisSettings) -> list[SuggestedQuestion]:
    questions: list[SuggestedQuestion] = []
    columns = {column.name for column in profile.columns}
    date_names = [column.name for column in profile.columns if column.inferred_type.value == "datetime"]
    for finding in findings:
        if finding.category == FindingCategory.outlier and finding.affected_columns:
            column = finding.affected_columns[0]
            row = finding.affected_rows[0] if finding.affected_rows else None
            value = _first(finding.calculated_values.get("flagged_values"))
            if row is not None and value is not None:
                questions.append(
                    SuggestedQuestion(
                        question=f"Was the {column} value {value} on row {row} expected?",
                        rationale=f"That row was flagged by {finding.method}. An unusual value can be a real event or a data problem.",
                        related_findings=[finding.finding_id],
                        required_columns=[column],
                        analysis_method="Review the source record and compare it with the median stored on the finding.",
                    )
                )
                questions.append(
                    SuggestedQuestion(
                        question=f"Was there a promotion, bulk order, or another known reason for {column} on row {row}?",
                        rationale="The check only shows that the value is unusual in this file. A business reason would have to come from outside the CSV.",
                        related_findings=[finding.finding_id],
                        required_columns=[column],
                        analysis_method="Compare the flagged row with the source system. Do not infer a cause from the outlier fence.",
                    )
                )
            categories = [
                column_profile.name
                for column_profile in profile.columns
                if column_profile.inferred_type.value == "categorical" and column_profile.name != column
            ]
            for category in categories[:1]:
                questions.append(
                    SuggestedQuestion(
                        question=f"Does a similar {column} spike appear in other values of {category}?",
                        rationale="The flagged rows may be concentrated in one category.",
                        related_findings=[finding.finding_id],
                        required_columns=[column, category],
                        analysis_method=f"Group {column} by {category} and repeat the {finding.method} check.",
                    )
                )
            if settings.group_column and settings.group_column in columns and settings.group_column != column:
                questions.append(
                    SuggestedQuestion(
                        question=f"Does a similar {column} spike appear in other values of {settings.group_column}?",
                        rationale="The flagged rows may be concentrated in one group.",
                        related_findings=[finding.finding_id],
                        required_columns=[column, settings.group_column],
                        analysis_method=f"Group {column} by {settings.group_column} and repeat the same outlier method.",
                    )
                )
        if finding.category == FindingCategory.relationship and len(finding.affected_columns) >= 2:
            left, right = finding.affected_columns[0], finding.affected_columns[1]
            if finding.calculated_values.get("constant_ratio") is not None:
                questions.append(
                    SuggestedQuestion(
                        question=f"Is {right} always calculated from {left} with the same rate?",
                        rationale="The paired rows in this file share a constant ratio. That is a hypothesis about the source system, not a demonstrated formula.",
                        related_findings=[finding.finding_id],
                        required_columns=[left, right],
                        analysis_method=f"Divide {right} by {left} on rows that were not in this file and see whether the ratio stays constant.",
                    )
                )
            elif settings.group_column and settings.group_column in columns:
                questions.append(
                    SuggestedQuestion(
                        question=f"Does the relationship between {left} and {right} differ by {settings.group_column}?",
                        rationale="A single coefficient can hide a relationship that exists in only one group.",
                        related_findings=[finding.finding_id],
                        required_columns=[left, right, settings.group_column],
                        analysis_method=f"Compute the same correlation inside each {settings.group_column} value.",
                    )
                )
        if finding.method == "missing_rate" and finding.affected_columns and date_names:
            questions.append(
                SuggestedQuestion(
                    question=f"Are missing {finding.affected_columns[0]} values concentrated in one period of {date_names[0]}?",
                    rationale="Missingness that clusters in time is a different investigation from missingness spread across the file.",
                    related_findings=[finding.finding_id],
                    required_columns=[finding.affected_columns[0], date_names[0]],
                    analysis_method=f"Count missing {finding.affected_columns[0]} values by period of {date_names[0]}.",
                )
            )
        if finding.method == "insufficient_history":
            questions.append(
                SuggestedQuestion(
                    question="Is a longer extract available before treating a change as a trend?",
                    rationale=f"This file has {finding.sample_size} dated rows, which is below the trend minimum.",
                    related_findings=[finding.finding_id],
                    required_columns=finding.affected_columns,
                    analysis_method="Repeat the period aggregation on a longer date range.",
                )
            )
        if len(questions) >= 8:
            break
    return _unique(questions)[:8]


def _first(value: object) -> object | None:
    if isinstance(value, list) and value:
        return value[0]
    return None


def _unique(questions: list[SuggestedQuestion]) -> list[SuggestedQuestion]:
    seen: set[str] = set()
    ordered: list[SuggestedQuestion] = []
    for question in questions:
        if question.question in seen:
            continue
        seen.add(question.question)
        ordered.append(question)
    return ordered
