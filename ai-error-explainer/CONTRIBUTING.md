# Contributing

## Setup

```powershell
cd ai-error-explainer
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m pytest
```

Use the `py` launcher when `python` is not on `PATH`. Keep the virtual environment in this project. Run pytest from this directory so the collection does not pick up other projects under `ai-weekly`. `pytest.ini` sets `pythonpath = src .` and `testpaths = tests`, and it does not recurse into `examples/`.

## Fixtures stay buggy

Files under `examples/` are the bugs. A patch belongs in a session workspace, which the tool deletes or leaves outside the fixture. Do not "fix" `discount.py`, `scale.py`, or the other fixture sources. Tests hash those files and expect the original behavior.

Do not name a fixture module `numbers` or `app`. Those names collide with the standard library or with other projects when pytest is started from the wrong directory. The async fixture is `doubler.py`. The missing-package fixture is `catalog.py`.

## Tests

Unit tests cover parsing, classification, the interpreter's edits, diff rejection, report wording, the Docker argument list, and timeouts. `tests/test_evaluation.py` runs every manifest fixture in workspace mode. That file is the end-to-end check. It takes longer than the unit tests because each fixture starts pytest.

A new bug fixture needs:

- a tiny project with a failing pytest
- an entry in `examples/manifest.json`
- `expected_status`, `expected_verified`, `expect_patch`, and `patch_contains`
- no edit to the tests as the "fix"

## Behavior that should stay true

- `--execution` defaults to `none`.
- A report never says `PASSED` unless that command's status is `passed` and the exit code is 0.
- `confirmed` and `verified` require a targeted pass and no failed regression. The Pydantic model rejects anything else.
- Test files are not patch targets.
- The xAI provider cannot override a failed or unrun test.
- Docker is not silently replaced with a host run.

## Secrets

Do not commit `.env`. `.env.example` has empty placeholders. Reports may say `XAI_API_KEY=set`. They must not contain the key.
