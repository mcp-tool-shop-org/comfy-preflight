# Contributing to comfy-preflight

`comfy-preflight` is a zero-runtime-dependency preflight gate for ComfyUI API-format workflow graphs. Contributions are welcome as focused pull requests against `main`.

## Prerequisites

- Python 3.11 or newer
- [`uv`](https://docs.astral.sh/uv/) for locked dependency management
- Node.js 22 or newer (for the `atlas/` repository map check and optional `site/` handbook builds)

## Development Setup

Clone the repository and sync the locked environment (including `mcp` and development tooling):

```bash
uv sync --frozen --all-extras --dev
```

## Architecture & Invariants

Before editing library code under `src/comfy_preflight/`, keep four repository invariants intact (each is enforced mechanically in `tests/`):

1. **Zero runtime dependencies (`[project].dependencies = []`):** Core checks operate on parsed JSON with the Python standard library so the standalone binary door (`@mcptoolshop/comfy-preflight`) stays self-contained. Optional integrations (`mcp>=2.0`) belong in `[project.optional-dependencies]`.
2. **No `assert` statements in library code:** `python -O` and `PYTHONOPTIMIZE=1` strip `assert` silently. Every check or validation guard in `src/comfy_preflight/` must `raise` (`PreflightHalt` or `ValueError`), enforced via AST scan in `tests/test_no_assert_in_library.py`.
3. **No skip flags:** `preflight()`, individual check functions, the CLI, and the MCP tool intentionally expose no `--skip`, `--force`, or `--warn-only` parameters.
4. **Cited or measured envelope rows only:** Check 8 (`c8_envelope.py`) advises and never raises `PreflightHalt`. Every row in `envelope.py` must carry either a verifiable vendor card URL + ISO retrieval date (`EntryKind.VENDOR`) or a retrievable experiment record + validity recipe (`EntryKind.STUDIO_MEASURED`).

## Linting, Testing & Fuzzing

Run static lint, strict warning-free tests, and the full packaging/clean-venv verification gate locally before opening a pull request:

```bash
# Static lint
uv run --frozen ruff check

# Full pytest suite (including deterministic Atheris fuzz corpus) with warnings treated as errors
uv run --frozen pytest -W error

# Full release gate: pytest across normal / -O / PYTHONOPTIMIZE=1 modes, sdist+wheel build, and clean-venv CLI smoke
uv run --frozen python verify.py

# Dependency vulnerability audit against OSV
uv export -q --frozen --all-extras --no-emit-project -o locked-reqs.txt
uv run --frozen pip-audit --strict -s osv --disable-pip -r locked-reqs.txt
rm locked-reqs.txt
```

To run continuous coverage-guided fuzzing on Linux with native [`atheris`](https://github.com/google/atheris):

```bash
python fuzz/fuzz_comfy_preflight.py -max_total_time=60
```

## Repository Map (`atlas/`)

Whenever you add, move, or remove tracked files, stage them and regenerate the committed Atlas map so CI's `atlas check` passes:

```bash
git add -A
npx --yes @dogfood-lab/atlas@1.28.0 map
npx --yes @dogfood-lab/atlas@1.28.0 check
```

## Pull Request Workflow

1. Create a feature or fix branch off `main`.
2. Add or update unit tests (including a can-fail leg for new checks or guards) and ensure `uv run --frozen ruff check`, `uv run --frozen python verify.py`, and `npx --yes @dogfood-lab/atlas@1.28.0 check` all exit `0`.
3. Open a pull request against `main` describing the problem, root cause, and verification output.
4. For security vulnerabilities, **do not** open a public issue or PR — report privately via [GitHub Security Advisories](https://github.com/mcp-tool-shop-org/comfy-preflight/security/advisories/new) per [SECURITY.md](SECURITY.md).
