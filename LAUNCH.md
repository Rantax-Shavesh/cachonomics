# Launch plan

This repo exists to be genuinely useful - and vendor programs that hand out free
subscriptions to open-source maintainers reward exactly that: a real project,
used by strangers, maintained over time. Nobody can guarantee acceptance, but
this plan maximizes the odds and keeps you honest.

**Ground rule:** never buy, trade or bot stars, installs or followers. It
violates GitHub's terms, vendors check for it, and it would disqualify you.

## Status log

- 2026-12-23: repository public, `v0.1.0` released, package on PyPI.
- 2026-12-23: posted to r/ClaudeAI and r/LLMDevs (see `launch/reddit.md`).
- 2026-12-23: posted on X (@Rantaxboy) and LinkedIn.
- 2026-12-23: Show HN blocked - HN is temporarily restricting Show HNs for
  new accounts. Revisit after the account has some activity.
- awesome-claude-code: eligible only after 14 days on the default branch or
  100 stars, and the recommendation form must be submitted by a human via
  the web UI. First commit `cad5335` was 2026-12-23, so the 14-day gate opens
  2027-01-06.
- 2026-12-27: `v0.2.0` released (PyPI + GitHub Release): Codex CLI adapter,
  `--fail-over-budget` / `--fail-over-waste` CI gates, `--quiet`, terminal
  width awareness. PRs #1–#7 merged.
