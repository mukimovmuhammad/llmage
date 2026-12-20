"""Deterministic fuzz tests for the tolerant parser and strict decoding."""

from __future__ import annotations

import random
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

import llmimg
from llmimg.format import LlmageParseError
from llmimg.prompts import TREE_EXAMPLE

ROOT = Path(__file__).resolve().parent.parent
ALPHABET = "SPDR:0123456789abcdefABCDEF#|/,;*~@=+-_. \n\txyz!?[](){}"


def _random_doc(rng: random.Random) -> str:
    """Mostly structured .llmage-like text with random mutations."""
    if rng.random() < 0.65:
        w, h = rng.randint(1, 8), rng.randint(1, 6)
        letters = list("abc")[: rng.randint(1, 3)]
        palette = ",".join(
            f"{lt}=#{rng.choice(['f00', 'ff0000', '00ff0080', '123456'])}"
            for lt in letters
        )
        rows = []
        for _ in range(h):
            runs = []
            for _ in range(rng.randint(0, 4)):
                letter = rng.choice(letters + ["z", "!"])
                mod = rng.choice(["", "", "*", "~", "*g", "*~", "*g~", "**", "*f*"])
                runs.append(f"{rng.randint(0, 4)}{letter}{mod}")
            rows.append(",".join(runs))
        text = f"S:{w}x{h}|P:{palette}|" + "/".join(rows)
        if rng.random() < 0.2:
            text += "|R:m=" + rng.choice(["2a", "2a,2b", "0a", "@m", "2z"])
        if rng.random() < 0.2:
            text = text.replace("|", "\n| ", 1)
        for _ in range(rng.randint(0, 5)):
            pos = rng.randrange(len(text) + 1)
            if rng.random() < 0.5:
                text = text[:pos] + rng.choice(ALPHABET) + text[pos:]
            else:
                text = text[:pos] + text[pos + 1:]
        return text
    return "".join(rng.choice(ALPHABET) for _ in range(rng.randint(0, 100)))


def _random_valid_doc(rng: random.Random) -> str:
    """Generate a structurally valid document (warnings are allowed)."""
    w, h = rng.randint(1, 8), rng.randint(1, 6)
    letters = list("abc")[: rng.randint(1, 3)]
    palette = ",".join(
        f"{letter}=#{rng.choice(['f00', 'ff0000', '00ff0080', '123456'])}"
        for letter in letters
    )
    rows = []
    for _ in range(h):
        remaining = w
        runs = []
        while remaining:
            count = rng.randint(1, remaining)
            mod = rng.choice(["", "", "*", "~", "*g", "*f", "*~", "*g~"])
            runs.append(f"{count}{rng.choice(letters)}{mod}")
            remaining -= count
        rows.append(",".join(runs))
    return f"S:{w}x{h}|P:{palette}|" + "/".join(rows)


def _run_cli(*args: str):
    return subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "llmimg", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_fuzz_validate_and_decode_are_stable():
    rng = random.Random(20261220)
    for _ in range(120):
        text = _random_doc(rng)
        report = llmimg.validate(text)
        assert report.chars == len(text.strip())
        assert report.ok is (not report.errors)
        assert len(report.errors) <= 101
        assert llmimg.validate(text).to_dict() == report.to_dict()

        try:
            image = llmimg.decode(text, upscale=1, output_path=None, seed=0)
        except (LlmageParseError, ValueError):
            continue
        assert isinstance(image, Image.Image)
        assert image.size[0] > 0 and image.size[1] > 0


def test_fuzz_normalize_roundtrip_for_valid_documents():
    rng = random.Random(7)
    valid = 0
    for _ in range(120):
        text = _random_valid_doc(rng)
        report = llmimg.validate(text)
        assert report.ok, (text, report.errors)
        valid += 1
        canonical = llmimg.normalize(text)
        assert "\n" not in canonical
        again = llmimg.validate(canonical)
        assert again.ok, (text, canonical, again.errors)
        assert canonical == llmimg.normalize(canonical)
        assert (again.width, again.height) == (report.width, report.height)

        a = llmimg.decode(text, upscale=1, output_path=None, seed=3).convert("RGBA")
        b = llmimg.decode(canonical, upscale=1, output_path=None, seed=3).convert("RGBA")
        assert np.array_equal(np.asarray(a), np.asarray(b))
    assert valid >= 5, "fuzzer did not produce enough valid documents"


