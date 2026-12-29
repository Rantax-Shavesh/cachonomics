# Show HN

**Submit at:** https://news.ycombinator.com/submit
**URL:** https://github.com/Rantax-Shavesh/cachonomics
**Title (66 chars):**

```
Show HN: Cachonomics - find what your prompt-cache misses cost you
```

**Text (or first comment right after submitting):**

```
Hi HN - I built cachonomics, a small CLI that reads coding-agent session
transcripts and reconstructs what the prompt cache did on every request.

Agents re-send the whole conversation on every turn, and prompt caching is
what keeps that affordable: a cached prefix is re-read at a fraction of the
input price. But caches expire after a few idle minutes, and anything that
changes the prompt prefix - new tool output, an edited instruction file, a
model switch - invalidates them. When that happens, the entire context is
re-billed as fresh input or as a cache write, which costs more than input.
One bad break in a long session can cost more than the rest of the day.

cachonomics parses Claude Code JSONL transcripts, Codex CLI rollouts,
OpenCode's local SQLite store, or a CSV. It splits them into real conversation
chains (subagents and rewinds included) and reports each cache break with its
cause (expired / invalidated / compacted), the tokens lost, the extra dollars
paid, and the last tool call before it - so patterns like "Bash (115)" jump
out.

It also gates: --fail-over-waste / --fail-over-budget exit non-zero when cache
waste or spend crosses a threshold, so a prompt-cache regression fails CI like
a broken test. There is a GitHub Action, a pre-commit hook, and --github mode
for inline Actions annotations.

Zero dependencies, offline, MIT. Try it on your own transcripts:

    pipx install cachonomics   # or: uvx cachonomics report
    cachonomics report

Run against my own sessions it found real spend with prompt caching
completely disabled - 0% cache hit - which was worth knowing on its own.

Other transcript formats are on the roadmap. Feedback welcome - especially
which agent formats you want supported next.
```

**Timing:** weekday mornings US Eastern (currently ~10:15 ET) are good.
Stay around for 2-3 hours to answer comments - on HN that matters more than
the post itself.
