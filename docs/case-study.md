# Case study: what one machine's agent transcripts said about prompt caching

Measured 2026-12-29 with `cachonomics 0.5.0` on the maintainer's own machine
(Claude Code, OpenCode and Gemini CLI history). Aggregates only - no prompts,
no file contents, no identifiers leave the machine; the numbers below are
rounded and contain nothing private. Cost figures are cachonomics estimates
(public list prices applied to transcript token counts), not billing data.

## The three datasets

| Source | Sessions | Requests | Prompt tokens | Cache reads | Cache hit | Est. cost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Claude Code JSONL | 3 | 187 | 10,195,911 | 0 | 0% | $44.33 |
| OpenCode SQLite | 744 | 39,335 | 7,603,997,358 | 7,233,074,134 | 95.1% | not priced* |
| Gemini CLI JSONL | 1 | 3 | 34,024 | 18,239 | 53.6% | not priced* |

\* Not priced because every model in those transcripts is a non-Anthropic
model with no entry in cachonomics' price table. The tool reports "unknown
price" instead of guessing - 39,335 of 39,335 OpenCode requests are in that
state here.

## What the numbers say

**1. "Cache hit 0%" is a finding, not a bug report.** The Claude Code
transcripts record `cache_read_input_tokens: 0` and
`cache_creation_input_tokens: 0` on all 187 requests covering 10.2M input
tokens, at an estimated $44.33. Two readings are possible: caching is
effectively off, or the route that served those sessions (model `auto`)
simply does not report cache counters. Cachonomics cannot tell which from the
transcript alone - but it can tell you the waste is invisible until someone
measures it, and it can gate a build on it either way.

**2. Caching works when the prefix is stable.** The OpenCode database shows
7.23B of 7.60B prompt tokens served from cache across 39,335 requests - a
95.1% hit rate. The same tool, pointed at a less stable prefix history, would
show the opposite. The delta between datasets is the whole point of measuring
per session instead of trusting a dashboard average.

**3. Breaks still happen at 95%.** Even with a 95.1% hit rate, the OpenCode
history contains 1,135 cache breaks: compaction, tool-result churn and model
switches that silently re-bill the prefix. Aggregate hit rates hide them;
per-request attribution finds the tool call that caused each one.

## Reproduce it

```console
cachonomics report ~/.claude/projects
cachonomics report ~/.local/share/opencode/opencode.db
cachonomics report ~/.gemini/tmp
```

Add `--json` for machine-readable totals, or run it in CI with
`--fail-over-waste 1` to fail a build when cache waste crosses a threshold.

## Limitations, stated plainly

One machine, one week of history, three tools. The Claude Code sample is
three sessions; the Gemini sample is three requests. None of these numbers is
a benchmark - they are one maintainer's own transcripts, published because
the shape of the finding (invisible cache misses, high hit rates that still
leak, unpriced models) generalises even if the exact values do not.
