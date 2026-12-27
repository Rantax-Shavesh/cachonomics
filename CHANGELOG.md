# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Codex CLI rollout adapter (plain `.jsonl`, and `.jsonl.zst` with the optional
  `zstandard` extra): reads `token_count` events for usage and `turn_context`
  for the model name.
- `--fail-over-budget USD` CI gate: exits 1 when the estimated cost exceeds the
  budget.
- Terminal width awareness: the text report adapts to the terminal width
  (`$COLUMNS`/tty, default 80). Narrow terminals stack the tokens/cost blocks,
  tighten the session id column, cap or drop the sparkline, and trim the break
  table (compact dates, no "after" column) instead of wrapping mid-table.

### Fixed

- Chain-aware analysis: subagent chains, rewinds and branches are split by their
  `parentUuid` tree instead of being merged into one stream, which fabricated
  cache breaks between unrelated requests.
- Pricing overrides: the longest matching fragment wins (`opus-4` beats `opus`),
  and a new key with missing fields is rejected instead of zero-filling them.
- Timestamps are normalized to UTC (naive values assumed UTC, epoch
  milliseconds auto-detected), so gap classification works across mixed CSVs.
- CSV adapter: OpenAI-style `prompt_tokens` no longer double counts cached
  tokens, unrelated CSVs are not claimed as transcripts, and negative values
  are clamped.
- The same session stored in several files is merged by message id.
- `--since` without a timezone is interpreted as UTC, matching the report.
- Exit code is 1 when an input path or file fails to parse, even if other data
  was analyzed.
- De-duplication keeps the occurrence with the largest usage for a repeated
  message id.
- `mypy --strict` passes with the optional `zstandard` extra installed: the
  Codex adapter's import ignore now covers both the installed and missing
  environments, so contributors following the README do not hit a false
  `unused-ignore` error.
- `--top` and `--min-break-tokens` reject negative values; stdin is decoded as
  UTF-8 on Windows; text and Markdown output polish (per-request average only
  over priced requests, unpriced row in Markdown).

### Changed

- The version is single-sourced from `cachonomics.__version__`.
- CI runs ruff in addition to the unit tests and mypy.

## [0.1.0] - 2026-12-23

### Added

- `cachonomics report` CLI: analyzes Claude Code JSONL transcripts (auto-detected
  from `~/.claude/projects`), CSV exports, or JSONL from stdin.
- Cache-break detection with cause classification (`expired`, `invalidated`,
  `compacted`, `unknown`), lost-token accounting and cost attribution.
- Subagent stream separation, duplicate-entry de-duplication, and last-tool
  attribution for each break.
- Terminal report with sparklines and optional color, `--json` and `--markdown`
  output, `--since`, `--session`, `--pricing`, `--ttl`, `--min-break-tokens`
  and `--top` filters.
- Configurable pricing table with JSON overrides.
- 51 unit tests, strict mypy typing, and a GitHub Actions CI workflow.
- GitHub Action (composite) and pre-commit hook definitions.
