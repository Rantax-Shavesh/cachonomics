# awesome-claude-code submission kit — eligible 2027-01-06

> FOR THE USER: the list (hesreallyhim/awesome-claude-code, ~57k stars) accepts
> submissions **only through its web issue form, filled by a real person** —
> "Not through `gh`, not by an agent." Nothing here can be automated; this file
> exists so the submission takes two minutes.

## Eligibility (verified 2027-01-01)

- Rule: **>= 14 days of active development since the first commit** (commits
  continuing after), **or 100 stars**. Anchor verified 2027-01-01: v0.1.0 was
  published 2026-12-23T15:13:06Z, one minute after repo creation → first
  commit ≈ 2026-12-23T15:12Z → the 14-day mark is **2027-01-06 ≈ 15:13 UTC**.
  Submit Jan 6 AFTER ~15:15 UTC (or Jan 7 to be unambiguous). Daily releases
  since (0.2.0 → 0.6.7, 11 published versions) satisfy "commits continuing".
- **Direct form URL** (the repo's only issue template):
  https://github.com/hesreallyhim/awesome-claude-code/issues/new?template=recommend-resource.yml
- Not listed, never submitted: verified 2027-01-01 — code search for
  "cachonomics" in the repo returns [] and issue search returns total=0.
- Also required: open source (MIT ✓), no signup/payment (✓), Claude-Code
  relevance (the case study and README lead with Claude Code transcripts; the
  tool also covers Codex/Gemini CLI/Cline/OpenCode — frame the description
  accordingly, see below).

## Process (from their CONTRIBUTING.md)

1. Submit via the resource-recommendation issue form (title convention
   `[Resource]: <name>`).
2. A bot validates format only (URLs reachable, no duplicate, license
   detection, description length) and comments if something fails — edit the
   issue to fix, it re-validates.
3. A maintainer reviews best-effort (delays acknowledged); `/approve` makes a
   bot open the listing PR automatically.

## Exact form answers

| Field | Value |
|---|---|
| Title | `[Resource]: cachonomics` |
| Display name | `cachonomics` |
| Category | **Tooling** ("CLI applications and executables") |
| Link | `https://github.com/Rantax-Shavesh/cachonomics` |
| Author name | `Rantax-Shavesh` (or your real name if you prefer) |
| Author link | `https://github.com/Rantax-Shavesh` |
| Description | (below — rule-compliant) |

**Description** (1–3 sentences, 10–500 chars, non-promotional, one line, no
emoji — 288 chars):

> CLI that reads local coding-agent transcripts (Claude Code, Codex, Gemini
> CLI, Cline, OpenCode) and reports prompt-cache hit rate, the reasons caches
> broke, and estimated wasted spend, with CI thresholds that fail a build on
> cache regressions.

**Checkboxes (5)**: answer honestly from the README — open source (MIT),
works with the latest Claude Code (yes, analyzed transcripts; no core Claude
Code files touched), no signup/payment, single-purpose, documented install
(`pip install cachonomics`). The bot re-validates URLs/license automatically.

## Tips that raise approval odds (their own words)

- **Participate in their Discussions** before/after submitting — "maintainers
  are much more likely to engage with users who are engaged with this
  repository as a community resource."
- A short **demo video/GIF** is called "a huge bonus" — the terminal report on
  a real transcript is the demo; the repo's case study supplies the narrative.
- Keep the description **explanatory, not marketing** (rules are enforced by
  the bot's length/quality checks).

## After approval

The bot regenerates the README/CSV and links back to the issue. Then: update
LAUNCH.md + dashboard "listed" status, and post the win from your accounts
(the PROMO pack's stats line can gain "listed on awesome-claude-code (~57k
stars)").