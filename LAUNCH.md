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
  the web UI.
- Pending: blog cross-posts (dev.to etc.), more awesome lists.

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

- [ ] Repo public, CI green on the first push
- [ ] `v0.1.0` released and on PyPI
- [ ] 3 community posts with real engagement
- [ ] 10 external users tried it
- [ ] 5 issues answered, 1 external PR merged
- [ ] `0.2.0` shipped with one requested feature
- [ ] Application submitted, repo still active for the whole program period
