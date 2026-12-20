"""Tests for the universal @llimage skill (OpenCode + any other AI)."""

from __future__ import annotations

import re
from pathlib import Path

import llmimg

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / ".opencode" / "skills" / "llimage" / "SKILL.md"


def test_skill_frontmatter_and_universal_prompt():
    text = SKILL.read_text(encoding="utf-8")
    assert text.startswith("---\n")
    frontmatter = text.split("---", 2)[1]
    assert "name: llimage" in frontmatter
    assert "@llimage" in frontmatter
    assert "Universal prompt" in text
    assert "img.llmage" in text


def test_skill_examples_render():
    text = SKILL.read_text(encoding="utf-8")
    examples = re.findall(r"^S:\d+x\d+\|P:[^\n]+$", text, re.MULTILINE)
    assert len(examples) >= 2, "skill should contain the verified tree + landscape examples"
    for data in examples:
        im = llmimg.decode(data, upscale=1, output_path=None)
        assert im.size[0] > 1 and im.size[1] > 1
        assert len(im.getcolors(maxcolors=1 << 20) or []) > 1
