# cachonomics

[![CI](https://github.com/Rantax-Shavesh/cachonomics/actions/workflows/ci.yml/badge.svg)](https://github.com/Rantax-Shavesh/cachonomics/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/cachonomics.svg)](https://pypi.org/project/cachonomics/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org)

**Prompt-cache forensics for coding-agent sessions.** Find the cache breaks that quietly re-bill your context, see what they cost, and fix the habits behind them.

Zero dependencies. Runs offline on the transcripts already on your disk.

![cachonomics terminal report](launch/demo/terminal-report.png)

```console
$ cachonomics report
cachonomics 0.6.10 · 2 session(s) · 6 request(s)

tokens             cost
  prompt        115.8k     total     $0.285
  cache read     44.1k     breaks    $0.118 wasted
  cache write    67.5k     avg/req   $0.047
  output          1.3k
  cache hit        38%

sessions
  id             reqs  hit  cost    breaks  cache reuse
  s1             5     40%  $0.278  2       ▁█▁█▁
  s1 (subagent)  1     0%   $0.007  0       ▁

cache breaks  (top 2)
  when              session  gap   lost   extra  cause        after
  2026-01-01 10:13  s1       60s  22.0k  $0.059  invalidated  Read
  2026-01-01 10:12  s1       12m  21.6k  $0.058  expired      Edit

tips
  - 1 cache break(s) followed an idle gap longer than the TTL. Batch prompts together, or enable the 1-hour cache for long-running sessions.
  - 1 break(s) happened mid-activity, where something changed the prompt prefix (new tool output, file edits, model switch). Most frequent tool before a break: Read (1).
```

Read the write-up: **[Your prompt cache is leaking money](https://rantax-shavesh.github.io/cachonomics/)** - and the deep-dive guide, **[How prompt caching actually bills you](https://rantax-shavesh.github.io/cachonomics/guide.html)**, plus the real-transcript **[case study](https://rantax-shavesh.github.io/cachonomics/case-study.html)**.

## Real results, real transcripts

No synthetic benchmarks - these are measurements of actual transcripts on
disk (full methodology and history in the [case study](https://rantax-shavesh.github.io/cachonomics/case-study.html)):

| Transcript | Requests | Cache hit | Est. cost | Est. waste |
| --- | --- | --- | --- | --- |
| Claude Code (3 sessions) | 187 | **0%** | $14.78 | - |
| OpenCode (759 sessions) | 41,257 | **93%** | $11.34 | **$1.96** |
| Gemini CLI | 3 | 54% | $0.007 | - |

- **0% is a finding, not a bug**: the Claude Code transcripts had caching
  effectively disabled - every request re-billed as fresh input. cachonomics
  detects it and names it the single biggest saving available.
- **93% still leaks**: the OpenCode history re-billed an estimated $1.96 of
  prefix through cache breaks - attributable per request and gateable in CI
  with `--fail-over-waste`.
- **The tool caught its own bug**: an early version over-estimated the Claude
  transcript at $44.33; the 0.6.1 pricing fix corrected it to $14.78. The
  case study documents the whole arc, including what changed and why.

Run `cachonomics report` - it reads the transcripts already on your disk and
gives you your own numbers in about thirty seconds.

## Install

```console
pipx install cachonomics      # recommended
# or
brew install Rantax-Shavesh/tap/cachonomics   # macOS and Linux (Homebrew)
# or
uvx cachonomics report
# or, from a checkout
python -m pip install -e .
```

Requires Python 3.10+ (the Homebrew formula carries its own). Then run it - it auto-detects `~/.claude/projects`:

```console
cachonomics report
```

## Why

Agents re-send their whole conversation on every request. Providers make that affordable with **prompt caching**: a cached prefix is re-read at a fraction of the input price. But caches are fragile:

- they expire after a few minutes of idle time (5 minutes by default, 1 hour with the longer TTL),
- any change to the prompt prefix - new tool output, an edited instruction file, a model switch - invalidates them,
- and when they break, your entire context is re-billed as fresh input or as a cache write, which costs *more* than input.

A single break in a long session can cost more than everything else you did that day. `cachonomics` reads your session transcripts, reconstructs each request's cache behavior, and tells you exactly where the money went.

## What it finds

- **Cache breaks**, request by request: when the prompt was previously cached but got re-processed anyway.
- **A cause for each break**: `expired` (idle past the TTL), `invalidated` (something changed mid-activity), `compacted` (context was compacted), or `unknown` (no timestamps).
- **The damage**: tokens lost and the extra dollars paid, using a configurable price table.
- **The culprit, when there is one**: the last tool call before the break, so `Bash (115)` patterns jump out.
- **Advice** derived from those patterns - including detecting transcripts where prompt caching is disabled entirely.

## Usage

```console
# auto-detects ~/.claude/projects
cachonomics report

# totals only, without the sessions, breaks and tips tables
cachonomics report --quiet

# a specific project directory, file, or several
cachonomics report ~/.claude/projects/your-repo path/to/other/transcript.jsonl

# read Claude Code JSONL from stdin
cat transcript.jsonl | cachonomics report -

# shareable formats
cachonomics report --markdown > report.md
cachonomics report --json | jq .totals

# save to a file instead of stdout (any format; text files stay plain,
# never ANSI-colored — handy for CI artifacts and sharing)
cachonomics report --markdown -o report.md
cachonomics report -o report.txt

# GitHub Actions: one warning annotation per cache break + a summary notice
cachonomics report --github

# filter and tune
cachonomics report --since 2026-12-01 --session 2e6d
cachonomics report --ttl 3600 --min-break-tokens 2048
cachonomics report --pricing examples/pricing.json

# CI gate: exit 1 when the estimated cost exceeds a budget
cachonomics report --fail-over-budget 5

# CI gate: exit 1 when cache breaks wasted more than this
cachonomics report --fail-over-waste 1

# watch live: one line per NEW cache break as it happens
cachonomics watch
```

Exit codes: `0` success, `1` no data, an input error or a failed `--fail-over-budget` / `--fail-over-waste` gate (a report still prints when some files parsed), `2` bad usage.

`--since` filters requests before break detection: requests without a timestamp are dropped, and the first request at or after the cutoff has no predecessor, so a break that straddles the boundary is not reported and later causes can change. A value without a timezone is assumed UTC, matching the timestamps in the report.

**Stdin detection:** when `PATH` is `-`, cachonomics scans the first 100 JSON records (up to 10,000 raw lines, skipping blanks and broken lines) for a Codex rollout marker (`session_meta`, `turn_context` or `event_msg`) or a Gemini CLI record (session metadata, or a `gemini` record with `tokens`). Lines without such a marker are parsed as Claude Code JSONL. If a marker appears after the peek limit, pass the file directly instead of piping it.

## Watch mode

`cachonomics watch` runs the same analysis in a polling loop over your transcript files and prints one line per **new** cache break as it happens, so a pay-as-you-go session can be fixed while it is still running instead of a week later:

```console
cachonomics watch                       # watches ~/.claude/projects every 5s
cachonomics watch ~/.claude/projects ~/.codex/sessions --interval 10
cachonomics watch --once                # single status line, for cron/CI
```

The first scan only seeds state and prints a status line - `watch: 2 session(s), 6 request(s), 2 break(s), hit 38%, waste $0.12` - because breaks that already existed were not caused during this watch. Every later scan alerts on breaks it has not seen, e.g. `[12:04:33] s1: new cache break (invalidated, gap 0s) - re-billed ~$0.06`. Missing paths are retried each scan, corrupt files warn once per signature, and idle directories cost nothing (per-file mtime/size parse cache). Ctrl-C exits 0.

## Supported sources

| Source | Format | Notes |
| --- | --- | --- |
| Claude Code | JSONL under `~/.claude/projects` | Main stream and each subagent are analyzed separately using the `parentUuid` tree - branches and rewinds never get paired with unrelated neighbours. Duplicate streamed entries are de-duplicated. |
| Codex CLI | Rollout JSONL under `~/.codex/sessions` | Token counts come from `token_count` events; cached input is subtracted from input. `.zst` rollouts need `pip install cachonomics[zstd]`. |
| Gemini CLI | Session JSONL and legacy whole-file `session-*.json` under `~/.gemini/tmp/<hash>/chats` | Per-request `tokens` mirror the Gemini API `usageMetadata`: cached is subtracted from the prompt, `tool` tokens count as uncached input, `thoughts` as output. Streaming record updates are de-duplicated; a legacy recording and its migrated `.jsonl` twin are counted once by message id. |
| Cline / Roo Code | `ui_messages.json` task files under `.../<extension-id>/tasks/<taskId>/` (or `~/.cline/data/tasks`) | Each `api_req_started` entry is one request. Cline buckets are disjoint; Roo Code writes `tokensIn` cache-inclusive (subtracted). Model from `modelInfo.modelId`. |
| CSV | One request per row | Column names are matched against common aliases - see `src/cachonomics/sources/csv_source.py`. OpenAI-style `prompt_tokens` rows are handled without double counting cached tokens. |
| OpenCode | SQLite store `opencode.db` (e.g. `~/.local/share/opencode`) | `assistant` and `compaction` messages carry per-request usage; reasoning tokens count as output. Subagent sessions (`parent_id` set) are analyzed as their own streams. The database is opened read-only - close OpenCode if its WAL has not been checkpointed. |

More adapters are welcome - they are small, see [CONTRIBUTING.md](CONTRIBUTING.md).

## How breaks are detected

The heuristics are deliberately simple and documented, because a transcript does not record *why* a cache missed:

1. Requests are compared with their real predecessor in the same stream - the `parentUuid` chain when the transcript has one, otherwise file order. A break requires that the previous request actually had cache activity (`cache_read + cache_write > 0`) - uncached conversations are not "breaks".
2. Both prompts must be at least `--min-break-tokens` (default 1024), since providers do not cache tiny prompts.
3. The current request's `cache_read` must be below 50% of the previous prompt size.
4. Cause: a gap at or beyond the TTL (300s, 3600s when the previous request wrote a 1-hour cache, or `--ttl`) is `expired`; a prompt that more than halved is `compacted`; anything else mid-activity is `invalidated`. With no timestamps at all, the cause is `unknown`.

Extra cost per break is estimated as `lost_tokens × (input_price − cache_read_price)`: the premium you paid over an ideal cache hit. Treat it as a directional estimate, not an invoice.

### Malformed numbers

Token counts are clamped to `0..10^12` in every adapter. Non-finite values (`NaN`, `Infinity`) become `0`, and integers above `10^12` are clamped to `10^12`, rather than crashing the parser; negative counts become `0`. This keeps a single corrupt line from aborting a whole report.

## Pricing

Prices are USD per million tokens. The built-in table is a dated snapshot of official pricing pages, covering Anthropic Claude, Google Gemini, OpenAI GPT, DeepSeek, Moonshot Kimi, Z.ai GLM, SubQ and OpenCode Zen models - and it gets same-day corrections for announced changes (0.6.7 carried the Gemini Flash 2027-01-01 rate doubling). Providers change prices, so check the current numbers and override them:

```json
{
  "sonnet-5": {"input": 2, "output": 10, "cache_read": 0.2, "cache_write_5m": 2.5, "cache_write_1h": 4}
}
```

The example mirrors the built-in snapshot, so copying it changes nothing; override when your contract, a provider change, or a model outside the table differs (a stale example price would silently mis-cost every matching transcript - the `sonnet` fragment still matches `claude-sonnet-5-...` strings). Unknown models are reported as tokens only (`extra: ?`), never guessed. Keys match model names as case-insensitive substrings, longest first (so `sonnet-5` beats `sonnet`); a brand-new key must define all five fields or match an existing entry.

## In CI

GitHub Action (adds the Markdown report to the job summary; set `annotations: true` to also emit inline annotations):

```yaml
jobs:
  cachonomics:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: Rantax-Shavesh/cachonomics@v0.6.10
        with:
          path: transcripts/
          # optional CI gate, passed through to `cachonomics report`
          args: --fail-over-waste 1
          # also emit one ::warning:: annotation per cache break + a summary ::notice::
          annotations: true
```

The action step tolerates exit code `1` (no data, an input error, or a gate) so the summary still lands, and fails the job on exit code `2` (bad usage). Inputs reach the script through environment variables, so shell metacharacters in a path cannot inject commands (`args` is still word-split and must come from a trusted workflow author).

Annotations via the action use `--github`: one `::warning::` workflow command per cache break (up to `--top`) plus a `::notice::` summary, so breaks appear on the pull request that produced the transcript. Transcript-derived values (session id, tool name) are sanitized and percent-encoded, so a crafted transcript cannot inject extra commands. You can also run `cachonomics report transcripts/ --github` directly if you install the CLI in a step yourself.

pre-commit:

```yaml
- repo: https://github.com/Rantax-Shavesh/cachonomics
  rev: v0.6.10
  hooks:
    - id: cachonomics
```

The hook reports - it does not gate on cost by default. Add `args: [--fail-over-waste, "1"]` (or `--fail-over-budget`) to make it fail the commit.

Bump the tag as you release new versions.

## Development

```console
python -m pip install -e .
python -m pip install mypy ruff
python -m unittest discover -s tests
python -m mypy src tests
python -m ruff check src tests
```

## Contributing

Issues and PRs are welcome - see [CONTRIBUTING.md](CONTRIBUTING.md) and the [changelog](CHANGELOG.md).

## License

[MIT](LICENSE)
