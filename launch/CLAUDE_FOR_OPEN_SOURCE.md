# Claude for Open Source — application package

**Program page:** https://claude.com/contact-sales/claude-for-oss
**Application form:** https://claude.com/open-source-max (sign in with GitHub)
**Terms:** https://www.anthropic.com/claude-for-oss-terms (checked 2026-12-29)
**Benefit:** 6 months of Claude Ultra; rolling review; up to 10,000 recipients.

The application asks for four things: GitHub sign-in, an email address, a brief
description of how you plan to use the subscription, and a brief explanation
(no more than **500 words**) of why you qualify. Anthropic only emails
approved applicants. One application per person — duplicate submissions may be
disregarded. **The user must submit this personally via GitHub OAuth; no agent
can (or should) submit it for you.**

## 1. General requirements (Terms §2.3) — checked 2026-12-29

| Requirement | Status | Evidence |
| --- | --- | --- |
| Natural person, 18+ | Your confirmation needed | — |
| Resident of a country where Claude.ai is offered | Your confirmation needed (India is listed as supported) | — |
| GitHub account ≥ 2 years old, in good standing | PASS | `Rantax-Shavesh` created 2023-11-25 (3 years) |
| Public OSS activity in the last 90 days | PASS | commits/releases on `cachonomics` through 2026-12-29 |
| OSI-approved license on a maintained project | PASS | `cachonomics` is MIT |
| Not an Anthropic employee/contractor/agent or household member | Your confirmation needed | — |

## 2. Track assessment (Terms §2.1 / §2.2) — honest numbers

| Track | Threshold | cachonomics today | Met? |
| --- | --- | --- | --- |
| Dependent repos / packages | 500 repos or 100 packages | 0 dependent repos/packages | No |
| Monthly downloads | 200,000 across registries | ~225 PyPI downloads / 30 days (pypistats, 2026-12-29) | No (0.1%) |
| Foundation/language committer | listed committer | not applicable | No |
| Active contributors | 100 merged PRs into repos you don't own / 12 mo | 0 (GitHub search, `author:Rantax-Shavesh is:pr is:merged -user:Rantax-Shavesh`) | No |
| Community builders | 20+ unique external contributors with merged PRs / 12 mo | 1 contributor (you), 0 external PRs | No |
| Critical infrastructure | OpenSSF criticality ≥ 0.4 | 1-week-old, 1-contributor repo — far below | No |
| **Ecosystem Impact (discretionary)** | maintain a project the ecosystem depends on; explain significance | early-stage dev tooling for agent cost observability | **Apply here** |

Everything above can be re-checked with `gh api`, `pypistats`, and the repo's
`launch/ENGAGEMENT.md` log. Nothing is inflated.

**Timing note:** the form allows one honest attempt now under the discretionary
track. Applying after `v0.3.1` is live (and ideally after a few more days of
real downloads / the 2027-01-06 awesome-claude-code listing) makes the
"reach and impact" answer slightly stronger, but the numeric thresholds will
not be reachable for months regardless.

## 3. Draft answer — "How will you use the subscription?" (brief)

> I would use Claude Ultra to develop and test cachonomics against real,
> long-running coding-agent sessions: adding transcript adapters, verifying the
> cache-break heuristics and cost math on larger real-world datasets,
> expanding the test suite (currently 172 tests with strict mypy and ruff),
> writing practical guides on prompt-cache billing, and triaging user issues
> and pull requests promptly.

## 4. Draft answer — "Why do you qualify?" (≤ 500 words)

> I maintain cachonomics (https://github.com/Rantax-Shavesh/cachonomics), an
> MIT-licensed, zero-dependency Python CLI that makes prompt-cache behaviour
> observable for coding agents, and I am applying under the discretionary
> Ecosystem Impact Track.
>
> Coding agents re-send their whole conversation on every request. Prompt
> caching is what keeps that affordable, but caches break silently: they expire,
> get invalidated, or are wiped by compaction, and the entire context is billed
> again. cachonomics reads the transcripts agents already write on disk — Claude
> Code JSONL, Codex CLI rollouts, OpenCode's local SQLite store, and CSV —
> reconstructs each real prompt chain (subagents, rewinds and branches stay
> separate), and reports every cache break with its cause, tokens lost, extra
> dollars paid, and the last tool call before it.
>
> It is built for CI as much as for the terminal: a composite GitHub Action, a
> pre-commit hook, `--fail-over-budget` and `--fail-over-waste` gates that fail
> a build when cache spend or waste crosses a threshold, Markdown and JSON
> output, and `--github` for inline GitHub Actions annotations.
> Transcript-derived values are sanitized before rendering, so a crafted
> transcript cannot inject terminal escapes, Markdown or workflow commands.
>
> I released it on 2026-12-23 and shipped v0.3.1 on 2026-12-29. It is early:
> 2 stars, about 225 PyPI downloads in the last 30 days, and I am its only
> maintainer so far. I am not claiming to meet the numeric Maintainer Track
> thresholds. What the project has is a real function in the agent-tooling
> stack: as coding agents move into CI, prompt-cache behaviour becomes a
> cost-control surface. I built cachonomics because I could not find open
> tooling that attributes cache waste request by request and lets a pipeline
> gate on it. cachonomics covers
> Claude Code natively and treats prompt-cache behaviour as something teams can
> measure, explain and fail builds over.
>
> I would use Claude Ultra to keep testing cachonomics against real,
> long-running agent sessions, grow adapter and edge-case coverage, write
> practical documentation on prompt-cache billing, and respond to users faster.

Word count of the essay: **318 words** (whitespace-separated tokens, verified
2026-12-29 with a script) — under the 500-word limit.

## 5. Pre-submit checklist

- [ ] `v0.3.1` is live on GitHub Releases (and PyPI — see `RELEASING.md`).
- [ ] README demo screenshot, `--github` docs and launch copy are on `main`.
- [ ] You meet the general requirements you must confirm (18+, eligible
      residence, not Anthropic staff/household).
- [ ] Paste the planned-use answer (section 3) and the ≤ 500-word essay
      (section 4) into https://claude.com/open-source-max after signing in with
      GitHub (`Rantax-Shavesh`).
- [ ] Keep shipping visible activity (releases, issues, posts) — approval can
      take time and the repo is checked in public.
- [ ] Do **not** submit more than once; duplicates may be disregarded.
