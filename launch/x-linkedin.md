# X / LinkedIn

## X (post with a screenshot of the terminal report)

```
Prompt caching is the difference between a $5 agent session and a $50 one -
but nothing tells you when it breaks.

So I built cachonomics: it reads Claude Code, Codex and OpenCode sessions and
reports every cache break with cause, tokens lost, dollars wasted and the tool
call that caused it. CI gates (--fail-over-waste / --fail-over-budget) fail
the build when it gets worse.

pipx install cachonomics
https://github.com/Rantax-Shavesh/cachonomics
```

## LinkedIn

```
Agents re-send their entire conversation on every request. Prompt caching
makes that affordable - until the cache breaks, and the whole context gets
re-billed.

I built cachonomics, a small open-source CLI that forensics coding-agent
transcripts (Claude Code, Codex, OpenCode, CSV): every cache break gets a
cause (TTL expiry, mid-session invalidation, compaction), a price tag, and the
tool call that preceded it. It ships CI gates (--fail-over-waste /
--fail-over-budget), a GitHub Action, pre-commit hook and --github annotations
so a cache regression fails the build. It already found real spend on my own
machine with caching completely disabled.

Zero dependencies, works offline, MIT licensed:
https://github.com/Rantax-Shavesh/cachonomics

pipx install cachonomics
```
