# cachonomics — Launch & Distribution Kit

> Working file. All copy is post-ready. Placeholders in `[BRACKETS]` need YOUR real data.
> Repo URL is filled in: https://github.com/Rantax-Shavesh/cachonomics
> Nothing here implies Anthropic affiliation or invented traction. Post from YOUR accounts —
> never let a bot/account farm engagement. Sequence channels; don't panic-launch everywhere at once.

---

## 1) X/Twitter Thread (8 posts)

**1 — Hook**
> I was paying for the same prompt over and over without knowing it.
>
> So I built a tool to see exactly where my AI coding-agent cache spend was going — and to fail CI when it gets worse.
>
> cachonomics - prompt-cache forensics for Claude Code, Codex, Gemini CLI, Cline and OpenCode sessions. Free, MIT, zero deps.

**2 — The problem**
> If you use Claude Code or Codex, most of your prompt is (or should be) served from cache.
>
> But caches silently break — expired, invalidated, compacted — and you quietly re-pay full price for tokens you already processed.
>
> Nobody tells you which, or how much it cost.

**3 — What it is**
> cachonomics reads your agent's JSONL transcripts (or CSV) and answers three questions:
>
> • How much of my prompt hit cache vs. re-processing?
> • WHY did the cache break?
> • What did the waste cost in USD?
>
> `pip install cachonomics` — Python 3.10+, zero runtime dependencies.

**4 — Outputs**
> Four output modes:
>
> • Colorized terminal report — for you, at your desk
> • GitHub-flavored Markdown — for CI job summaries
> • `--github` — inline GitHub Actions annotations on the PR
> • JSON — for your own scripts/dashboards
>
> No telemetry. It reads local transcripts and stops.

**5 — The killer CI feature**
> The part I actually care about:
>
> `--fail-over-budget USD`
> `--fail-over-waste USD`
>
> The CLI exits non-zero when cache spend or waste crosses your threshold. A prompt-cache regression now fails the build — same way a test failure does.
>
> GitHub Action + pre-commit hook included.

**6 — What it is NOT**
> Clearing up expectations:
>
> • Not an Anthropic product — independent, community tooling
> • v0.6.6, new, niche on purpose
> • Doesn't touch your API keys or send anything anywhere
>
> It's one job: make cache efficiency visible and gateable.

**7 — Quickstart**
> 60-second start:
>
> `pip install cachonomics`
> `cachonomics ~/.claude/.../transcript.jsonl`
>
> Point it at any Claude Code or Codex session (or CSV) and get the full cache breakdown. Docs + example CI config in the repo.

**8 — CTA**
> If you run AI coding agents — especially in CI — this is for you.
>
> Repo: https://github.com/Rantax-Shavesh/cachonomics
> Issues & feature requests very welcome at this stage.
>
> Star it if cache waste annoys you as much as it annoys me.

---

## 2) LinkedIn Post

> **Your AI coding agent may be re-billing you for work you already paid for. Here's how to see it — and stop it in CI.**
>
> Prompt caching is how tools like Claude Code keep AI coding costs sane. But caches expire, get invalidated, and get compacted — and when they break, teams silently re-process tokens they'd already paid to process. The cost shows up on the invoice, never as an alert.
>
> I've been building an open-source CLI to close that visibility gap: **cachonomics** (MIT, Python, zero runtime dependencies).
>
> It analyzes Claude Code / Codex / Gemini CLI / Cline / OpenCode sessions and shows:
> • What percentage of the prompt was served from cache vs. re-processed
> • *Why* caches broke — expired, invalidated, or compacted
> • The estimated wasted USD cost
>
> The part I'd point a team lead at: it ships with CI guardrails. Flags like `--fail-over-budget` and `--fail-over-waste` make the build fail when cache efficiency regresses past a threshold — cost control treated the same way we treat test coverage. A GitHub Action and pre-commit hook are included.
>
> It outputs a terminal report, Markdown for CI summaries, inline GitHub Actions annotations (`--github`), and JSON for your own tooling. The price table covers Claude, Gemini, OpenAI and more - every entry from an official pricing page - and models without a verified price report unknown price instead of guessing. It is a new, independent community tool (v0.6.6) - not affiliated with or endorsed by Anthropic.
>
> Repo: https://github.com/Rantax-Shavesh/cachonomics
>
> #DevTools #AICoding #FinOps #DeveloperProductivity #OpenSource

