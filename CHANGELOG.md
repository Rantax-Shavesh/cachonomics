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

### Fixed

- Rendered output is sanitized against crafted transcripts. Both renderers
  share a sanitizer that strips ANSI/OSC/DCS/PM/APC/SOS escape sequences, C0/C1
  control characters (tab excepted), Unicode line separators (U+2028/U+2029/NEL)
  and invisible format characters (bidi overrides, zero-width characters). The
  Markdown report additionally escapes `\`, `|`, backticks, angle brackets and
  square brackets in every transcript-derived table cell and tip, and no longer
  wraps session ids in backtick code spans, so values cannot inject HTML, links,
  extra columns or headings into the GitHub job summary; the terminal report
  cannot be driven by escape sequences.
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