def test_strict_decode_rejects_invalid_and_keeps_tolerant_mode():
    invalid = [
        ("S:4x1|P:a=#ff0000|a4", "reversed run"),
        ("S:4x1|P:a=#ff0000|4z", "undefined palette letter"),
        ("S:4x1|P:a=#ff0000|4a,", "trailing comma"),
        ("S:4x2|P:a=#ff0000|4a", "expected 2 rows"),
        ("S:4x1|P:a=#ff0000|2a,2b", "undefined palette letter"),
        ("S:4x1|P:a=#ff0000|4a|R:m=2a;m=2a", "duplicate macro"),
    ]
    for text, needle in invalid:
        assert not llmimg.validate(text).ok
        with pytest.raises(LlmageParseError) as excinfo:
            llmimg.decode(text, upscale=1, output_path=None, strict=True)
        assert "invalid .llmage" in str(excinfo.value)
        assert needle in str(excinfo.value)
        # the default tolerant mode still renders repairable documents
        assert isinstance(
            llmimg.decode(text, upscale=1, output_path=None, seed=1), Image.Image
        )


def test_strict_decode_accepts_warnings_and_valid_frames(tmp_path):
    warnings_only = [
        "S:2x1|P:a=#fff|2a",
        "S:2x1|P:a=#ff0000ff|2a",
        "S:2x1|a=#ff0000|2a",
        "S:2x1|P:a=#ff0000|2a|R:m=2a",
    ]
    for text in warnings_only:
        report = llmimg.validate(text)
        assert report.ok and report.warnings
        image = llmimg.decode(text, upscale=1, output_path=None, seed=1, strict=True)
        assert image.size == (report.width, report.height)

    frames = "S:4x2|P:a=#ff0000,b=#0000ff|4a/4a;4b/4b"
    assert llmimg.decode(frames, upscale=1, output_path=None, strict=True).getpixel(
        (0, 0)
    ) == (255, 0, 0)
    last = llmimg.decode(
        frames, upscale=1, output_path=None, frame=-1, strict=True
    )
    assert last.getpixel((0, 0)) == (0, 0, 255)
    assert len(
        llmimg.decode_animation(frames, upscale=1, strict=True)
    ) == 2
    with pytest.raises(LlmageParseError):
        llmimg.decode_animation("S:4x1|P:a=#ff0000|a4", strict=True)

    bad_out = tmp_path / "bad.png"
    with pytest.raises(LlmageParseError):
        llmimg.decode(
            "S:4x1|P:a=#ff0000|a4", upscale=1, output_path=bad_out, strict=True
        )
    assert not bad_out.exists()
    good_out = tmp_path / "good.png"
    image = llmimg.decode(
        TREE_EXAMPLE, upscale=1, output_path=good_out, seed=7, strict=True
    )
    assert good_out.is_file() and image.size == (16, 16)


def test_strict_decode_error_is_truncated_for_many_errors():
    text = "S:4x1|P:a=#ff0000|" + "!" * 300
    with pytest.raises(LlmageParseError) as excinfo:
        llmimg.decode(text, upscale=1, output_path=None, strict=True)
    message = str(excinfo.value)
    assert "invalid .llmage" in message and "and" in message and "more" in message


def test_strict_cli_flag(tmp_path):
    bad = tmp_path / "bad.llmage"
    bad.write_text("S:4x1|P:a=#ff0000|a4", encoding="utf-8")
    tolerant = tmp_path / "tolerant.png"
    r = _run_cli("decode", str(bad), "-o", str(tolerant), "--upscale", "1")
    assert r.returncode == 0, r.stderr
    assert tolerant.is_file()

    strict = tmp_path / "strict.png"
    r = _run_cli("decode", str(bad), "-o", str(strict), "--upscale", "1", "--strict")
    assert r.returncode == 1
    assert "invalid .llmage" in r.stderr and "reversed run" in r.stderr
    assert not strict.exists()

    good = tmp_path / "good.llmage"
    good.write_text(TREE_EXAMPLE, encoding="utf-8")
    out = tmp_path / "good.png"
    r = _run_cli(
        "decode", str(good), "-o", str(out), "--upscale", "1", "--strict"
    )
    assert r.returncode == 0, r.stderr
    assert Image.open(out).size == (16, 16)


def test_fuzz_strict_decode_matches_validation():
    rng = random.Random(99)
    for _ in range(80):
        text = _random_doc(rng)
        report = llmimg.validate(text)
        try:
            image = llmimg.decode(
                text, upscale=1, output_path=None, seed=1, strict=True
            )
        except LlmageParseError:
            assert not report.ok
        else:
            assert report.ok
            assert image.size == (report.width, report.height)
