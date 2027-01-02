# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.6.10] - 2027-01-02

### Added

- `cachonomics watch PATH...`: live mode - polls transcript files and prints
  one line per NEW cache break as it happens, so habits can be fixed
  mid-session (`--once` for cron/CI, `--interval` for the scan period). The
  first scan seeds silently (pre-existing breaks are not alert noise);
  per-file mtime/size parsing keeps idle watches cheap; corrupt files warn
  once per signature; missing paths are retried each scan.
- "Savings opportunity" tip: the measured waste, its share of the estimated
  spend, and the single cause worth fixing first - every number comes from
  the report itself, nothing is projected.
- "Plan headroom" tip for flat-rate users: compaction count and the longest
  prompt observed, with the honest framing that message-capped plans are not
  stretched by cache savings - the levers there are session length and
  prefix stability.
- `cachonomics report -o/--output FILE` writes the report to a file instead
  of stdout, in whichever format is selected (`--json`, `--markdown`,
  `--github` or text). A saved text report is always plain: ANSI colors are
  never written to a file, even when stdout is an interactive terminal.
  Unwritable paths fail with a clean per-run error (exit 1), and the CI
  gates still apply.

### Fixed

- The CSV adapter no longer crashes the whole run on structurally broken
  files. `csv.Error` (raised for a field above the csv module's 131072-char
  limit) is neither `OSError` nor `ValueError`, so it escaped the CLI's
  per-file error handling with a traceback; `parse_file` now converts it to
  a `ValueError` and `matches` treats an unreadable header as "not my file".
  Files are also opened with `errors="replace"` like the other adapters, so
  undecodable bytes degrade to replacement characters instead of aborting
  the report.

## [0.6.9] - 2027-01-02

### Changed

- Parse hot paths now construct `Request` directly instead of going through
  `dataclasses.replace` (the Claude dedupe, chain-resolution and grouping
  paths, and the Gemini streaming-dedupe path). `dataclasses.replace` was
  the single biggest parse-stage hotspot on large transcripts (~12us per
  call, 200k calls on a 100k-record file); direct construction plus
  skipping no-op copies cut parse time on the 100k fixture from ~7358 ms
  to ~5683-6482 ms (total ~8451 -> ~6672-7711 ms) with 2.6M fewer
  profiled calls. Behaviour is identical - same field values, frozen
  dataclasses.

### Added

- Codex adapter robustness tests: the detection contract (extension
  rejection, blank-line skipping, the 20-line peek limit, unreadable
  paths, `.zst` gating on zstandard availability), non-dict payload
  skipping, graceful degradation when `zstandard` is missing (helpful
  error instead of a crash), and a zstd tail-flush edge case (records
  without a trailing newline). Adapter coverage 87% -> 97%.

## [0.6.8] - 2027-01-02

### Changed

- Memoised `Pricing.price_for`: the price-table substring scan now runs once
  per distinct model instead of once per request. Transcripts reuse a
  handful of models, so `build_report` on a 100k-request transcript drops
  from ~1506 ms to ~791 ms and repeated-model lookups are ~15x faster.
  `Pricing` state is fixed at construction, so the per-model cache cannot
  go stale.

### Fixed

- The `pricing.py` module-docstring override example showed a stale sonnet
  price triple; it now matches `examples/pricing.json` and the README
  (sonnet-5 at 2 / 10 / 0.2 / 2.5 / 4).

### Added

- Robustness regression tests for the untrusted-input paths: the cline,
  codex and opencode adapters, and the cli argument/default-path handling.
  Malformed records, hostile token values (bool, float, non-finite,
  negative), invalid timestamps and bad CLI arguments are locked in.

## [0.6.7] - 2027-01-01

### Fixed

- Gemini 3.8 Flash and 3.6 Flash prices updated to the doubled standard
  rates that took effect today: $1.50/$7.50 with $0.15 cache reads (were
  the introductory $0.75/$3.75/$0.075, which ran through 2026-12-31).
  Leaving the old rates in the table would understate cost by 2x for every
  3.8/3.6 Flash request. Unchanged per Google's page: 3.5-flash-lite,
  3.1-flash-lite and the gemini-4 models show no 2027-01-01 change; the
  next scheduled change (Gemini 4 cache writes at 1.25x input) is noted in
  the table comment for 2027-01-12.

## [0.6.6] - 2027-01-01

### Added

- OpenAI price table: 26 entries from the official pricing page
  (developers.openai.com/api/docs/pricing.md, snapshot 2027-01-01, standard
  tier, short-context rates) - the gpt-6.x family (astra/sol/terra/luna),
  gpt-5.6/5.5/5.4 lines with mini/nano/pro variants, `gpt-5.3-codex`,
  gpt-5.2 (pro), gpt-5.1, gpt-4.1 (mini), gpt-4o (mini) and
  `gpt-5-search-api`. OpenAI bills cache writes per retention: the 30-minute
  write rate maps to `cache_write_5m`, the 12-hour rate to
  `cache_write_1h`. Long-context rates (>272K), the Batch/Flex/Priority
  tiers, audio and embedding prices are not modeled; models whose published
  table lists no cache prices price cache reads/writes at $0.

