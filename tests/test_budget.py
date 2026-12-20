"""Tests for budget-aware encoding: encode(max_chars=...)."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

import llmimg

ROOT = Path(__file__).resolve().parent.parent


def _detailed_image(w: int = 160, h: int = 120) -> Image.Image:
    rng = np.random.default_rng(4)
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    for y in range(h):
        t = y / (h - 1)
        arr[y, :] = (int(30 + 200 * t), int(150 - 80 * t), int(230 - 150 * t))
    arr[h // 4 : 3 * h // 4, w // 4 : 3 * w // 4] = rng.integers(
        0, 256, (h // 2, w // 2, 3), dtype=np.uint8
    )
    return Image.fromarray(arr)


def _grid(data: str) -> tuple[int, int]:
    m = re.match(r"S:(\d+)x(\d+)\|", data)
    assert m, data[:40]
    return int(m.group(1)), int(m.group(2))


@pytest.mark.parametrize("budget", [250, 400, 800, 1600, 3200])
def test_max_chars_fits_and_is_valid(budget):
    data = llmimg.encode(_detailed_image(), size=(64, 48), colors=16, max_chars=budget)
    assert len(data) <= budget
    assert llmimg.validate(data).ok
    w, h = _grid(data)
    assert 1 <= w <= 64 and 1 <= h <= 48
    im = llmimg.decode(data, upscale=2, output_path=None, seed=1)
    assert im.size == (w * 2, h * 2)


def test_max_chars_grows_detail_with_budget():
    img = _detailed_image()
    small = llmimg.encode(img, size=(64, 48), colors=16, max_chars=250)
    medium = llmimg.encode(img, size=(64, 48), colors=16, max_chars=700)
    large = llmimg.encode(img, size=(64, 48), colors=16, max_chars=2500)
    assert len(small) <= 250 and len(medium) <= 700 and len(large) <= 2500
    sw, sh = _grid(small)
    mw, mh = _grid(medium)
    lw, lh = _grid(large)
    assert sw * sh <= mw * mh <= lw * lh
    assert sw * sh < lw * lh  # the budget actually changes detail


def test_max_chars_preserves_aspect_and_is_deterministic():
    img = _detailed_image(192, 48)
    a = llmimg.encode(img, size=(64, 16), max_chars=500)
    b = llmimg.encode(img, size=(64, 16), max_chars=500)
    assert a == b
    w, h = _grid(a)
    assert w >= 4 * h  # 64:16 aspect stays wide
    assert len(a) <= 500


def test_max_chars_tiny_budget_falls_back_to_one_colour():
    img = Image.new("RGB", (32, 32), (10, 120, 200))
    data = llmimg.encode(img, size=(16, 16), colors=8, max_chars=40)
    assert len(data) <= 40
    assert llmimg.validate(data).ok
    assert llmimg.decode(data, upscale=1, output_path=None).getpixel((0, 0)) == (10, 120, 200)


def test_max_chars_errors():
    img = _detailed_image(48, 32)
    with pytest.raises(ValueError, match="cannot fit"):
        llmimg.encode(img, size=(16, 16), max_chars=10)
    with pytest.raises(ValueError, match="max_chars"):
        llmimg.encode(img, max_chars=0)
    with pytest.raises(ValueError, match="max_chars"):
        llmimg.encode(img, max_chars=-5)


def test_cli_encode_max_chars(tmp_path):
    src = tmp_path / "in.png"
    _detailed_image().save(src)
    out = tmp_path / "out.llmage"
    r = subprocess.run(
        [
            sys.executable, "-X", "utf8", "-m", "llmimg", "encode", str(src),
            "-o", str(out), "--max-chars", "350",
        ],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
    )
    assert r.returncode == 0, r.stderr
    text = out.read_text(encoding="utf-8")
    assert len(text) <= 350
    assert llmimg.validate(text).ok

    r = subprocess.run(
        [
            sys.executable, "-X", "utf8", "-m", "llmimg", "encode", str(src),
            "-o", str(out), "--max-chars", "5",
        ],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
    )
    assert r.returncode == 1
    assert "cannot fit" in r.stderr