---

## 3) dev.to / Blog Tutorial Outline

**Working title:** "I analyzed my AI coding-agent cache spend — here's what I wasted and how cachonomics caught it"

**Outline**
1. **The setup** — which agent(s) I use (Claude Code / Codex), what my workflow looks like, why I suddenly cared about cost.
2. **The hypothesis** — "caching should mean most of my prompt is cheap… right?" (No numbers claimed yet.)
3. **The tool** — what cachonomics is, install (`pip install cachonomics`), zero-dependency pitch, what transcript formats it reads.
4. **First run walkthrough** — screenshot of the terminal report on a real transcript; annotate: cache-hit %, re-processed %, the "why did the cache break" breakdown.
5. **What I found** — [YOUR NUMBER: e.g., X% of tokens were re-processed because of Y]. Include one *surprising* cache-break cause and what it meant in practice.
6. **Fixing the biggest leak** — what I changed in my workflow/config after seeing the report, and the before/after with real numbers.
7. **Wiring it into CI** — step-by-step: `--fail-over-budget` / `--fail-over-waste` in a GitHub Action, showing the Markdown output in a job summary, and the pre-commit hook. Include the failing-build screenshot when the gate trips.
8. **Honest limitations** - v0.6.6, niche, transcript/CSV/SQLite input only, not an Anthropic product; estimates are estimates.
9. **Wrap-up + repo link** — CTA to run it on your own transcripts and share what it finds.

**Intro (paste-ready)**

> When I started using AI coding agents seriously, one number on my bill kept bothering me: total token spend. It went up, I couldn't tell which part of it was my fault. Prompt caching was supposed to be the discount — so why didn't my costs feel discounted?
>
> Turns out caches break quietly. They expire, get invalidated, or get compacted mid-session, and when they do, you silently re-pay full price for a prompt you'd already processed. No error, no warning — just a larger invoice.
>
> So I built a small open-source tool, **cachonomics**, to make this visible: it reads my Claude Code / Codex transcripts and tells me how much of my prompt was served from cache, *why* the caches broke, and what the waste cost in USD. This post is the walkthrough — including what I found when I ran it on my own transcripts ([YOUR NUMBER]) and how I put a CI gate on it so cache regressions now fail my builds.

⚠️ Rule for the author: every stat in sections 5–6 must come from a real cachonomics run on your own transcripts. No run, no section.

---

## 4) Show HN (post when the account is eligible)

**Title:**
> Show HN: cachonomics – prompt-cache forensics for AI coding-agent transcripts, with CI cost gates

**Body:**

> cachonomics is a small MIT-licensed CLI that analyzes Claude Code / Codex / Gemini CLI / Cline transcripts, OpenCode's local SQLite store (or CSV) and answers three questions about your prompt-cache usage:
>
> 1. How much of your prompt was served from cache vs. re-processed?
> 2. Why did caches break — expired, invalidated, or compacted?
> 3. What did the cache waste cost in estimated USD?
>
> It outputs a colorized terminal report, GitHub-flavored Markdown (for CI job summaries), inline GitHub Actions annotations (`--github`), and JSON. Python 3.10+, zero runtime dependencies, no network calls.
>
> The feature I found most useful is CI gating: `--fail-over-budget USD` and `--fail-over-waste USD` make the process exit non-zero when cache spend or waste crosses a threshold, so a regression in prompt-cache efficiency fails the build like a broken test would. A GitHub Action and pre-commit hook are included.
>
> Honest context: this is v0.6.6, new and niche - a few weeks old, single maintainer. It is independent community tooling, not affiliated with or endorsed by Anthropic. The cost figures are estimates derived from public pricing applied to transcript token counts, not billing data; the price table covers Claude, Gemini, OpenAI and more, every entry from an official pricing page, and models without a verified price report unknown price instead of guessing.
>
> I'd genuinely appreciate feedback on: whether the "why caches broke" breakdown is actionable, and whether the CI threshold approach feels right for teams running agents in pipelines.
>
> Repo: https://github.com/Rantax-Shavesh/cachonomics

