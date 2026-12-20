"""Repository metadata tests: CI workflows, publishing docs, packaging."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import llmimg

ROOT = Path(__file__).resolve().parent.parent


def test_pyproject_version_script_and_package_data():
    with (ROOT / "pyproject.toml").open("rb") as fh:
        cfg = tomllib.load(fh)
    assert cfg["project"]["name"] == "llmimg"
    assert cfg["project"]["scripts"]["llmimg"] == "llmimg.cli:main"
    assert cfg["project"]["scripts"]["llmimg-mcp"] == "llmimg.mcp_server:main"
    data = cfg["tool"]["setuptools"]["package-data"]["llmimg"]
    assert "web/*" in data and "py.typed" in data
    assert cfg["project"]["requires-python"] == ">=3.10"
    assert (ROOT / "llmimg" / "py.typed").is_file()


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


def test_format_spec_examples_and_sections():
    spec = (ROOT / "docs" / "FORMAT_SPEC.md").read_text(encoding="utf-8")
    for needle in (
        "version 1.1", "```ebnf", "document", "macro-ref", "Token cost",
        "strict=True", "validate()", "S:16x16|P:",
    ):
        assert needle in spec, needle
    examples = re.findall(r"^S:\d+x\d+\|P:[^\n]+$", spec, re.MULTILINE)
    assert len(examples) >= 5
    for text in examples:
        report = llmimg.validate(text)
        assert report.ok, (text[:60], report.errors)
        image = llmimg.decode(text, upscale=1, output_path=None, seed=7)
        assert image.size == (report.width, report.height)
        assert report.frames == 1 or report.frames >= 2
    assert any(llmimg.validate(t).frames >= 2 for t in examples)
    assert any(llmimg.validate(t).materials for t in examples)
    assert any(llmimg.validate(t).has_alpha for t in examples)
    assert any(llmimg.validate(t).macros for t in examples)


def test_russian_readme_and_skill_version():
    ru = (ROOT / "README.ru").read_text(encoding="utf-8")
    for needle in ("llmimg", "0.2.0", "llmimg web", "llmimg-mcp",
                   "docs/FORMAT_SPEC.md", "strict=True", "README.md"):
        assert needle in ru, needle
    skill = (ROOT / ".opencode" / "skills" / "llimage" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    assert "0.2.0" in skill and "strict=True" in skill and "Format 1.1" in skill
