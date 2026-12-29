# Releasing

Releases are cut from a `vX.Y.Z` tag on `main`. The version lives in one
place: `__version__` in `src/cachonomics/__init__.py`.

## Checklist

1. Move the `## [Unreleased]` entries in `CHANGELOG.md` under the new version
   and date, and bump `__version__`.
2. Bump the `@vX.Y.Z` references in `README.md` (GitHub Action example and
   pre-commit `rev`).
3. Merge the release PR after CI is green.
4. Tag and push:

   ```console
   git tag -a vX.Y.Z -m "cachonomics X.Y.Z"
   git push origin vX.Y.Z
   ```

5. The `Release` workflow (`.github/workflows/release.yml`) builds the sdist
   and wheel, creates the GitHub Release if needed, and attaches both files
   to it. CI on `main` and the tag must be green first.

## Publishing to PyPI

The `publish-pypi` job runs only when the repository variable
`PUBLISH_PYPI=true` (Settings → Secrets and variables → Actions → Variables).
It authenticates with the repository secret `PYPI_API_TOKEN` (a PyPI project
token, scope `cachonomics`); if that secret is absent it falls back to PyPI
**trusted publishing** (OIDC) when a trusted publisher is configured.

The job first checks `https://pypi.org/pypi/cachonomics/json`: if the tag's
version is already on PyPI it skips the upload and succeeds, so re-running a
tag workflow is always safe.

One-time setup (already done 2026-12-29):

1. Secret `PYPI_API_TOKEN` = a project-scoped PyPI token (`pypi-...`), set with
   `gh secret set PYPI_API_TOKEN` (never committed; the local copy lives in
   `D:\Temp\opencode\pypi-token.txt`).
2. Repository variable `PUBLISH_PYPI=true`.
3. GitHub environment `pypi` exists on the repository.

Optional alternative to the token: on
<https://pypi.org/manage/project/cachonomics/settings/publishing/> add a
GitHub trusted publisher (owner `Rantax-Shavesh`, repository `cachonomics`,
workflow filename `release.yml`, environment `pypi`), then remove the
`PYPI_API_TOKEN` secret so the job uses OIDC.

**Status 2026-12-29:** `v0.5.0` is live on PyPI (wheel 47498 B, sdist
62605 B), published automatically by pushing the tag: Release workflow run
`52459989060` finished with build, `Publish to PyPI` and GitHub Release
attach all successful. That is the third consecutive fully automatic release
(`v0.4.0` run `52458001462` and `v0.3.2` run `52455295026` before it;
`0.3.1` was uploaded manually, and `0.3.0` is GitHub-Release-only,
superseded). The one-time setup above is complete, so `git push origin
vX.Y.Z` publishes to PyPI by itself.

### Manual fallback

Upload from a machine that holds a project token. On this machine the agreed
drop file is `D:\Temp\opencode\pypi-token.txt` (the project token is stored
there - keep it secret, never commit it): put the token (`pypi-...`, nothing
else, no quotes) in that file, then run:

```console
uv build
uv publish --token "$(cat /d/Temp/opencode/pypi-token.txt)"   # Git Bash
```

```powershell
uv build
$env:UV_PUBLISH_TOKEN = (Get-Content D:\Temp\opencode\pypi-token.txt -Raw).Trim()
uv publish
```

Publish the version in `pyproject.toml`/`__version__` (currently 0.3.2). A
token can be created at <https://pypi.org/manage/account/token/> scoped to the
`cachonomics` project; trusted publishing above needs no token at all.

## After the release

- Verify the GitHub Release lists `cachonomics-X.Y.Z.tar.gz` and
  `cachonomics-X.Y.Z-py3-none-any.whl`.
- Update `LAUNCH.md` status log and copy version mentions in `launch/`.
