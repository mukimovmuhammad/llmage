"""Tests for validate(), normalize() and the command-line interface."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

import llmimg
from llmimg.prompts import LANDSCAPE_EXAMPLE, TREE_EXAMPLE

ROOT = Path(__file__).resolve().parent.parent


def _run_cli(*args: str, input_text: str | None = None):
    return subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "llmimg", *args],
        cwd=ROOT,
        input=input_text,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def _solid_image(w: int = 24, h: int = 16) -> Image.Image:
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    arr[:, : w // 2] = (220, 40, 40)
    arr[:, w // 2 :] = (30, 60, 200)
    arr[: h // 3, :] = (240, 220, 80)
    return Image.fromarray(arr)


# ---------------------------------------------------------------------------
# validate()
# ---------------------------------------------------------------------------

def test_validate_canonical_examples():
    for data in (TREE_EXAMPLE, LANDSCAPE_EXAMPLE):
        report = llmimg.validate(data)
        assert report.ok and bool(report) is True
        assert report.errors == [] and report.warnings == []
        assert (report.width, report.height) in ((16, 16), (24, 12))
        assert report.rows == report.height
        assert report.runs > 0
        assert report.chars == len(data)
        assert "OK" in report.summary()
        assert report.to_dict()["width"] == report.width


def test_normalize_examples_are_already_canonical():
    assert llmimg.normalize(TREE_EXAMPLE) == TREE_EXAMPLE
    assert llmimg.normalize(LANDSCAPE_EXAMPLE) == LANDSCAPE_EXAMPLE


@pytest.mark.parametrize(
    ("data", "needle"),
    [
        ("S:8x1|P:a=#ff0000,b=#00ff00|4a4b", "missing comma"),
        ("S:8x1|P:a=#ff0000,b=#00ff00|a4b4", "reversed run"),
        ("S:4x2|P:a=#ff0000|2a/2a/2a", "expected 2 rows, got 3"),
        ("S:4x2|P:a=#ff0000|2a/2a", "width 2 != 4"),
        ("S:4x1|P:a=#ff0000|4z", "undefined palette letter"),
        ("S:2x1|P:a=#zzzzzz|2a", "invalid colour"),
        ("S:0x2|P:a=#000|", "unsupported size"),
        ("2a/2a", "three '|'-separated sections"),
        ("S:2x1|P:a=#ff0000|2a,", "trailing comma"),
        ("S:2x1|P:a=#ff0000|0a,2a", "zero count"),
        ("S:2x1|P:a=#ff0000|2a*~", "unexpected character"),
        ("S:2x1|P:a=#ff0000|,2a", "empty run"),
    ],
)
def test_validate_detects_errors(data, needle):
    report = llmimg.validate(data)
    assert not report.ok
    assert any(needle in e for e in report.errors), report.errors
    assert "FAIL" in report.summary() or "INVALID" in report.summary()


def test_validate_warnings_do_not_fail():
    report = llmimg.validate("S:2x1|P:a=#fff,b=#000000|2a")
    assert report.ok
    assert any("unused palette letters: b" in w for w in report.warnings)
    assert any("3-digit hex" in w for w in report.warnings)
    no_prefix = llmimg.validate("S:2x1|a=#ff0000|2a")
    assert no_prefix.ok
    assert any("P:' prefix" in w for w in no_prefix.warnings)


def test_validate_caps_error_list():
    report = llmimg.validate("S:64x1|P:a=#ff0000|" + "!" * 300)
    assert not report.ok
    assert len(report.errors) <= 102
    assert any("truncated" in e for e in report.errors)


# ---------------------------------------------------------------------------
# normalize()
# ---------------------------------------------------------------------------

def test_normalize_repairs_glued_reversed_and_trims_palette():
    glued = llmimg.normalize("S:8x1|P:a=#ff0000,b=#00ff00,c=#0000ff|4a4b")
    assert glued == "S:8x1|P:a=#ff0000,b=#00ff00|4a,4b"
    reversed_ = llmimg.normalize("S:8x1|P:a=#ff0000,b=#00ff00|a4b4")
    assert reversed_ == glued
    assert llmimg.validate(glued).ok


def test_normalize_pads_rows_and_fills_missing():
    short = llmimg.normalize("S:4x2|P:a=#ff0000,b=#00ff00|3a/4b")
    assert short == "S:4x2|P:a=#ff0000,b=#00ff00|4a/4b"
    missing = llmimg.normalize("S:2x3|P:a=#ff0000|2a")
    assert missing == "S:2x3|P:a=#ff0000|2a/2a/2a"


def test_normalize_multiline_img_file_keeps_pixels():
    text = (ROOT / "img.llmage").read_text(encoding="utf-8")
    canonical = llmimg.normalize(text)
    assert "\n" not in canonical
    a = llmimg.decode(text, upscale=1, output_path=None, seed=7)
    b = llmimg.decode(canonical, upscale=1, output_path=None, seed=7)
    assert np.array_equal(np.asarray(a), np.asarray(b))


def test_normalize_bad_header_raises():
    with pytest.raises(llmimg.LlmageParseError):
        llmimg.normalize("not an llimage payload")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def test_cli_roundtrip_encode_decode_validate_info(tmp_path):
    src = tmp_path / "src.png"
    _solid_image().save(src)
    llm = tmp_path / "src.llmage"

    r = _run_cli("encode", str(src), "-o", str(llm), "--size", "16x12", "--colors", "6")
    assert r.returncode == 0, r.stderr
    assert "wrote" in r.stdout and llm.is_file()
    assert llm.read_text(encoding="utf-8").startswith("S:16x12|P:")

    r = _run_cli("validate", str(llm))
    assert r.returncode == 0, r.stdout
    assert "OK" in r.stdout

    r = _run_cli("validate", str(llm), "--json")
    payload = json.loads(r.stdout)
    assert payload[0]["ok"] is True and payload[0]["width"] == 16

    r = _run_cli("info", str(llm))
    assert r.returncode == 0 and "grid:     16x12" in r.stdout

    out = tmp_path / "out.png"
    r = _run_cli("decode", str(llm), "-o", str(out), "--upscale", "2", "--seed", "3")
    assert r.returncode == 0, r.stderr
    assert Image.open(out).size == (32, 24)


def test_cli_validate_reports_broken_file(tmp_path):
    bad = tmp_path / "bad.llmage"
    bad.write_text("S:4x1|P:a=#ff0000|2a", encoding="utf-8")
    r = _run_cli("validate", str(bad))
    assert r.returncode == 1
    assert "FAIL" in r.stdout and "width 2 != 4" in r.stdout


def test_cli_normalize_stdin_and_check():
    r = _run_cli("normalize", "-", input_text="S:8x1|P:a=#ff0000,b=#00ff00|4a4b")
    assert r.returncode == 0
    assert r.stdout.strip() == "S:8x1|P:a=#ff0000,b=#00ff00|4a,4b"

    r = _run_cli("normalize", "-", "--check", input_text="S:8x1|P:a=#ff0000,b=#00ff00|4a4b")
    assert r.returncode == 1 and "not canonical" in r.stderr

    r = _run_cli("normalize", "-", "--check", input_text=TREE_EXAMPLE)
    assert r.returncode == 0


def test_cli_prompt_and_version(tmp_path):
    out = tmp_path / "prompt.txt"
    r = _run_cli("prompt", "--style", "anime", "-o", str(out))
    assert r.returncode == 0
    text = out.read_text(encoding="utf-8")
    assert "anime style" in text and "S:16x16" in text

    r = _run_cli("--version")
    assert r.returncode == 0 and "0.2.0" in r.stdout
