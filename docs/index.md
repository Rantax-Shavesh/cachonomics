---
title: Your prompt cache is leaking money
---

# Your prompt cache is leaking money - here's how to see it

Every coding-agent request re-sends the entire conversation. Providers make
that affordable with **prompt caching**: the unchanged prefix of your prompt
is stored server-side and re-read at a fraction of the input price - typically
a tenth.

The catch: caches are ephemeral. They expire after a few idle minutes (five by
default, one hour with the longer TTL), and they are invalidated whenever the
prompt prefix changes - a new tool result, an edited instruction file, a model
switch. When that happens, the whole context is processed again, and you pay
for it as fresh input or as a *cache write*, which costs more than plain
input.

A single break in a long session can cost more than everything else you did
that day. And until you look, it's invisible: the dashboard shows one
aggregate number.

## What a break looks like

```
request 1   ##########  21,000 prompt  -> cache write 20,000
request 2   ##########  21,600 prompt  -> cache read 21,000    (warm)
   ... 12 minutes idle ...
request 3   ##########  22,800 prompt  -> cache read 0         <- break
```

Request 3 re-processed ~21,000 tokens that had been cached. At $3/M input
versus $0.30/M cached, that break alone cost ~$0.06 - more than ten warm
requests would have.

## Seeing your own breaks

Agent transcripts already contain the numbers (`cache_read`, `cache_creation`
and `input` tokens per request), so I wrote
[cachonomics](https://github.com/Rantax-Shavesh/cachonomics) to read them.

![cachonomics terminal report](demo.png)

```console
pipx install cachonomics
cachonomics report            # auto-detects ~/.claude/projects
```

It reads Claude Code transcripts, Codex CLI rollouts, Gemini CLI session files,
Cline / Roo Code task histories, OpenCode's local SQLite store (`opencode.db`),
and CSV exports. For each session
it reconstructs the
real prompt chain (subagents, branches and rewinds are separate chains - not
one line sorted by time), then flags requests whose cache was bypassed. Each
break gets:

- a **cause**: `expired` (idle past the TTL), `invalidated` (prefix changed
  mid-activity), `compacted` (context was compacted) or `unknown`
- the **tokens lost** and the **extra dollars** paid
- the **last tool call** before it

The cause labels are evidence-based heuristics - a transcript can't prove
*why* a cache missed - but the dollar math is straightforward, and the
patterns are actionable.

Want the full picture of how the counters bill, why breaks happen, and how to
audit a session? Read the deep-dive guide:
**[How prompt caching actually bills you](guide.html)**.

And see what real transcripts said on one machine: the
**[case study](case-study.md)** (0% vs 95% cache hits, 1,135 hidden breaks,
unpriced models). Every measured number behind the project - releases,
downloads, tests, upstream PRs, application state - lives on the
**[progress dashboard](dashboard.html)**.

## Gate it in CI

The part I actually care about: cache waste is now something a build can
catch. Two flags turn the report into a gate:

```console
cachonomics report --fail-over-waste 1     # exit 1 if breaks waste more than $1
cachonomics report --fail-over-budget 5    # exit 1 if estimated cost exceeds $5
```

There is a composite GitHub Action that drops the Markdown report into the job
summary, and a pre-commit hook. For inline annotations on the pull request,
`cachonomics report --github` emits one `::warning::` workflow command per
cache break plus a `::notice::` summary, with transcript-derived values
sanitized and percent-encoded so a crafted transcript cannot inject commands.
`--markdown` and `--json` cover job summaries and your own dashboards.

## Habits that keep the cache warm

- Batch prompts: don't leave a session idle for 10 minutes between messages.
- Avoid editing context (instruction files, big pastes) mid-session; start a
  fresh session instead.
- Long-running work? Use the 1-hour cache TTL where available.
- Watch for tool-heavy loops: if every `Bash` call invalidates the prefix,
  your commands are the problem, not the model.

---

`cachonomics` is MIT licensed, zero-dependency, and runs entirely offline.
If you find something interesting in your own transcripts, I'd love to hear
about it in the [issues](https://github.com/Rantax-Shavesh/cachonomics/issues).
