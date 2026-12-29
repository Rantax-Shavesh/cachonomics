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

The `publish-pypi` job uses PyPI **trusted publishing** (OIDC, no API token).
It is opt-in because the trusted publisher has to be configured on PyPI once:

1. On <https://pypi.org/manage/project/cachonomics/settings/publishing/> add a
   GitHub trusted publisher with:
   - owner `Rantax-Shavesh`, repository `cachonomics`
   - workflow filename `release.yml`
   - environment `pypi`
2. The GitHub environment `pypi` already exists on the repository (created
   2026-12-29); keep it, or recreate it under Settings → Environments.
3. Set the repository variable `PUBLISH_PYPI=true` (Settings → Secrets and
   variables → Actions → Variables).

After that, pushing a `vX.Y.Z` tag publishes to PyPI automatically. Without
the variable the tag still builds the artifacts and updates the GitHub Release.

**Status 2026-12-29:** the `v0.3.0` tag run attempted the publish job once;
PyPI rejected the OIDC token exchange because no trusted publisher is
configured for the project yet, so neither `0.3.0` nor `0.3.1` is on PyPI
(0.2.0 is still the latest there; both are attached to their GitHub Releases).
Once step 1 is done on PyPI, either re-run the Release workflow for the latest
tag (`v0.3.1`) with `PUBLISH_PYPI=true` or upload manually with `uv publish`.

### Manual fallback

If the PyPI side is not set up, upload from a machine that holds a project
token. On this machine the agreed drop file is
`D:\Temp\opencode\pypi-token.txt` (currently 0 bytes): put the token
(`pypi-...`, nothing else, no quotes) in that file, then run:

```console
uv build
uv publish --token "$(cat /d/Temp/opencode/pypi-token.txt)"   # Git Bash
```

```powershell
uv build
uv publish --token (Get-Content D:\Temp\opencode\pypi-token.txt -Raw).Trim()
```

Publish the version in `pyproject.toml`/`__version__` (currently 0.3.1). A
token can be created at <https://pypi.org/manage/account/token/> scoped to the
`cachonomics` project; trusted publishing above needs no token at all.

## After the release

- Verify the GitHub Release lists `cachonomics-X.Y.Z.tar.gz` and
  `cachonomics-X.Y.Z-py3-none-any.whl`.
- Update `LAUNCH.md` status log and copy version mentions in `launch/`.
