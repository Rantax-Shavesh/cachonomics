# Contributing to cachonomics

Thanks for helping out! This project is small on purpose: pure Python standard
library, no runtime dependencies, no build step.

## Development setup

```console
git clone https://github.com/your-org/cachonomics
cd cachonomics
python -m pip install -e .
python -m unittest discover -s tests
python -m mypy src tests          # optional, needs: pip install mypy
```

Python 3.10+ is supported; CI runs 3.10 through 3.13 on Linux and Windows.

## Ground rules

- **Zero runtime dependencies.** Anything beyond the standard library needs a
  very good reason.
- **Types everywhere.** The code passes `mypy --strict`; new code must too.
- **Tests pin the numbers.** Break-detection math is easy to get subtly wrong -
  add a case to `tests/test_analyze.py` with exact expected values.
- **Keep output honest.** Never invent a cause or a price the data does not
  support; report `?` instead.

## Adding a source adapter

1. Create `src/cachonomics/sources/your_source.py` with three things:
   `NAME`, a `matches(path: Path) -> bool` heuristic, and
   `parse_file(path: Path) -> list[Session]`.
2. Map the file's records onto `Request`/`Usage` from `cachonomics.model` -
   one `Session` per independent prompt chain (split subagent streams!).
3. Register it in `_ADAPTERS` inside `src/cachonomics/sources/__init__.py`,
   after more specific adapters.
4. Add a small fixture under `tests/fixtures/` and a test file mirroring
   `tests/test_claude.py`. Fixtures must be synthetic - never commit real
   transcripts or personal data.

## Pull requests

- One logical change per PR, with a test that would fail without it.
- Describe *why* in the PR body, and paste the relevant `cachonomics report`
  output if the change affects the numbers.
- Update `CHANGELOG.md` under `## [Unreleased]`.
- Commits: short imperative subject lines (`detect breaks after compaction`).

## Good first issues

- A `--quiet` mode that prints only the totals line.
- More CSV aliases (`cache_read_tokens`, `prompt_cache_hit_tokens`, ...).
- An OpenCode source adapter (its local store may expose usage in newer versions).
- Terminal width awareness for very small terminals.
