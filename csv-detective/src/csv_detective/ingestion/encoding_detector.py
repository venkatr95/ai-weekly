"""Choose an encoding. A guessed Latin-1 decode is reported, not hidden."""

from __future__ import annotations

from csv_detective.errors import DetectiveError

_ORDER = ("utf-8", "cp1252", "latin-1")


def decode_bytes(payload: bytes, encoding: str | None) -> tuple[str, str, list[str]]:
    warnings: list[str] = []
    if encoding:
        try:
            return payload.decode(encoding), encoding, warnings
        except UnicodeDecodeError as exc:
            raise DetectiveError(f"The file could not be decoded as {encoding}.") from exc
    if payload.startswith(b"\xef\xbb\xbf"):
        return payload.decode("utf-8-sig"), "utf-8-sig", warnings
    for name in _ORDER:
        try:
            text = payload.decode(name)
        except UnicodeDecodeError:
            continue
        if name == "latin-1":
            warnings.append("The encoding was not valid UTF-8 or cp1252. Latin-1 was used as a fallback.")
        elif name == "cp1252":
            warnings.append("The file was not valid UTF-8. cp1252 was used.")
        return text, name, warnings
    raise DetectiveError("The file could not be decoded.")
