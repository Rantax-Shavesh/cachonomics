# Launch plan

This repo exists to be genuinely useful - and vendor programs that hand out free
subscriptions to open-source maintainers reward exactly that: a real project,
used by strangers, maintained over time. Nobody can guarantee acceptance, but
this plan maximizes the odds and keeps you honest.

**Ground rule:** never buy, trade or bot stars, installs or followers. It
violates GitHub's terms, vendors check for it, and it would disqualify you.

## Week 0 - publish

1. Create a public GitHub repo named `cachonomics` under your account.
2. Push this checkout:

   ```console
   git init -b main
   git add -A
   git commit -m "feat: initial cachonomics release"
   git remote add origin https://github.com/<you>/cachonomics
   git push -u origin main
   ```

3. Repo settings:
   - Description: *Prompt-cache forensics for coding-agent sessions: find
     cache breaks, attribute their cost, stop re-paying for context.*
   - Topics: `ai-agents`, `claude-code`, `prompt-caching`, `llm`,
     `observability`, `tokens`, `cost`, `cli`, `python`.
   - Enable **Issues** and **Discussions**; create labels `good first issue`,
     `enhancement`, `bug`.
4. Replace `your-org` in `README.md` and `action.yml` with your GitHub handle.
5. Tag the release and publish to PyPI so `pipx install cachonomics` works:

   ```console
   python -m pip install build twine
   python -m build
   python -m twine upload dist/*
   git tag v0.1.0 && git push --tags
   ```

   Then create a GitHub Release from the tag with the changelog as notes.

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
