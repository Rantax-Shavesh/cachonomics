---
title: How prompt caching actually bills you
---

# How prompt caching actually bills you - a practical audit for coding agents

Prompt caching is the main reason a long coding-agent session is affordable at
all. It is also the part of the bill that most people misread. This guide
covers what the token counters actually mean, how a cache break turns into
extra dollars, why breaks happen in practice, and how to audit your own agent
sessions with [cachonomics](https://github.com/Rantax-Shavesh/cachonomics).

## The four counters

Most agent transcripts (Claude Code, Codex CLI, Gemini CLI, Cline, OpenCode)
record four numbers
per request:

| Counter | What it means | Typical price vs. base input |
| --- | --- | --- |
| `input` (uncached) | tokens processed fresh, not written to cache | 1x |
| `cache_write` | tokens written into the cache | 1.25x (5-minute TTL), 2x (1-hour TTL) |
| `cache_read` | tokens served from an existing cache entry | 0.1x |
| `output` | tokens generated | ~5x |

Prices change and vary by model - the multipliers above are the common
Anthropic pattern, and cachonomics ships a price table you can override with
`--pricing prices.json`. The important shape is: **a cache write costs more
than plain input, and a cache read costs about a tenth of it.**

"Prompt size" for a request is `input + cache_write + cache_read`. A healthy
long session looks like a big `cache_write` on the first request, then mostly
`cache_read` with a small uncached `input` tail for the newest message.

## What a break costs

Suppose a session's prompt is ~21,000 tokens, cached at $3/M input and
$0.30/M cached reads, with a 5-minute TTL and $3.75/M cache writes.

- **Warm request:** reads 21,000 tokens from cache -> `21,000 * $0.30/M` =
  **$0.0063**, plus the new uncached tail.
- **Break:** the cache is gone, so the same 21,000 tokens are written to the
  cache again -> `21,000 * $3.75/M` = **$0.079** (or billed as fresh input at
  $3/M = **$0.063** if nothing is written back).
- **Extra cost of the break:** roughly `21,000 * ($3.00 - $0.30)/M` =
  **$0.057** - about ten warm requests' worth of cache reads, paid once.

That is the number cachonomics reports as the break's extra cost:
`lost_tokens * (input_price - cache_read_price)`. It is a directional
estimate of the premium over an ideal cache hit, not an invoice line item.

## Why caches break in practice

A transcript records token counts, not the provider's internal reason, so
cachonomics assigns each break a cause from timing and prompt size:

- **`expired`** - the gap since the previous request is at or beyond the TTL
  (5 minutes by default; 1 hour when the previous request wrote a 1-hour
  cache, or whatever `--ttl` says). Leaving a session open over lunch and
  coming back to it is the classic case.
- **`compacted`** - the prompt shrank to less than half its previous size:
  the agent compacted the conversation and started a new cache entry.
- **`invalidated`** - the prompt grew or stayed similar mid-activity, but the
  cached prefix was not reused. Something changed early in the prompt: a new
  tool result, an edited instruction file, a changed tool list, or a model
  switch. cachonomics shows the last tool call before the break so patterns
  like "always after `Bash`" or "always after `Edit`" are visible.
- **`unknown`** - the transcript has no timestamps to compare.

Breaks are only counted when the previous request actually had cache activity
(`cache_read + cache_write > 0`) and both prompts are at least
`--min-break-tokens` (default 1024) - tiny prompts are not cached, so they are
not "breaks".

## Auditing your own sessions

```console
pipx install cachonomics
cachonomics report                 # auto-detects ~/.claude/projects
cachonomics report ~/.codex/sessions
cachonomics report ~/.local/share/opencode/opencode.db
```

Read the report top to bottom:

1. **Cache hit %** - the share of prompt tokens served from cache. Very low
   values on long sessions usually mean caching is disabled or every request
   changes the prefix.
2. **Breaks and wasted $** - where the damage is. Sort by extra cost in your
   head: one 60k-token break matters more than ten 2k ones.
3. **Sessions with repeated breaks** - a session with many `invalidated`
   breaks is usually fighting a tool loop, not the TTL.
4. **Tips** - derived from the break causes and the most frequent preceding
   tool, including a warning when caching appears to be off entirely.

Useful flags:

```console
cachonomics report --since 2026-12-01       # only recent requests
cachonomics report --session 2e6d           # one session id fragment
cachonomics report --top 20                 # list more breaks
cachonomics report --quiet                  # totals only
```

## Putting a gate on it

A report you run once changes nothing. Two gates make cache waste a build
failure instead of a surprise on the invoice:

```console
cachonomics report transcripts/ --fail-over-waste 1     # fail above $1 wasted
cachonomics report transcripts/ --fail-over-budget 5    # fail above $5 total
```

In GitHub Actions, the composite action writes the Markdown report to the job
summary; `cachonomics report --github` prints inline workflow annotations (one
`::warning::` per break plus a summary `::notice::`), with transcript-derived
values sanitized so a crafted transcript cannot inject commands. Every format
is available: terminal, `--markdown`, `--json`, `--github`.

```yaml
jobs:
  cachonomics:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: Rantax-Shavesh/cachonomics@v0.6.10
        with:
          path: transcripts/
          args: --fail-over-waste 1
          annotations: true
```

## Habits that keep the cache warm

- **Batch prompts.** Do not leave a session idle past the TTL between related
  messages.
- **Keep the prefix stable.** Editing instruction files or pasting huge
  context mid-session changes the prefix and throws the cache away; start a
  fresh session or wait until a natural boundary.
- **Use the 1-hour TTL** for long-running work when your provider offers it.
- **Watch tool-heavy loops.** If every `Bash` or `Edit` call precedes break
  rows in the report, the workflow - not the model - is the cause.
- **Do not assume subagents share the cache.** Each subagent stream is its
  own prompt chain and pays its own cache writes; cachonomics analyzes them
  separately for that reason.

## Honest limitations

- Cause labels are evidence-based heuristics; a transcript cannot prove why a
  provider's cache missed.
- Costs are estimates from public per-token prices applied to recorded token
  counts, not billing data. Override prices for your plan with `--pricing`.
- Formats differ over time and across agent versions; when a transcript has no
  usage numbers there is nothing to audit. See the
  [README](https://github.com/Rantax-Shavesh/cachonomics#supported-sources)
  for what is supported today.

---

Run it on your own transcripts. If the numbers surprise you - or look wrong -
open an [issue](https://github.com/Rantax-Shavesh/cachonomics/issues).