## [0.6.5] - 2027-01-01

### Added

- Price entries for `subq-savant-1.5` ($0.10/$0.50 with $0.01 cache reads -
  the SubQ release post lists exactly those rates and the OpenCode Zen base
  rates agree) and the Moonshot Kimi flat pay-as-you-go rates from the
  platform.kimi.ai pricing docs: `kimi-k3.1-pro` ($2/$10 with $0.20 cache
  reads) plus a dedicated `kimi-k3.1-pro-highspeed` entry ($4/$20) so the
  longest fragment wins instead of matching the pro rates. No cache-write
  charge is published for either family, so writes price $0. Resellers route
  cheaper than the direct API rates documented here; override with
  `--pricing`.

## [0.6.4] - 2026-12-31

### Added

- Price entries for `gemini-4-carbon` ($4/$20 with $0.20 cache reads) and
  `gemini-4-neon` ($3/$15 with $0.15 reads) - input/output from the official
  aistudio.google.com choosing-a-model table, cache reads at the Gemini 4
  family's 0.05x implicit-caching rate as listed by cloud.google.com
  model-garden pricing and independent trackers - and `deepseek-v4-pro` at
  DeepSeek direct-API off-peak rates ($0.66/$1.98, $0.022 cache hits; peak
  hours bill 2x, same convention as `deepseek-flash`). Gemini 4 cache writes
  start billing 1.25x input on 2027-01-12 per the official notice; until
  then they price $0 like the rest of the implicit-caching family.

### Fixed

- `cachonomics report --help` now lists Gemini among the stdin-detected
  transcript formats. The help text still said "Claude or Codex" although
  Gemini CLI JSONL has been detected from stdin since 0.4.0; a test now pins
  the help text to every format `parse_stdin` dispatches to.

## [0.6.3] - 2026-12-31

### Added

- Price entries for the models that dominate real OpenCode histories
  (snapshot 2026-12-31): `subq-savant-1.4` at the OpenCode Zen published
  $0.10/$0.50 with $0.01 cache reads, `deepseek-v4.1-flash` and
  `deepseek-flash` at DeepSeek direct-API off-peak rates ($0.15/$0.60 with
  $0.003 cache hits; peak hours bill 2x), and `glm-5.3-flash` at the
  OpenRouter listed routing price ($0.075/$0.25/$0.015). The officially free
  variants `subq-savant-1.4-free` and `deepseek-v4.1-flash-free` price at $0
  because that is their published price. Also added the Gemini family models
  `gemini-helium` and `gemini-4-hydrogen` ($1.50/$7.50/$0.075) and
  `gemini-3.1-flash-lite` ($0.25/$1.50/$0.025) from the Google AI Studio
  pricing page. NVIDIA NIM models stay deliberately unpriced until a
  verified per-token price exists for their hosting path; unverified models
  keep reporting unknown price instead of guessing.

## [0.6.2] - 2026-12-31

### Added

- Gemini 3 generation price table, snapshot of
  https://aistudio.google.com/docs/pricing (paid standard tier, 2026-12-30):
  `gemini-3.8-flash` and `gemini-3.6-flash` at $0.75/$3.75, `gemini-3.5-flash-lite`
  at $0.30/$2.50, `gemini-3.1-pro` and `gemini-3-pro` at $2/$12, and
  `gemini-3-flash` at $0.50/$3, each with its published cache-read rate. Gemini
  implicit caching bills no write cost, so cache writes price at $0. Long-context
  (>200k prompt) tiers and explicit-cache storage are not modeled; cover them with
  `--pricing`. Gemini CLI transcripts now price instead of reporting unknown
  price. Note: the 3.8/3.6 Flash rates rise on 2027-01-01 ($1.50/$7.50/$0.15);
  refresh the table after that date.

## [0.6.1] - 2026-12-30

### Changed

- Pricing table refreshed to the 2026-12-30 snapshot of
  https://docs.claude.com/en/docs/about-claude/pricing: Opus 4.5-4.8 and Opus 5
  are priced at $5/$25 with $0.50 cache reads, the Opus 5.5 family at $4/$20
  with $0.20 reads, and the Sonnet 5/5.5 family at $2/$10. Older generations
  keep their previous prices as fallbacks, so historical transcripts stay
  priced. Before this fix, substring matching sent current-generation model
  strings to the stale Opus-4/Sonnet-4 entries and overestimated cost.
- `--pricing` overrides are now consulted before built-in entries, so an
  override of e.g. `sonnet` also covers `claude-sonnet-5-...` transcripts
  instead of losing to the more specific built-in `sonnet-5` entry. Within
  each group the longest fragment still wins.

## [0.6.0] - 2026-12-30

### Added

- Gemini CLI adapter: legacy whole-file `session-*.json` ConversationRecord
  sessions - the format older Gemini CLI versions wrote, and which current
  versions migrate to `.jsonl` on resume - are detected and parsed with the
  same token mapping. Directory scans discover them under their `session-`
  name, and a legacy recording and its migrated `.jsonl` twin are de-duplicated
  by message id instead of double counting.

