# DRAFT — dev.to article (paste-ready; personal-story slots marked)

> FOR THE USER: every number below is from real cachonomics runs on the
> maintainer's own transcripts, dated inline (2026-12-29 baseline, 2027-01-01
> remeasurement, all with 0.6.x). The KIT rule — "every stat from a real run"
> — is satisfied; re-run `cachonomics report <paths>` before posting if you
> want fresher figures. Sections marked [YOUR STORY] are personal and should
> be yours, not mine. Alternate hook (timely while it lasts): Google doubled
> Gemini 3.8/3.6 Flash standard rates on Jan 1, 2027 — see Variant A lede.

---

**Title:** I analyzed my AI coding agent's cache spend — here's what I wasted and how cachonomics caught it

**Alt title (Variant A, Jan 1-7):** Google doubled my Gemini Flash prices overnight. Now I check exactly where my cache spend goes.

---

## The setup

I run coding agents most of the day: Claude Code, plus OpenCode sessions that
route to whatever model fits (DeepSeek, Qwen via NIM, the Gemini family).
Like everyone, I leaned on prompt caching to keep long sessions affordable —
and like everyone, I had no idea what the cache was actually doing.

The bill went up. Not dramatically, but steadily. I couldn't tell which part
of it was mine: model choice? session length? something silently breaking?

## The hypothesis

Prompt caching is supposed to mean most of your prompt costs a fraction of
full price. So the mental model was: high hit rate → cheap sessions. If that
were true and complete, costs should track work done, not calendar time.

They didn't. Which meant either the hit rate was lying, or something was
re-processing tokens I'd already paid to process — and nothing surfaced it.

## The tool

I built **cachonomics** (MIT, Python 3.10+, zero runtime dependencies) to
answer three questions from transcripts I already have on disk:

1. How much of my prompt hit cache vs. got re-processed?
2. *Why* did the cache break — expired, invalidated, or compacted?
3. What did the waste cost, in dollars?

```console
pip install cachonomics
cachonomics ~/.claude/projects          # Claude Code JSONL
cachonomics ~/.local/share/opencode/opencode.db   # OpenCode SQLite
cachonomics ~/.gemini/tmp               # Gemini CLI JSONL
```

It reads Claude Code, Codex, Gemini CLI, Cline and OpenCode transcripts
locally — nothing is uploaded, no API keys are touched. Outputs: a terminal
report, Markdown for CI summaries, inline GitHub Actions annotations
(`--github`), and JSON.

## What I found (real numbers, my own machine)

Remeasured 2027-01-01 with cachonomics 0.6.7 on my OpenCode history —
762 sessions, 41,927 requests:

```
tokens             cost
  prompt       8549.8M     total     $11.74
  cache read   7943.6M     breaks    $2.14 wasted
  cache write        0     priced    35275/41927 reqs
  output         46.4M     avg/req   $0.000
  cache hit        93%
```

Three findings that surprised me:

**1. A 93% hit rate still leaks.** The waste isn't in the misses you notice —
it's in the breaks. My history contains cache breaks that re-billed an
estimated **$2.14 of already-processed prefix** (about 18% of my total
list-price cost). Aggregate hit rate hid it completely; per-request
attribution names the cause of each break: idle gaps past the TTL
("expired"), prompt-prefix changes ("invalidated"), and context compaction
(56 breaks right after the context shrank — expected, but each one re-bills
the remaining prefix).

**2. My Claude Code sessions showed a 0% hit rate — and that was a finding,
not a bug report.** 187 requests, 10.2M prompt tokens, every one recording
zero cache counters. Either caching was effectively off on that route, or
the route simply doesn't report the counters. The tool can't tell you which
from the transcript alone — but it can tell you the waste is invisible until
someone measures it.

**3. The tool disagreed with my previous numbers — and it was right.** My
first measurement (December 29, cachonomics 0.5.0) estimated $44.33 for those
Claude Code sessions. The 0.6.1 release fixed a substring-matching bug that
sent current-generation model strings to stale price entries — the same data
now estimates **$14.78**. A cost tool that can't price its own mistakes
correctly is worse than no tool. (Same-day corrections matter: when Google
doubled Gemini 3.8/3.6 Flash rates on Jan 1, 2027, 0.6.7 shipped the new
prices the same day. Every entry in the table comes from an official pricing
page; models without a verified price report "unknown price" instead of
guessing — 6,652 of my requests are NVIDIA-NIM-hosted models that stay
unpriced on purpose.)

[YOUR STORY — what you changed after seeing this: batching prompts,
keep-alive cadence, compaction settings, model routing. Two or three
sentences, real adjustments only.]

## Wiring it into CI

The part I'd point a team lead at: the waste is gateable.

```yaml
- uses: Rantax-Shavesh/cachonomics@v0.6.7
  with:
    path: transcripts/
    args: --fail-over-waste 1
```

`--fail-over-budget USD` and `--fail-over-waste USD` make the process exit
non-zero when cache spend or waste crosses a threshold — a prompt-cache
regression now fails the build like a broken test does. The GitHub Action
also posts inline annotations on the PR showing exactly which sessions and
breaks crossed the line. A pre-commit hook runs the same gate locally.

[YOUR STORY — one sentence on whether the gate has caught anything real
yet, or honest "not yet".]

## Honest limitations

- It's v0.6.7: new, niche, one maintainer, ~1,200 downloads in the last 30
  days. Independent community tool — not affiliated with or endorsed by
  Anthropic, Google, or OpenAI.
- Every dollar figure is an **estimate**: public list prices applied to
  recorded token counts. It is not billing data, and subscription-priced
  usage isn't marginal-cost usage.
- It reads transcripts/CSV/SQLite only — no live API calls, no telemetry.
- Unknown models report "unknown price" rather than guessing, so partial
  totals under-report when your history spans unpriced hosts.

## Try it

```console
pip install cachonomics
cachonomics <your-transcript-path>
```

Point it at a week of your own sessions and look at the break causes — that
column is the one nobody else shows you. If the "why" breakdown looks wrong
or misleading to you, issue reports are genuinely the most valuable thing
you can send.

Repo: https://github.com/Rantax-Shavesh/cachonomics
Case study (full methodology + numbers above): https://rantax-shavesh.github.io/cachonomics/case-study.md

---

**Tags:** devtools, ai, opensource, llm, python
**Canonical URL:** (leave blank; dev.to assigns)
**Variant A lede swap (Jan 1-7 only):** open with "Google doubled Gemini
3.8/3.6 Flash standard rates on January 1 — $0.75→$1.50 in, $3.75→$7.50 out
per million tokens. If your agent leans on those models, your cache math
changed overnight too. Here's the tool I use to see exactly where cache
spend goes — and the day its price table shipped the correction." then the
rest as written.