---

## 5) awesome-claude-code PR Description

**PR title:** `Add cachonomics – prompt-cache analysis & CI cost gates for Claude Code transcripts`

**One-line description (for the list entry):**
> cachonomics – open-source CLI that analyzes Claude Code transcripts for prompt-cache hit rate, cache-break causes, and wasted USD cost, with CI budget/waste gates.

**Justification (PR body):**

> **What it is:** cachonomics is an MIT-licensed Python CLI (3.10+, zero runtime dependencies) that reads Claude Code JSONL transcripts and reports cache-hit vs. re-processed token share, the reasons caches broke (expired / invalidated / compacted), and estimated wasted USD. Outputs: terminal report, GFM Markdown, JSON.
>
> **Why it fits this list:** it's developer tooling for Claude Code users focused on cost visibility, and it ships a GitHub Action + `--fail-over-budget` / `--fail-over-waste` CI gates so teams can fail builds on cache-efficiency regressions.
>
> **Honesty notes:**
> - v0.6.6, early-stage, community project - not affiliated with or endorsed by Anthropic.
> - No fabricated metrics; the README states current adoption plainly.
> - Listed alphabetically per the repo's conventions; happy to adjust placement or wording to match the list's style.

---

## 6) Reddit Post (r/ClaudeAI and similar — post only when karma/standing allows, and respect each sub's self-promo rules)

**Title:**
> I built a free tool that shows exactly how much of your Claude Code prompt came from cache — and why caches keep breaking

**Body:**

> Sharing something I made because cache costs kept confusing me.
>
> I kept wondering: prompt caching is supposed to make long sessions cheap, so why does my usage still add up? The answer, apparently, is that caches break — they expire, get invalidated, or get wiped by compaction — and when they do you quietly re-pay for tokens you'd already processed. Nothing surfaces this, so I wrote **cachonomics** to check.
>
> What it does:
> - Reads your Claude Code / Codex / Gemini CLI / Cline / OpenCode transcripts locally — nothing is uploaded
> - Shows cache-hit % vs. re-processed %, broken down by session
> - Tells you *why* caches broke (expired / invalidated / compacted)
> - Estimates the wasted USD from that waste
> - Outputs terminal, Markdown, or JSON
>
> The bit that surprised me most: the "why did it break" view — you can actually see which behavior is costing you (e.g. compaction events) rather than guessing.
>
> It also has CI gates (`--fail-over-budget`, `--fail-over-waste`) that exit non-zero when spend/waste crosses a threshold, if you run agents in pipelines.
>
> Full context, honestly stated: it's v0.6.6, MIT, independent - not an Anthropic product, and the dollar figures are estimates from token counts, not billing data. Install is `pip install cachonomics` if you want to poke at it, but genuinely no pressure — even just being curious about your own cache-hit rate is worth a look.
>
> If anyone runs it and the "why" breakdown looks wrong or misleading, I'd really value issue reports. That's the part I most want to get right.

**Variant note for the author:** If a sub requires a specific flair (e.g., "Project" / "Tool"), use it. If a sub bans self-promotion outright, do not post there — pick a discussion sub where you're an active, established member, or share only in comments when relevant.

---

## 7) Do-NOT List (launch hygiene)

1. **No buying/faking engagement.** No stars, upvotes, downloads, followers, or reviews — purchased, bot-driven, or "mutual support pod." Discovery algorithms and communities detect it, and one flag ends the tool's credibility permanently.
2. **No astroturfing.** No fake accounts praising the tool, no "just discovered this, wow!" from alt accounts, no seeding fake testimonials. If someone genuinely discovers it, great — never manufacture the appearance of it.
3. **No fabricated metrics.** Never claim user counts, download numbers, "thousands of developers," or savings stats that didn't come from a real run. Only the real numbers you have.
4. **No Anthropic-adjacency overreach.** Never say "official," "endorsed by," or "partnered with" anything. Always: independent, community tooling. Don't use Anthropic's logo or imply it in branding.
5. **No overclaiming.** It's a v0.6.6 niche tool. Say "helps you see and gate cache waste" — not "revolutionary," "game-changing," or "10x your costs."
6. **No link-dropping spam.** On Reddit/HN: participate first, disclose the tool is yours, offer value (the analysis method) even to non-users. One honest post per community, not ten.
7. **No engagement-bait editing later.** Don't silently swap in fake numbers or delete honest limitations after traction. If you update claims, they must trace to real data.
8. **No review/comment incentives.** No "star our repo and get X," no raffles for upvotes, no paying reviewers.
9. **No privacy theater.** If the tool ever adds network calls or telemetry, say so loudly and plainly before, not after.
10. **No panic-launching across every channel at once.** Sequence it (e.g., X thread → dev.to post → Show HN when eligible → Reddit when karma allows), and let each channel's response inform the next. Burnout and spam flags are both real failure modes.

