"""Project entry point. Adds src/ to the path and runs the Typer application."""

from __future__ import annotations

import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from ai_error_explainer.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
