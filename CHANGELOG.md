# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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