- `docs/case-study.md`: anonymized aggregate case study measured with
  cachonomics 0.5.0 on the maintainer's own Claude Code / OpenCode / Gemini
  CLI history (0% vs 95% cache hits, 1,135 hidden breaks, unpriced models),
  linked from the docs index and README.

## [0.5.0] - 2026-12-29

### Added

- Cline / Roo Code adapter (`src/cachonomics/sources/cline.py`, issue #12):
  reads `ui_messages.json` task files from the VS Code extension global storage
  (`.../<extension-id>/tasks/<taskId>/`) or `~/.cline/data/tasks`. Each
  `say: "api_req_started"` entry becomes one request from its JSON payload
  (`tokensIn`, `tokensOut`, `cacheWrites`, `cacheReads`). The token mapping is
  picked from the task path: Cline writes disjoint buckets, Roo Code writes
  `tokensIn` as the cache-inclusive total (subtracted here). Model comes from
  `modelInfo.modelId`.

## [0.4.0] - 2026-12-29

### Added

- Gemini CLI adapter (`src/cachonomics/sources/gemini.py`): reads
  `~/.gemini/tmp/<hash>/chats/session-*.jsonl` session files. Per-request
  usage maps the Gemini API `usageMetadata` counters onto the model: cached
  tokens are subtracted from the (cached-inclusive) prompt, `tool` tokens count
  as uncached input, `thoughts` count as output; streaming updates of the same
  record id are de-duplicated. Registered ahead of the Claude adapter, which
  would otherwise claim Gemini files (both are `.jsonl` and both carry
  `sessionId`). Stdin detection recognizes Gemini metadata/gemini-token records.

## [0.3.2] - 2026-12-29

### Added

- `Action smoke` workflow: runs the local composite GitHub Action on the
  synthetic fixture with `annotations: true` on every pull request and push to
  `main`, then asserts the `--github` annotation lines and the Markdown report
  the action depends on.
- `Release` workflow: the PyPI publish job accepts the `PYPI_API_TOKEN`
  secret (falling back to trusted publishing when it is unset) and skips the
  upload when the tag's version is already on PyPI, so re-running a tag
  workflow never fails on an existing release.

## [0.3.1] - 2026-12-29

### Added

- GitHub Action input `annotations: true`: after writing the Markdown report
  to the job summary, the action also runs `cachonomics report --github`, so
  cache breaks show up as inline `::warning::` annotations plus a `::notice::`
  summary.

### Fixed

- GitHub Action: `path`, `args` and `annotations` are passed to the shell
  through environment variables instead of `${{ ... }}` interpolation, so
  shell metacharacters in a path can no longer break out of the command.

## [0.3.0] - 2026-12-29

### Added

- `--github` output mode: emits GitHub Actions workflow commands - one
  `::notice::` summary plus a `::warning::` per cache break (up to `--top`) -
  so breaks are annotated inline in the Actions log and on the pull request.
- OpenCode adapter: reads the local SQLite store (`opencode.db`, e.g. under
  `~/.local/share/opencode`) and parses `assistant` and `compaction` messages
  for per-request token usage. `tokens.input` is the uncached prompt, reasoning
  tokens are added to output (they are billed at the output rate), sessions with
  a `parent_id` become their own subagent stream, and message ids are kept so
  database copies merge instead of double counting. Directory scans now also
  pick up `*.db` files; the database is opened read-only.

### Fixed

- `--github` annotations sanitize transcript-derived values (session id, tool
  name) before percent-encoding: escape sequences, control characters, bidi
  overrides and zero-width characters are stripped and line breaks collapsed,
  so a crafted transcript cannot pollute logs, spoof text, or inject extra
  workflow commands.

## [0.2.0] - 2026-12-27

### Added

- Codex CLI rollout adapter (plain `.jsonl`, and `.jsonl.zst` with the optional
  `zstandard` extra): reads `token_count` events for usage and `turn_context`
  for the model name.
- `--fail-over-budget USD` CI gate: exits 1 when the estimated cost exceeds the
  budget.
- `--fail-over-waste USD` CI gate: exits 1 when the estimated cost wasted on
  cache breaks exceeds the limit.
- `--quiet` for text output: prints only the totals summary, without the
  sessions, cache-breaks and tips tables (`--json` and `--markdown` are
  unchanged).
- More CSV aliases for cache-read tokens: `cache_read_tokens`,
  `prompt_cache_hit_tokens` and `cached_input_tokens`.
- Terminal width awareness: the text report adapts to the terminal width
  (`$COLUMNS`/tty, default 80). Narrow terminals stack the tokens/cost blocks,
  tighten the session id column, cap or drop the sparkline, and trim the break
  table (compact dates, no "after" column) instead of wrapping mid-table.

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
- `mypy --strict` passes with the optional `zstandard` extra installed: the
  Codex adapter's import ignore now covers both the installed and missing
  environments, so contributors following the README do not hit a false
  `unused-ignore` error.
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