---

## 8) Channel plan & requirements (where + when + barriers)

Prioritized from verified community rules (checked Dec 2026). Goal: reach Claude Code / AI-coding devs
where they actually are. **You post from your own accounts** — I prepare copy, you post. Keep the
disclosure everywhere ("this is mine", "not affiliated with Anthropic").

### Tier 1 — start now (no karma / account-age wall, high fit)
| Channel | Why it fits | How to post | Barrier |
|---|---|---|---|
| **r/ClaudeCode** (~436k) | Purpose-built for Claude Code CLI / terminal devs; self-promotion allowed | Post in the **weekly showcase / megathread** (not a standalone feed post), correct flair, enough context, one-line disclosure | No stated karma wall for the showcase thread (unlike r/ClaudeAI's 100-karma feed gate) |
| **DevHunt** (devhunt.org) | Free board specifically for dev-tool CLIs / OSS; dofollow link | Submit repo + tagline + 60-word description | Free account |
| **Official Claude Discord** (~150k) | "Share what you're building"; direct Claude Code audience | Project-share channel, disclose, engage genuinely | Join; follow channel rules |
| **Indie Hackers** | Build-in-public, founder audience, free | "How I built this" story post, not a bare link | Free account |

### Tier 2 — launch week (cluster into one 24–48h window)
| Channel | Value | Notes |
|---|---|---|
| **Fazier** (fazier.com) | Free **dofollow** DR~82 (strongest free authority link) | One submission |
| **Peerlist Launchpad** | DR~76, engaged maker audience | Free with account |
| **daily.dev** | Developer feed / Squads | Share the launch post to relevant Squads |

### Tier 3 — evergreen directories (anytime, not time-sensitive)
**SaaSHub**, **AlternativeTo** (ranks for "alternative to X"), **r/opensource**, **r/SideProject**.

### Blocked — revisit once you hit account milestones
- **Show HN** — blocked by new-account age. The single biggest traffic spike available; do it the moment you're eligible.
- **r/ClaudeAI** — needs 100+ karma for feed posts. Build karma with genuine comments first, or rely on the r/ClaudeCode showcase thread instead.
- **Product Hunt** — best with a hosted demo; cachonomics is a CLI, so a short demo GIF/video makes it PH-ready.

### Pre-post prep (from the launch checklist)
1. ✅ Working public repo + clear README — done.
2. ⬜ **2–3 screenshots or a short GIF of the terminal report** (the colored cache-break output is the hook). Can be generated from a real run.
3. [x] One tagline + 60-word description - in the sections above.
4. [x] Version references in the copy above are current (v0.6.6).
4b. [x] Real-run numbers available: `docs/case-study.md` has the 2026-12-29 original and the 2027-01-01 0.6.6 remeasurement (OpenCode: 41,257 requests, 93% hit, $1.96 estimated waste). Blog section 5 must still use YOUR OWN fresh run per the rule below.
5. ⬜ Cluster Tier 1 + Tier 2 into one 24–48h launch window; reply to every comment.

### Suggested sequence (low spam-risk, builds momentum)
- **Day 1:** r/ClaudeCode showcase thread + DevHunt + Indie Hackers.
- **Day 1–2:** Official Claude Discord (genuine participation; share the tool once).
- **Day 2–3:** Fazier + Peerlist + daily.dev (cluster the launch).
- **Anytime:** SaaSHub / AlternativeTo / r/opensource.
- **Once eligible:** Show HN (biggest spike) + r/ClaudeAI (after karma is built).
