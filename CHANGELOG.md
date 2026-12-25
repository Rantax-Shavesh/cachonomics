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
- Claude transcripts are parsed in a single streaming pass instead of buffering
  the whole file and JSON-parsing every line twice.
- Malformed transcripts with cyclic `parentUuid` chains no longer hang, and
  token counts that are non-finite, negative or absurdly large are sanitized in
  every adapter.
- BOM-prefixed JSONL files keep their first line, and the Claude probe no longer
  claims generic JSONL that merely has a `message` object.
- Stdin dispatches between Claude and Codex JSONL instead of assuming Claude,
  and an explicitly passed `.jsonl.zst` file reports the `zstandard` install
  hint when the extra is missing.
- `.jsonl.zst` rollouts are decoded incrementally, so a multi-byte UTF-8
  character split across decompression chunks is no longer mangled.
- JSONL records with integers longer than Python's 4300-digit limit no longer
  crash stdin or file parsing (huge integers are bounded to the token clamp),
  and `NaN`/`Infinity` values in a `--pricing` override are rejected with a
  clear error instead of producing invalid JSON output.
- Byte-order marks are stripped per line in both adapters and on stdin, so a
  mid-file BOM no longer drops a line; `.jsonl.zst` rollouts are decoded line
  by line across chunk boundaries.
- Cyclic `parentUuid` chains no longer produce cyclic `prev_id` links or
  spurious cache breaks; a request whose chain has no root is marked with an
  internal `prev_id` sentinel, so all-cyclic transcripts no longer fall back to
  comparing unrelated requests in order.
- Deeply nested JSON (thousands of brackets) no longer crashes the parser with
  an uncaught `RecursionError`.
- Pricing overrides reject `400+`-digit integer literals (and `null`, booleans,
  negative and non-finite values) with a clear `ValueError` naming the file and
  field instead of crashing with `OverflowError`/`TypeError`.
- The Claude probe no longer accepts a bare `uuid` key, and files that parse
  without yielding any request are counted as skipped rather than silently
  dropped.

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
