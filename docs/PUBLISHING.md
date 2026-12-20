# Publishing llmimg to PyPI

Releases are automated by GitHub Actions:

- `.github/workflows/ci.yml` — tests on Python 3.10–3.14 across
  Ubuntu / Windows / macOS, then builds the sdist + wheel and runs
  `twine check`.
- `.github/workflows/publish.yml` — triggered by a `v*` tag: verifies that the
  tag matches the version in `pyproject.toml`, builds and checks the
  distributions, and publishes them to PyPI with **Trusted Publishing**
  (OIDC, no API tokens stored in GitHub).

## One-time setup (Trusted Publisher)

Do this once on PyPI (no GitHub secrets are needed):

1. Log in to PyPI → **Your projects** → `llmimg` → **Publishing**.
2. Under **Add a new pending publisher** choose **GitHub** and fill in:
   - Owner: `mukimovmuhammad`
   - Repository name: `llmage`
   - Workflow name: `publish.yml`
   - Environment name: `pypi`
3. In GitHub → repository **Settings → Environments**, create an environment
   named `pypi` (optionally add required reviewers or restrict branches/tags).
4. Keep the existing API token only as a manual fallback, and revoke it once
   tag-based releases are confirmed working.

## Release checklist

1. Bump the version in `pyproject.toml`, `llmimg/__init__.py` and
   `tests/test_llmimg.py`; update `CHANGELOG.md`.
2. Run the test suite locally: `python -X utf8 -m pytest tests -q`.
3. Commit and push `main`; wait for CI to pass.
4. Tag and push:

   ```bash
   git tag v0.2.0
   git push origin v0.2.0
   ```

   The tag must match the project version (`v0.2.0` ↔ `0.2.0`), otherwise the
   workflow stops before building.

5. Watch the **Publish to PyPI** workflow; when the `publish` job finishes,
   the package is live at `https://pypi.org/project/llmimg/0.2.0/`.

## Verification

```bash
python -X utf8 -c "import json,urllib.request; d=json.load(urllib.request.urlopen('https://pypi.org/pypi/llmimg/0.2.0/json')); print(d['info']['version'], [u['filename'] for u in d['urls']])"
python -X utf8 -m pip download --no-deps --no-cache-dir -d dist_check llmimg==0.2.0
```

## Manual fallback

If GitHub Actions is unavailable, publish from a clean checkout with a PyPI
API token supplied only through environment variables (never commit it):

```powershell
python -X utf8 -m build
python -X utf8 -m twine check dist/*
$env:TWINE_USERNAME = "__token__"
$env:TWINE_PASSWORD = "<pypi-api-token>"
python -X utf8 -m twine upload dist/*
```

PyPI does not allow re-uploading the same version: bump the version first.
`publish.yml` intentionally has no `workflow_dispatch` trigger so a manual run
cannot accidentally publish.
