"""Repository metadata tests: CI workflows, publishing docs, packaging."""

from __future__ import annotations

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_pyproject_version_script_and_package_data():
    with (ROOT / "pyproject.toml").open("rb") as fh:
        cfg = tomllib.load(fh)
    assert cfg["project"]["name"] == "llmimg"
    assert cfg["project"]["scripts"]["llmimg"] == "llmimg.cli:main"
    assert cfg["project"]["scripts"]["llmimg-mcp"] == "llmimg.mcp_server:main"
    assert "web/*" in cfg["tool"]["setuptools"]["package-data"]["llmimg"]
    assert cfg["project"]["requires-python"] == ">=3.10"


def test_version_is_consistent_everywhere():
    with (ROOT / "pyproject.toml").open("rb") as fh:
        version = tomllib.load(fh)["project"]["version"]
    init = (ROOT / "llmimg" / "__init__.py").read_text(encoding="utf-8")
    assert f'__version__ = "{version}"' in init
    test = (ROOT / "tests" / "test_llmimg.py").read_text(encoding="utf-8")
    assert f'assert llmimg.__version__ == "{version}"' in test


def test_ci_workflow_matrix_and_build():
    text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "pull_request" in text
    for ver in ('"3.10"', '"3.11"', '"3.12"', '"3.13"', '"3.14"'):
        assert ver in text
    for os_name in ("ubuntu-latest", "windows-latest", "macos-latest"):
        assert os_name in text
    assert "pytest tests" in text
    assert "python -X utf8 -m build" in text and "twine check dist/*" in text
    assert "actions/upload-artifact@v4" in text
    assert "permissions:" in text and "contents: read" in text


def test_publish_workflow_uses_trusted_publishing():
    text = (ROOT / ".github" / "workflows" / "publish.yml").read_text(encoding="utf-8")
    assert 'tags: ["v*"]' in text
    assert "workflow_dispatch" not in text
    assert "id-token: write" in text
    assert "pypa/gh-action-pypi-publish@release/v1" in text
    assert "environment:" in text and "name: pypi" in text
    assert "twine check dist/*" in text
    assert "github.ref_name" in text.upper() or "GITHUB_REF_NAME" in text
    assert "permissions:" in text and "contents: read" in text


def test_publishing_docs():
    text = (ROOT / "docs" / "PUBLISHING.md").read_text(encoding="utf-8")
    for needle in ("Trusted Publishing", "publish.yml", "pypi", "git tag v0.2.0",
                   "TWINE_USERNAME", "pip download"):
        assert needle in text, needle
