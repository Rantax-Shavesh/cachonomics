# Reddit

## r/ClaudeAI

**Title:**

```
I built a free tool that finds where your Claude Code prompt cache breaks - and what each break costs
```

**Body:**

```
Prompt caching is the difference between a $5 session and a $50 one, but
nothing tells you when it breaks. Claude Code transcripts actually record the
cache numbers per request (cache_read / cache_creation / input tokens), so I
wrote a small CLI that reads them and reports:

- every request that re-processed context despite an existing cache
- the likely cause: TTL expiry, mid-session invalidation, or compaction
- tokens lost and the extra dollars paid
- the last tool call before the break

Example of the output on a synthetic transcript:

```
cache breaks  (top 2)
  when              session  gap   lost   extra  cause        after
  2026-01-01 10:13  s1       60s  22.0k  $0.059  invalidated  Read
  2026-01-01 10:12  s1       12m  21.6k  $0.058  expired      Edit
```

Install and run (reads ~/.claude/projects by default):

    pipx install cachonomics
    cachonomics report

It also runs in CI: --markdown for the job summary, --github for inline
annotations, --fail-over-waste / --fail-over-budget to fail the build, plus a
GitHub Action and a pre-commit hook in the repo. Codex CLI rollouts, OpenCode's
local store and CSV exports work too. Zero dependencies, everything stays
local. Screenshot of the report: launch/demo/terminal-report.png in the repo.

repo: https://github.com/Rantax-Shavesh/cachonomics

Curious what breaks you all find - the "after Bash" ones seem to be most
common for me.
```

## r/LLMDevs

**Title:**

```
Prompt-cache forensics: I wrote a CLI that attributes every cache miss in agent transcripts to a cause and a dollar amount
```

**Body:**

```
If you build agents, you know the bill is dominated by re-sent context, and
prompt caching is what makes it survivable. The problem is observability:
providers give you per-request counters, but not "this break cost you $0.06
because a tool result changed the prefix 60 seconds ago".

I wrote cachonomics to close that gap:

- parses Claude Code JSONL, Codex CLI rollouts, OpenCode's local SQLite store,
  or CSV exports
- reconstructs actual prompt chains from the parentUuid tree - parallel
  subagents, rewinds and branches are analyzed separately, they never get
  paired with each other
- flags requests whose cache was bypassed, classifies each break as
  expired / invalidated / compacted, prices the damage with a configurable
  price table, and records the last tool call before the break
- outputs text, JSON, Markdown or inline GitHub Actions annotations
  (--github), plus --fail-over-budget / --fail-over-waste CI gates

    pipx install cachonomics
    cachonomics report ~/.claude/projects --since 2026-12-01

Zero runtime dependencies, MIT.
https://github.com/Rantax-Shavesh/cachonomics

The heuristics are documented in the README - a transcript can't prove *why*
a cache missed, so treat the causes as evidence-based labels, not facts.
Happy to hear ideas for other agent formats to support next.
```
