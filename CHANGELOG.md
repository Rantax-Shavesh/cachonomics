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
- `--fail-over-waste USD` CI gate: exits 1 when the estimated cost wasted on
  cache breaks exceeds the limit.

### Fixed

- Pricing override files are validated: `null`, booleans, `NaN`/`Infinity` and
  non-numeric strings raise a `ValueError` naming the file and field instead of
  crashing with `TypeError` or poisoning the cost math, and negative prices are
  rejected.
- `--fail-over-budget`, `--fail-over-waste` and `--ttl` reject `nan`/`inf`
  instead of silently accepting them as gate thresholds.
- Absurd token counts are clamped to `0..10**12` before cost math, so a
  corrupted or hostile transcript can no longer overflow `pricing.cost`.
- Duplicate-session merging keys on the source adapter as well, and requests
  without a message id are matched by a timestamp+usage fingerprint - copied
  Codex rollouts or CSV exports no longer double count.
- stdout/stderr are reconfigured with `errors="replace"` at CLI startup, so
  non-ASCII report text cannot crash on a legacy Windows code page.
- A 1-hour cache write now carries forward along the chain: a request that
  merely reads the 1h cache no longer resets later gaps to the 5-minute TTL and
  misclassifies them as expired. The carry-forward is bounded to the 1-hour
  window after the write; once it closes, later gaps fall back to the
  5-minute TTL instead of staying 1-hour forever.
- GitHub Action: the path input is quoted, and the step tolerates exit code 1
  (no data, input error or gate) while still failing on exit code 2. The
  `args` input is documented as word-split and author-controlled only.
- Pricing override files containing integer literals larger than a float
  (e.g. a 400-digit number) raise a naming-the-field `ValueError` instead of
  an uncaught `OverflowError`; error messages truncate absurd values.
- `--fail-over-waste` prints the same "(priced requests only)" caveat as
  `--fail-over-budget` when some requests used unpriced models.
- Duplicate detection also matches on the model name, so the same timestamp
  and token counts from two different models are not merged.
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
- `--since` semantics are documented (drops untimestamped requests, filters
  before break detection); the README covers both CI gates and notes that the
  pre-commit hook reports without gating by default.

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
