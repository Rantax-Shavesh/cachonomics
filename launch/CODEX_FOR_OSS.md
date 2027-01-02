# Codex for Open Source — application kit (2027-01-02)

Form: https://openai.com/form/codex-for-oss/
Terms: https://developers.openai.com/codex/codex-for-oss-terms
Program page: https://developers.openai.com/community/codex-for-oss

## What selection gives
- 6 months ChatGPT Pro with Codex
- API credits (Codex Open Source Fund) for PR review / maintainer automation / release workflows
- Conditional Codex Security access (case by case)
- Rolling review; selected applicants notified by email. No published thresholds.

## Form answers (prepared)
- Name: Shavesh Kumar
- Email: **(USER REQUIRED — must be the email tied to your ChatGPT account)**
- GitHub profile: https://github.com/Rantax-Shavesh (public, created 2023-11-25, 3+ years)
- Repository: https://github.com/Rantax-Shavesh/cachonomics (public, MIT)
- Role: **Primary maintainer** (sole maintainer, 155 commits, all releases/tags)
- Why you qualify (draft, honest — every number verified 2027-01-02):

  I maintain cachonomics, an MIT-licensed, zero-dependency CLI that does
  prompt-cache forensics for coding-agent transcripts: it shows developers
  exactly where cache breaks re-bill their context, what that cost, and
  gates CI on cache-waste budgets. It is the only open tool covering all
  five major agent ecosystems (Claude Code, OpenAI Codex, Gemini CLI,
  Cline/Roo Code, OpenCode) and ships a GitHub Action with inline
  annotations.

  The project is ten days old, so adoption signals are small but genuinely
  accelerating: PyPI downloads went 581 -> 1,389 per month across four
  days (1,268 in the last week alone), with 13 releases in that window,
  259 tests on a Python 3.10-3.13 CI matrix (Ubuntu + Windows), and an
  OpenSSF criticality score trending up. Its ecosystem role is meta: it
  audits agent transcripts — including Codex rollouts — and its CI gates
  protect other teams' token budgets.

  I maintain upstream actively and honestly: 2 external PRs merged
  (strands-agents/harness-sdk #7630, a Swarm context-leak fix; osdp #440),
  13 open PRs across 5 repos (including a metrics-cardinality fix filed
  against strands-agents/harness-sdk #7661 with an end-to-end regression
  test), and same-day provider pricing corrections (the Gemini Flash rate
  doubling applied the day it took effect, 0.6.7).

- Intended API-credit use (draft):

  Issue triage, PR review, release notes and regression-test generation
  for the maintainer workflows this program describes: transcript-format
  regressions from five agent CLIs, pricing-table verification runs, and
  the release pipeline (build, attach, verify, announce).

## Verification notes
- Benefits are personal, non-transferable, no cash value; OpenAI may ask
  for identity/repo-control verification — keep the repo public (it is).
- No conflict with the pending Claude for OSS application (different
  companies; neither terms set has exclusivity; do NOT resubmit Claude).
- Related but separate: Codex Open Source Fund (project-level, up to
  $25k credits, https://openai.com/form/codex-open-source-fund/) — optional
  second application later; the maintainer program is the better first fit.