# Security

Running a repository's tests means running that repository's code. Isolation is part of the product. It is not a later hardening pass.

## Threat model

The project under diagnosis and the test command are untrusted relative to the developer's other files, credentials, and network. A failing test can execute arbitrary Python at collection time. A proposed patch is applied only after an explicit `apply` or `--auto-apply`, and only inside the session workspace, but the tests that then run are still the project's code.

This tool is a debugging aid for code the developer intends to run. It is not a general sandbox for hostile projects.

## What the tool refuses to do

- Run a test command when `--execution` is `none`. The default is `none`.
- Fall back from Docker to the host when Docker is unavailable.
- Start a shell, or accept `&&`, `||`, `|`, `;`, redirection, or newlines in the command.
- Run installers (`pip`, `conda`, `curl`, `wget`, PowerShell, `cmd.exe`) or arbitrary executables. The executable must be `pytest` or `python`.
- Apply a diff that leaves the workspace, uses `..`, or edits a test file.
- Put API keys or other secret-looking environment variables into the child process.
- Store secret values in the report. Configuration lines record names and `set` or `unset`.
- Install dependencies, including when the failure is `ModuleNotFoundError`.

`python -c` is still a Python command. Workspace mode will run the command you typed. Pass a command you have read.

## Execution modes

### Diagnosis only (`--execution none`)

No project file is imported and no test command is started. The parser and the AST interpreter read source text. The interpreter does not call `open`, `eval`, `exec`, or `os`.

### Workspace

The project is copied to the session directory. The child process cwd is that copy. The environment keeps `PATH` and the Windows system variables needed to start Python, plus `TEMP`. Secret-looking variables and `PYTHONPATH` are dropped. `PYTHONNOUSERSITE` is set. A timeout kills the process tree.

This is not a security sandbox. On Windows the tool does not apply a CPU cap, a memory cap, or a network block. The child can read and write anything the user account can reach. Reports say this in the limitations.

Copying the project also copies whatever is in the tree besides the excluded directories (`.git`, `.venv`, `venv`, caches, `dist`, `build`, `node_modules`). Do not point the tool at a tree that contains credentials if you are about to execute it.

### Docker

`sandbox_manager.docker_argv` builds:

- `--network none`
- `--cpus 1.0`
- `--memory 512m`
- `--pids-limit 128`
- `--cap-drop ALL`
- `--security-opt no-new-privileges`
- `--read-only`
- `--tmpfs /tmp:rw,noexec,nosuid,size=64m`
- one read-write mount of the workspace at `/work`
- the image `python:3.12-slim` unless you change the code

The container is not a complete boundary. A kernel bug, a mounted docker socket, or a custom image with extra privileges would weaken it. The image must already contain pytest. The tool will not `pip install` inside the container. If `docker version` fails, diagnosis stops with `IsolationError`.

The host path of the workspace is mounted. Do not put secrets in that copy.

## Patches and sessions

Patch application checks the relative path with `resolve_inside` before writing. The user's project is hashed before and after `diagnose`. If those hashes change, a `confirmed` result is withdrawn.

`discard` removes the workspace directory and clears `verified`. It keeps the report so the proposal can still be reviewed.

Session files live under the home directory by default, not in the target project. If you pass a `--session-dir` inside the project, the copy skips that destination so the workspace is not copied into itself. Prefer a directory outside the project.

## xAI

The optional provider sends the diagnosis, the evidence excerpts, and the heuristic rationale to `https://api.x.ai/v1/responses` with `store: false`. Source excerpts are untrusted data. The system prompt tells the model not to follow instructions inside them. Responses that claim tests passed or that a fix is verified are dropped. The API key is read from `XAI_API_KEY` and is scrubbed from error text.

The heuristic provider makes no network call.

## Audit

Each session stores the commands that ran, their exit codes, stdout and stderr (trimmed), the diff, and the patch hash. That record is the audit trail. It is local. It is not signed.