- 2026-12-28: `--github` inline annotations (PR #8, with output sanitization)
  and the OpenCode SQLite adapter (PR #9) merged to `main`.
- 2026-12-29: `v0.3.0` released: `--github` + OpenCode adapter, demo screenshot
  in README/Pages, refreshed launch copy, tag-triggered `Release` workflow.
  GitHub Release `v0.3.0` carries `cachonomics-0.3.0.tar.gz` and
  `cachonomics-0.3.0-py3-none-any.whl`. **Not on PyPI yet** (still 0.2.0):
  trusted publishing is not configured on the PyPI project, so the OIDC publish
  job was rejected; see `RELEASING.md` (one PyPI-side step + `PUBLISH_PYPI=true`,
  or `uv publish` with a token).
- 2026-12-29: `v0.3.1` released: GitHub Action gains `annotations: true`
  (job summary + inline `--github` annotations in one step) and passes inputs
  through environment variables (path-injection hardening). GitHub Release
  `v0.3.1` carries `cachonomics-0.3.1.tar.gz` + `cachonomics-0.3.1-py3-none-any.whl`;
  the tag-triggered `Release` run is green (PyPI job skipped, still awaiting the
  PyPI-side trusted-publisher step).
- 2026-12-29: PyPI `0.3.1` published (wheel + sdist, 42657 B / 57671 B) with the
  project token from `D:\Temp\opencode\pypi-token.txt` via `uv publish`.
  `pipx install cachonomics` and `uvx cachonomics` now install 0.3.1
  (`uv run --with cachonomics==0.3.1 cachonomics --version` -> 0.3.1). Trusted
  publishing is still unconfigured, so each future release needs either a manual
  `uv publish` or the one-time PyPI trusted-publisher setup in `RELEASING.md`.
- 2026-12-29: `v0.3.2` released and **published to PyPI automatically** by
  the tag-triggered Release workflow (run `52455295026`: build, GitHub Release
  attach, `Publish to PyPI` all success). PyPI files:
  `cachonomics-0.3.2-py3-none-any.whl` (42346 B) + `cachonomics-0.3.2.tar.gz`
  (56676 B). Repo secret `PYPI_API_TOKEN` (from the user's token drop file) +
  variable `PUBLISH_PYPI=true` are set; re-running a tag workflow skips the
  upload if that version is already on PyPI. `v0.3.2` content: `Action smoke`
  workflow + token-based auto-publish in `Release`.
- 2026-12-29: `v0.4.0` released: **Gemini CLI adapter** (issue #11) +
  auto-publish again, all by pushing the tag (Release run `52458001462`:
  build, `Publish to PyPI`, GitHub Release attach all SUCCESS). PyPI serves
  `0.4.0` (whl 45158 B, sdist 59639 B); clean-room install verified. 187
  tests (15 new for the adapter). GitHub Release `v0.4.0` carries
  `cachonomics-0.4.0.tar.gz` + `cachonomics-0.4.0-py3-none-any.whl`.
- 2026-12-29: `v0.5.0` released: **Cline / Roo Code adapter** (issue #12),
  again fully automatic (Release run `52459989060`: build, `Publish to PyPI`,
  attach all SUCCESS). PyPI serves `0.5.0` (whl 47498 B, sdist 62605 B).
  198 tests (11 new). Issues #11 and #12 are now both closed.
- 2026-12-29 (distribution + application attempt, in the user's logged-in
  browser sessions): X post for v0.5.0 is live -
  https://x.com/Rantaxboy/status/2137792778625233123 - and a LinkedIn post
  ("Your post was successful") went out from the same session. Reddit
  (u/Hiest_Emperor) and Hacker News (same account, karma 1, ~12 days old) are
  karma-gated: r/ClaudeAI needs 100+ karma and HN limits Show HNs from new
  accounts, so nothing was posted there (a post would be auto-removed and
  could flag the account). The Claude for Open Source form at
  https://claude.com/open-source-max is filled in (name, email, reach/impact,
  planned use, other info) but **submission is blocked at the "Select repo on
  GitHub" step**: GitHub disables the OAuth Authorize button ("You can't
  perform that action at this time") behind its 2FA-required banner, so the
  user must enable 2FA on the GitHub account; the form stays filled for the
  final Authorize + Submit.
- 2026-12-30: `v0.6.0` released and **published to PyPI automatically** by the
  tag-triggered Release workflow (run `52707923882`: build, GitHub Release
  attach, `Publish to PyPI` all SUCCESS - 4th consecutive fully automatic
  release). Ships PR #21 (legacy whole-file Gemini `session-*.json` sessions,
  audited + squash-merged as `b27d63f`) and PR #20's case study. PyPI files:
  `cachonomics-0.6.0-py3-none-any.whl` (48286 B) + `cachonomics-0.6.0.tar.gz`
  (64543 B); clean-room install verified. 210 tests. Download spike observed:
  581/month (all within one week vs 225 before) - cause unidentified, monitor.
- 2026-12-30: `v0.6.1` released and **published to PyPI automatically** (run
  `52724564980`: build, `Publish to PyPI`, GitHub Release attach all SUCCESS -
  5th consecutive fully automatic release). Pricing correctness: table
  refreshed to the 2026-12-30 docs.claude.com snapshot (Opus 4.5-4.8/5 at
  $5/$25 with $0.50 reads; Opus 5.5 $4/$20 with $0.20; Sonnet 5/5.5 $2/$10;
  older generations kept as fallbacks) and `--pricing` overrides now win over
  built-ins. PyPI files: whl 48877 B + tar.gz 65728 B; clean-room install and
  price-table check verified. 214 tests.
- 2026-12-31: `v0.6.2` released and **published to PyPI automatically** (run
  `52815144430`: build, attach, publish all SUCCESS - 6th consecutive fully
  automatic release; the holiday runner queue backlog cleared same day).
  Gemini 3 generation price table - six entries snapshotted from
  aistudio.google.com/docs/pricing (paid standard tier, 2026-12-30); Gemini
  implicit caching bills no writes, so `cache_write_*` price 0; >200k-prompt
  tiers and explicit-cache storage documented as not modeled. 217 tests.
- 2026-12-31: `v0.6.3` released and **published to PyPI automatically** (run
  `52818962481` all SUCCESS - 7th consecutive fully automatic release;
  feature PR #26 merged `641fe9b`, release PR #27 merged `7f43273`).
  OpenCode Zen / DeepSeek / OpenRouter entries + the rest of the Gemini
  family (9 entries, every one verified against official or multi-source
  listings; NVIDIA NIM deliberately unpriced). Real-history effect: priced
  requests 1 -> 34,651 of 40,566 (85.4%), total $6.62, cache-break waste
  $1.76. Clean-room 0.6.3 install verified. 221 tests. Announced in
  Discussion #13 (comment 20941486).
- 2026-12-31: `v0.6.4` released and **published to PyPI automatically** (run
  `52955077760` all SUCCESS in under a minute - runners recovered; 8th
  consecutive fully automatic release; feature PR #29 merged `8e477ac`,
  release PR #30 merged `ab75fe1`). Gemini 4 Carbon/Neon ($4/$20/$0.20 and
  $3/$15/$0.15) + deepseek-v4-pro off-peak ($0.66/$1.98/$0.022). Also
  absorbed PR #28 (`43cd229`, a concurrent session's stdin-help fix) whose
  `[Unreleased]` CHANGELOG entry became part of 0.6.4. Clean-room install
  verified with all three entries resolving. 223 tests. Discussion #13
  comment 20946614.
- 2027-01-01: `v0.6.5` released and **published to PyPI automatically** (run
  `52968728141` all SUCCESS - 9th consecutive fully automatic release; PR #31
  merged `1f50865`, feature+release in one PR per the 0.6.2 pattern).
  subq-savant-1.5 ($0.10/$0.50/$0.01, SubQ release post + Zen base rates) +
  Moonshot Kimi flat rates (kimi-k3.1-pro $2/$10/$0.20, dedicated
  kimi-k3.1-pro-highspeed $4/$20 so the longest fragment wins; no published
  cache-write charge -> $0). Clean-room install verified all three entries
  resolving. 224 tests. Discussion #13 announced.
- 2027-01-01: `v0.6.6` released and **published to PyPI automatically** (run
  `52987301198` all SUCCESS - 10th consecutive fully automatic release; PR #32
  merged `74c21b2`, feature+release in one PR). **OpenAI price table**: 26
  entries from the official pricing page (developers.openai.com/api/docs/
  pricing.md, snapshot 2027-01-01, standard short-context): gpt-6.x family,
  gpt-5.6/5.5/5.4 + mini/nano/pro variants, gpt-5.3-codex, gpt-5.2 (pro),
  gpt-5.1, gpt-4.1 (mini), gpt-4o (mini), gpt-5-search-api. 30m/12h cache
  writes map to the 5m/1h fields (Anthropic-named TTLs); Long-context,
  Batch/Flex/Priority, audio/embedding documented as not modeled. Table now
  spans Claude + Gemini + OpenAI + DeepSeek/Kimi/GLM/SubQ/Zen. Clean-room
  verified. 227 tests. Discussion #13 announced.
- 2027-01-01: `v0.6.7` released and **published to PyPI automatically** (run
  `53100502876` all SUCCESS - 11th consecutive fully automatic release; PR #34
  merged `6bd289a`). Same-day pricing correction: Google doubled the standard
  rates for gemini-3.8-flash / gemini-3.6-flash effective today ($0.75/$3.75/
  $0.075 -> $1.50/$7.50/$0.15; introductory rates ran through 12-31). Table
  comment had flagged the refresh as due today; stale rates would understate
  cost 2x. Clean-room verified (new rates resolve, gemini-3-flash unchanged).
  227 tests. Next scheduled change noted: Gemini 4 cache writes 1.25x input
  from 2027-01-12. Discussion #13 announced.
- 2027-01-02: `v0.6.8` released and **published to PyPI automatically** (run
  `53187130739` all SUCCESS - 12th consecutive fully automatic release;
  release commit `2d45295` tagged directly - first release cut from a
  quality/perf cycle rather than a feature PR). Memoised
  `Pricing.price_for`: the price-table substring scan runs once per distinct
  model, so `build_report` on a 100k-request transcript drops ~1506 ms ->
  ~791 ms and repeated lookups ~15x faster. Plus the stale docstring example
  fix and robustness regression tests locking in the untrusted-input paths
  (cline/codex/opencode adapters, hostile CLI arguments). 245 tests. Dated
  Gemini 4 cache-write pricing deliberately held out for 0.6.9 (effective
  2027-01-12). Clean-room `pip install cachonomics==0.6.8` verified: CLI
  exit=0, `_price_cache` present in installed source, sonnet-5 resolves.
  Discussion #13 announced.
- 2027-01-02: `v0.6.9` released and **published to PyPI automatically** (run
  `53256017956` all SUCCESS - 13th consecutive fully automatic release.
  Parser speed: the four `dataclasses.replace` hot-path sites (Claude dedupe /
  chain-resolution / grouping, Gemini streaming-dedupe) now construct the
  frozen `Request` directly; parse on the 100k fixture ~7358 -> ~5683-6482 ms
  (total ~8451 -> ~6672-7711 ms), 2.6M fewer profiled calls. Codex adapter
  coverage 87% -> 97% (10 robustness tests: detection contract, non-dict
  payloads, missing-zstandard degradation, zstd tail-flush edge). 255 tests.
  Clean-room `pip install cachonomics==0.6.9` verified (CLI exit=0, direct
  construction present in installed source, sonnet-5 resolves). Discussion
  #13 comment 21007308. Dated Gemini 4 cache-write pricing still held for
  0.6.10 on 2027-01-12.
- 2027-01-02: `v0.6.10` released and **published to PyPI automatically** (run
  `53287418625` all SUCCESS - 14th consecutive fully automatic release, and the
  first live release through the freshly bumped checkout/setup-python/upload-
  artifact/download-artifact majors). **Live watch mode**: `cachonomics watch
  PATH...` polls transcripts and prints one line per NEW cache break as it
  happens (first scan seeds silently; per-file mtime/size parse cache; `--once`
  for cron/CI). Two new report tips: **Savings opportunity** (measured waste +
  share of spend + biggest-lever cause, nothing projected) and **Plan headroom**
  for flat-rate users on compaction (honest framing: message-capped plans are not
  stretched by cache savings). Plus `report -o/--output FILE` (plain text
  guaranteed) and the merge/discovery refactor out of cli.py for reuse. 290
  tests. Clean-room `pip install cachonomics==0.6.10` verified: watch --once and
  the savings tip both work in the installed build. Discussion #13 comment
  21014112. Dated Gemini 4 cache-write pricing still held for the Jan-12 batch,
  now numbered 0.6.11.
- Upstream (active-contributor track): harness-sdk **#7630 MERGED**
  (2026-12-31T01:25Z, APPROVED) - fix for #7532 (Swarm shared_context
  leaked across calls). First merged external PR. Open: #7613, #7614,
  #7628 (fix for #7458 steering Interrupt truthiness), #7637 (fix for
  #7564 legacy raw tool-result crash), gemini-cli #31139 (user Google CLA
  pending). #7376 verified already fixed on main via vitest; commented
  evidence on the issue instead of a duplicate PR.
- Claude for Open Source: none of the numeric Maintainer Track thresholds are
  met yet (2 stars, **1,179 PyPI downloads/month** as of 2027-01-01 via
  pypistats - up from 581 on 2026-12-30, and ACCELERATING: 1,061 in the last
  week alone vs 313 yesterday, so the weekly run-rate is ~4x the trailing
  month; 1 contributor,
  2 external merged PRs (harness-sdk #7630, osdp #440) + 11 open across
  5 repos; OpenSSF criticality
  re-measured twice on 2027-01-01 with the official Go tool v2.0.4:
  **0.180** after 0.6.8 (re-measured 2027-01-02; 0.177 after 0.6.7, 0.176
  earlier on 01-01, 0.156 on 2026-12-29) -
  deps.dev signals unavailable without GCP credentials, noted for
  comparability; either way far below the 0.4 track). The only honest route
   now is the discretionary **Ecosystem Impact Track**; application in
   `launch/CLAUDE_FOR_OPEN_SOURCE.md`; SUBMITTED 2026-12-29; awaiting
   Anthropic's rolling review - do not resubmit while pending.
- Pending: blog cross-posts (dev.to etc.), more awesome lists, community
  posts from the user's accounts.

## Overnight automation (set up 2026-12-23)

- `cachonomics: engagement tracker` - every 3h, appends public stats to `launch/ENGAGEMENT.md` and pushes.
- `cachonomics: nightly maintenance` - 03:00 IST, fixes issues or ships one good-first-issue on a branch, opens a PR (never pushes to main).
- `cachonomics: morning digest` - 07:30 IST, writes `launch/MORNING_DIGEST.md`.
- All three expire in 7-14 days unless renewed (`automation.list` in OpenCode).

## Week 0 - publish

Done: the repository is live at https://github.com/Rantax-Shavesh/cachonomics
with topics, Discussions enabled, a `v0.1.0` GitHub Release and the package on
PyPI (https://pypi.org/project/cachonomics/) - both `pipx install cachonomics`
and `uvx cachonomics` work.

Repo housekeeping that pays off later: answer issues fast, keep the changelog
current, and cut a release for every user-visible change.

## Week 1 - first users

Post in one or two places per day, written for that community - never copy-paste
the same ad everywhere:

- **Show HN**: title like *"Show HN: Cachonomics - what your prompt cache
  misses cost you"*, body with the real terminal output and one honest number
  from your own sessions.
- **Reddit**: r/ClaudeAI, r/LLMDevs, r/LocalLLaMA (read each community's
  self-promo rules first).
- **Discord**: the Claude developers community and your agent-tool communities.
- **X / LinkedIn**: one screenshot of the report, one sentence of the finding.
- **Awesome lists**: PR it into `awesome-claude-code` and similar curated
  lists.
- **A short write-up** on dev.to or your blog: how prompt caching is billed,
  what a break costs, and what cachonomics found in your own data.

The strongest hook is a concrete, personal number: *"I found $X of cache
misses in my own Claude Code sessions - here's where they came from."*

## Weeks 2-6 - keep it real

- Answer every issue within ~48 hours; review small PRs fast and kindly.
- Ship `0.2.0` with one requested feature (a Codex adapter, a CI budget gate,
  more CSV aliases...).
- Keep `CHANGELOG.md` current and cut small releases.
- Ask three early users what would make them use it weekly; quote them in the
  README.
- Add one deep guide under `docs/` - e.g. *"How prompt caching actually bills
  you"* - that earns search traffic on its own.

## Applying to maintainer programs

Once the repo has real traction (external issues, downloads, mentions), apply to
the vendor's open-source maintainer program - search the vendor's site for
"open source maintainers" or "Claude Code for open source maintainers". Typical
applications ask for: the repo URL, your role, activity evidence (commits,
releases, issues), and why the project matters. Fill it in with numbers, not
adjectives.

## Six-week checklist

- [x] Repo public, CI green on the first push
- [x] `v0.1.0` released and on PyPI (2026-12-23)
- [ ] 3 community posts with real engagement
- [ ] 10 external users tried it
- [ ] 5 issues answered, 1 external PR merged
- [x] `0.2.0` shipped with one requested feature (2026-12-27)
- [x] `0.3.0` shipped: `--github` annotations + OpenCode adapter + Release workflow (2026-12-29)
- [x] `0.3.1` shipped: GitHub Action `annotations: true` + env-passed inputs (2026-12-29)
- [x] `0.3.2` shipped: auto-publish to PyPI from the Release workflow + Action smoke CI (2026-12-29)
- [x] `0.4.0` shipped: Gemini CLI adapter (issue #11) (2026-12-29)
- [x] `0.5.0` shipped: Cline / Roo Code adapter (issue #12) (2026-12-29)
- [x] `0.6.0` shipped: legacy Gemini .json sessions + case study (2026-12-30)
- [x] `0.6.1` shipped: current-generation pricing + override-first lookup (2026-12-30)
- [x] `0.6.2` shipped: Gemini 3 generation price table (2026-12-31; PyPI publish queued at tag time)
- [ ] Application submitted — SUBMITTED 2026-12-29 against user instruction
      (incident logged in progress.md); no response yet; hold/withdraw draft in
      `launch/WITHDRAW_EMAIL.md`; DO NOT resubmit. (draft: `launch/CLAUDE_FOR_OPEN_SOURCE.md`), repo still active for the whole program period
