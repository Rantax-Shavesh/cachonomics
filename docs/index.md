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
request 1  ████████████ 21,000 prompt  -> cache write 20,000
request 2  ████████████ 21,600 prompt  -> cache read 21,000    (warm)
   ... 12 minutes idle ...
request 3  ████████████ 22,800 prompt  -> cache read 0         <- break
```

Request 3 re-processed ~21,000 tokens that had been cached. At $3/M input
versus $0.30/M cached, that break alone cost ~$0.06 - more than ten warm
requests would have.

## Seeing your own breaks

Claude Code transcripts already contain the numbers (`cache_read`,
`cache_creation` and `input` tokens per request), so I wrote
[cachonomics](https://github.com/Rantax-Shavesh/cachonomics) to read them:

```console
pipx install cachonomics
cachonomics report            # auto-detects ~/.claude/projects
```

For each session it reconstructs the real prompt chain (subagents, branches
and rewinds are separate chains - not one line sorted by time), then flags
requests whose cache was bypassed. Each break gets:

- a **cause**: `expired` (idle past the TTL), `invalidated` (prefix changed
  mid-activity), `compacted` (context was compacted) or `unknown`
- the **tokens lost** and the **extra dollars** paid
- the **last tool call** before it

The cause labels are evidence-based heuristics - a transcript can't prove
*why* a cache missed - but the dollar math is straightforward, and the
patterns are actionable.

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
