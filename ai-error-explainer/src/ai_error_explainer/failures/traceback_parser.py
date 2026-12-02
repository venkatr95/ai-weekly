"""Parse Python tracebacks and pytest failure sections."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ai_error_explainer.schemas.failure import StackFrame

_FRAME = re.compile(r'^\s*File "(?P<file>.*)", line (?P<line>\d+), in (?P<func>.*)$')
_PYTEST_FRAME = re.compile(r"^(?P<file>.+\.py):(?P<line>\d+):\s+in\s+(?P<func>\S+)\s*$")
_PYTEST_LOCATION = re.compile(
    r"^(?P<file>.+\.py):(?P<line>\d+):\s+(?P<exc>[A-Za-z_][A-Za-z0-9_.]*)\s*$"
)
_EXC = re.compile(r"^(?P<type>[A-Za-z_][A-Za-z0-9_.]*)(?::\s*(?P<msg>.*))?$")
_FAILED = re.compile(r"^(FAILED|ERROR)\s+(?P<nodeid>\S+)(?:\s+-\s+(?P<reason>.*))?$")
_VERBOSE = re.compile(r"^(?P<nodeid>\S+::\S+)\s+(?P<status>PASSED|FAILED|ERROR|SKIPPED)\b")
_ASSERT = re.compile(r"assert\s+(?P<left>.+?)\s*==\s*(?P<right>.+)$")
_WHERE = re.compile(r"where\s+(?P<actual>.+?)\s+=\s+(?P<call>[A-Za-z_][\w.]*)\((?P<args>.*)\)\s*$")
_COUNTS = re.compile(r"(\d+)\s+(passed|failed|skipped|error|errors)\b")
_HEADER = re.compile(r"^_{5,}\s+(?P<name>.+?)\s+_{5,}$")


@dataclass
class ParsedFailure:
    exception_type: str | None = None
    message: str = ""
    test_name: str | None = None
    nodeid: str | None = None
    file_path: str | None = None
    line_number: int | None = None
    frames: list[StackFrame] = field(default_factory=list)
    assertion_actual: str | None = None
    assertion_expected: str | None = None
    raw_output: str = ""


def parse_counts(text: str) -> dict[str, int]:
    counts = {"passed": 0, "failed": 0, "skipped": 0, "errors": 0}
    for match in _COUNTS.finditer(text):
        number = int(match.group(1))
        label = match.group(2)
        if label == "error":
            label = "errors"
        counts[label] = number
    return counts


def parse_nodeids(text: str) -> list[tuple[str, str]]:
    """Return (nodeid, kind) pairs from pytest summary and verbose lines."""

    found: list[tuple[str, str]] = []
    seen: set[str] = set()
    for raw in text.splitlines():
        line = raw.strip()
        verbose = _VERBOSE.match(line)
        if verbose:
            nodeid = _normalize_nodeid(verbose.group("nodeid"))
            status = verbose.group("status").lower()
            key = f"{status}:{nodeid}"
            if key not in seen:
                seen.add(key)
                found.append((nodeid, status))
            continue
        failed = _FAILED.match(line)
        if failed:
            nodeid = _normalize_nodeid(failed.group("nodeid"))
            kind = "error" if line.startswith("ERROR") else "failed"
            key = f"{kind}:{nodeid}"
            if key not in seen:
                seen.add(key)
                found.append((nodeid, kind))
    return found


def parse_failures(text: str) -> list[ParsedFailure]:
    """Split pytest output or a Python traceback into one record per failure."""

    if not text or not text.strip():
        return []
    summary = parse_nodeids(text)
    failed_ids = [nodeid for nodeid, kind in summary if kind in {"failed", "error"}]
    sections = _split_pytest_sections(text)
    parsed: list[ParsedFailure] = []
    if sections:
        for name, body in sections:
            item = _parse_section(name, body, text)
            parsed.append(item)
    elif "Traceback (most recent call last):" in text:
        parsed.append(_parse_python_traceback(text))
    else:
        parsed.append(
            ParsedFailure(
                message=text.strip()[:4000],
                raw_output=text,
                nodeid=failed_ids[0] if failed_ids else None,
            )
        )
    if failed_ids:
        for index, item in enumerate(parsed):
            if item.nodeid is None and index < len(failed_ids):
                item.nodeid = failed_ids[index]
        if parsed:
            related = [nodeid for nodeid in failed_ids if nodeid != parsed[0].nodeid]
            for item in parsed:
                item.raw_output = text
            parsed[0].__dict__["related_nodeids"] = related
    else:
        for item in parsed:
            item.raw_output = text
    _fill_assertion_details(parsed)
    return parsed


def _split_pytest_sections(text: str) -> list[tuple[str | None, str]]:
    lines = text.splitlines()
    sections: list[tuple[str | None, str]] = []
    current_name: str | None = None
    current: list[str] = []
    seen_header = False
    for line in lines:
        header = _HEADER.match(line.strip())
        if header and not line.strip().startswith("===="):
            if seen_header and current:
                sections.append((current_name, "\n".join(current)))
            elif current and not seen_header:
                # Keep the session header out of the first failure body.
                current = []
            seen_header = True
            current_name = header.group("name").strip()
            current = [line]
            continue
        if seen_header and line.startswith("====") and "short test summary" in line:
            if current:
                sections.append((current_name, "\n".join(current)))
            current = []
            seen_header = False
            continue
        if seen_header:
            current.append(line)
    if seen_header and current:
        sections.append((current_name, "\n".join(current)))
    return sections


def _parse_section(name: str | None, body: str, full_text: str) -> ParsedFailure:
    frames, message_lines, exception_type = _frames_from_pytest(body)
    if not frames and "Traceback (most recent call last):" in body:
        return _parse_python_traceback(body, test_name=name)
    message = "\n".join(message_lines).strip()
    if exception_type is None and message.startswith("assert "):
        exception_type = "AssertionError"
    file_path = frames[-1].file_path if frames else None
    line_number = frames[-1].line_number if frames else None
    # Prefer the last project-looking frame that is a test file for the failure location.
    for frame in frames:
        if frame.file_path and _looks_like_test(frame.file_path):
            file_path = frame.file_path
            line_number = frame.line_number
    nodeid = _nodeid_for_name(name, full_text)
    return ParsedFailure(
        exception_type=exception_type,
        message=message or body.strip()[:2000],
        test_name=name,
        nodeid=nodeid,
        file_path=file_path,
        line_number=line_number,
        frames=frames,
        raw_output=full_text,
    )


def _frames_from_pytest(body: str) -> tuple[list[StackFrame], list[str], str | None]:
    frames: list[StackFrame] = []
    message_lines: list[str] = []
    exception_type: str | None = None
    pending_code: str | None = None
    lines = body.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        stripped = line.strip()
        if stripped.startswith(">"):
            pending_code = stripped[1:].strip()
            index += 1
            continue
        location = _PYTEST_LOCATION.match(stripped)
        if location and ": in " not in stripped:
            frames.append(
                StackFrame(
                    file_path=location.group("file"),
                    line_number=int(location.group("line")),
                    function=None,
                    code=pending_code,
                )
            )
            if exception_type is None:
                exception_type = location.group("exc")
            pending_code = None
            index += 1
            continue
        frame_match = _PYTEST_FRAME.match(stripped)
        if frame_match:
            code = None
            if index + 1 < len(lines) and lines[index + 1].startswith("    "):
                code = lines[index + 1].strip()
            frames.append(
                StackFrame(
                    file_path=frame_match.group("file"),
                    line_number=int(frame_match.group("line")),
                    function=frame_match.group("func"),
                    code=code,
                )
            )
            index += 1
            continue
        if stripped.startswith("E ") or stripped == "E":
            payload = stripped[1:].strip()
            if payload:
                message_lines.append(payload)
                exc_match = _EXC.match(payload)
                if exc_match and exc_match.group("type") not in {"assert", "where"} and payload[:1].isupper():
                    if exception_type is None:
                        exception_type = exc_match.group("type")
            index += 1
            continue
        index += 1
    return frames, message_lines, exception_type


def _parse_python_traceback(text: str, test_name: str | None = None) -> ParsedFailure:
    frames: list[StackFrame] = []
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        match = _FRAME.match(lines[index])
        if match:
            code = None
            if index + 1 < len(lines) and lines[index + 1].startswith("    "):
                code = lines[index + 1].strip()
            frames.append(
                StackFrame(
                    file_path=match.group("file"),
                    line_number=int(match.group("line")),
                    function=match.group("func"),
                    code=code,
                )
            )
        index += 1
    exception_type = None
    message = ""
    for line in reversed(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith("During handling") or stripped.startswith("The above exception"):
            continue
        exc_match = _EXC.match(stripped)
        if exc_match and exc_match.group("type")[:1].isupper() and not stripped.startswith("File "):
            exception_type = exc_match.group("type").split(".")[-1]
            message = exc_match.group("msg") or stripped
            break
    return ParsedFailure(
        exception_type=exception_type,
        message=message,
        test_name=test_name,
        file_path=frames[-1].file_path if frames else None,
        line_number=frames[-1].line_number if frames else None,
        frames=frames,
        raw_output=text,
    )


def _fill_assertion_details(items: list[ParsedFailure]) -> None:
    for item in items:
        for line in item.message.splitlines():
            cleaned = line.strip()
            cleaned = re.sub(r"^[+]\s*", "", cleaned)
            where = _WHERE.search(cleaned)
            if where and item.assertion_actual is None:
                item.assertion_actual = where.group("actual").strip()
            assert_match = _ASSERT.search(cleaned)
            if assert_match and item.assertion_expected is None:
                left = assert_match.group("left").strip()
                left = re.sub(r"^[A-Za-z_][A-Za-z0-9_.]*:\s*", "", left)
                item.assertion_actual = item.assertion_actual or left
                item.assertion_expected = assert_match.group("right").strip()


def _nodeid_for_name(name: str | None, text: str) -> str | None:
    if not name:
        return None
    for nodeid, kind in parse_nodeids(text):
        if kind not in {"failed", "error"}:
            continue
        tail = nodeid.split("::")[-1]
        if tail == name or name in nodeid:
            return nodeid
    return None


def _normalize_nodeid(nodeid: str) -> str:
    path, separator, rest = nodeid.partition("::")
    path = path.replace("\\", "/")
    if separator:
        return f"{path}::{rest}"
    return path


def _looks_like_test(file_path: str) -> bool:
    name = file_path.replace("\\", "/").split("/")[-1]
    return name.startswith("test_") or name.endswith("_test.py") or "/tests/" in file_path.replace("\\", "/")
