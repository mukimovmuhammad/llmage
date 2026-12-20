"""Core tests for llmimg (pytest)."""

import re

import numpy as np
import pytest
from PIL import Image

import llmimg
from llmimg.prompts import LANDSCAPE_EXAMPLE, TREE_EXAMPLE


def _gradient_image(w: int = 64, h: int = 48) -> Image.Image:
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    for y in range(h):
        t = y / max(1, h - 1)
        arr[y, :, 0] = int(40 + 180 * t)
        arr[y, :, 1] = int(90 + 120 * (1 - t))
        arr[y, :, 2] = int(200 - 100 * t)
    return Image.fromarray(arr)


def _two_tone_image(w: int = 16, h: int = 16) -> Image.Image:
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    arr[:, : w // 2] = (255, 0, 0)
    arr[:, w // 2 :] = (0, 0, 255)
    return Image.fromarray(arr)


def _textured_image(w: int = 64, h: int = 48) -> Image.Image:
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    for y in range(h):  # smooth gradient background
        t = y / max(1, h - 1)
        arr[y, :] = (int(40 + 180 * t), int(90 + 120 * (1 - t)), int(200 - 100 * t))
    rng = np.random.default_rng(3)  # noisy block → star(*) region
    arr[h // 4 : 3 * h // 4, w // 4 : 3 * w // 4] = rng.integers(
        0, 256, (h // 2, w // 2, 3)
    )
    return Image.fromarray(arr)


def _split(data: str):
    s, p, d = data.split("|", 2)
    return s, p, d


def _unique_colors(im: Image.Image) -> int:
    colors = im.convert("RGB").getcolors(maxcolors=1 << 20)
    return len(colors) if colors else (1 << 20)


def _check_canonical(data: str):
    """Validate row count, count sums, defined letters and comma separators."""
    s, p, d = _split(data)
    m = re.fullmatch(r"S:(\d+)x(\d+)", s)
    assert m, s
    w, h = int(m.group(1)), int(m.group(2))
    letters = set()
    for item in (p[2:] if p.startswith("P:") else p).split(","):
        letter, color = item.split("=")
        assert len(letter) == 1 and re.fullmatch(r"#[0-9a-fA-F]{6}", color), item
        letters.add(letter)
    rows = d.split("/")
    assert len(rows) == h, f"{len(rows)} rows != {h}"
    for row in rows:
        total = 0
        for run in row.split(","):
            rm = re.fullmatch(r"(\d+)([a-zA-Z])([*~]?)", run)
            assert rm, f"bad run {run!r}"
            total += int(rm.group(1))
            assert rm.group(2) in letters, f"undefined letter {rm.group(2)!r}"
        assert total == w, f"row sum {total} != {w}"
    return w, h


# ---------------------------------------------------------------------------
# API basics
# ---------------------------------------------------------------------------

def test_version():
    assert llmimg.__version__ == "0.1.2"


def test_roundtrip_shape_and_palette():
    img = _gradient_image()
    data = llmimg.encode(img, size=(32, 24), colors=12)
    assert data.startswith("S:32x24|P:")
    result = llmimg.decode(data, upscale=4, output_path=None)
    assert result.size == (32 * 4, 24 * 4)
    assert result.mode == "RGB"


def test_encode_save_to_file(tmp_path):
    img = _gradient_image()
    out = tmp_path / "x.llmage"
    text = llmimg.encode(img, size=(16, 16), colors=8, save_to=out)
    assert out.read_text(encoding="utf-8") == text
    assert text.startswith("S:16x16|P:")


def test_decode_accepts_path(tmp_path):
    img = _gradient_image()
    out = tmp_path / "x.llmage"
    llmimg.encode(img, size=(16, 16), colors=8, save_to=out)
    result = llmimg.decode(out, upscale=2, output_path=None)
    assert result.size == (32, 32)


def test_decode_accepts_bytes():
    data = b"S:2x2|P:a=#00ff00|2a/2a"
    result = llmimg.decode(data, upscale=3, output_path=None)
    assert result.size == (6, 6)
    assert result.getpixel((3, 3)) == (0, 255, 0)


def test_decode_writes_output_file(tmp_path):
    path = tmp_path / "out.png"
    im = llmimg.decode("S:2x2|P:a=#00ff00|2a/2a", upscale=2, output_path=path)
    assert path.is_file()
    assert Image.open(path).size == im.size == (4, 4)


def test_encode_validation():
    img = _gradient_image()
    with pytest.raises(ValueError):
        llmimg.encode(img, size=(0, 10))
    with pytest.raises(ValueError):
        llmimg.encode(img, colors=0)


def test_encode_more_colors_than_unique():
    """Requesting more colours than the image has must not crash (0.1.2 fix)."""
    img = Image.new("RGB", (8, 8), (10, 20, 30))
    data = llmimg.encode(img, size=(4, 4), colors=16)
    assert data.startswith("S:4x4|P:")
    im = llmimg.decode(data, upscale=1, output_path=None)
    assert im.getpixel((2, 2)) == (10, 20, 30)


def test_decode_single_color_palette():
    s = "S:8x8|P:a=#ff0000|8a/8a/8a/8a/8a/8a/8a/8a"
    result = llmimg.decode(s, upscale=2, output_path=None)
    assert result.size == (16, 16)
    assert llmimg.decode(s, upscale=1, output_path=None).getpixel((4, 4)) == (255, 0, 0)


def test_decode_grid_limits_and_bad_palette():
    with pytest.raises(llmimg.LlmageParseError):
        llmimg.decode("S:5000x1|P:a=#000000|5000a", upscale=1, output_path=None)
    with pytest.raises(llmimg.LlmageParseError):
        llmimg.decode("S:2x2|P:nothing|2a/2a", upscale=1, output_path=None)


# ---------------------------------------------------------------------------
# Regression tests for the 0.1.2 bug fixes
# ---------------------------------------------------------------------------

def test_glued_runs_decode_correctly():
    """Runs written back-to-back (no comma) must decode as separate runs."""
    im = llmimg.decode("S:8x1|P:a=#ff0000,b=#00ff00|4a4b", upscale=1, output_path=None)
    px = [im.getpixel((x, 0)) for x in range(8)]
    assert px[:4] == [(255, 0, 0)] * 4
    assert px[4:] == [(0, 255, 0)] * 4


def test_reversed_runs_are_still_repaired():
    """A model writing ``a4`` instead of ``4a`` is still tolerated."""
    im = llmimg.decode("S:8x1|P:a=#ff0000,b=#00ff00|a4b4", upscale=1, output_path=None)
    px = [im.getpixel((x, 0)) for x in range(8)]
    assert px[:4] == [(255, 0, 0)] * 4
    assert px[4:] == [(0, 255, 0)] * 4


def test_mixed_reversed_and_normal_runs():
    im = llmimg.decode("S:8x1|P:a=#ff0000,b=#00ff00|4a,b4", upscale=1, output_path=None)
    px = [im.getpixel((x, 0)) for x in range(8)]
    assert px[:4] == [(255, 0, 0)] * 4
    assert px[4:] == [(0, 255, 0)] * 4


def test_encode_emits_comma_separated_runs():
    data = llmimg.encode(_two_tone_image(), size=(8, 8), colors=4)
    w, h = _check_canonical(data)
    assert (w, h) == (8, 8)
    _, _, d = _split(data)
    assert all("," in row for row in d.split("/"))


def test_encode_decode_roundtrip_keeps_layout():
    data = llmimg.encode(_two_tone_image(), size=(8, 8), colors=2)
    out = llmimg.decode(data, upscale=1, output_path=None)
    left = out.getpixel((1, 4))
    right = out.getpixel((6, 4))
    assert left[0] > 150 and left[2] < 100   # red-ish left half
    assert right[2] > 150 and right[0] < 100  # blue-ish right half


# ---------------------------------------------------------------------------
# Fault-tolerance rules
# ---------------------------------------------------------------------------

def test_multiline_pretty_format_is_tolerated():
    """Newlines/indentation inside S|P|D sections must be ignored."""
    pretty = """S:4x2
| P:
    a=#ff0000, b=#00ff00
| D:
    2a, 2b /
    4b
"""
    im = llmimg.decode(pretty, upscale=1, output_path=None)
    assert [im.getpixel((x, 0)) for x in range(4)] == [
        (255, 0, 0),
        (255, 0, 0),
        (0, 255, 0),
        (0, 255, 0),
    ]
    assert [im.getpixel((x, 1)) for x in range(4)] == [(0, 255, 0)] * 4


def test_decode_tolerates_wrong_width():
    data = llmimg.encode(_gradient_image(), size=(16, 16), colors=8)
    s, p, d = _split(data)
    rows = d.split("/")
    rows[0] = rows[0] + ",1a"  # 17 px → must be trimmed to 16
    result = llmimg.decode(f"{s}|{p}|" + "/".join(rows), upscale=2, output_path=None)
    assert result.size == (32, 32)


def test_decode_pads_short_rows():
    im = llmimg.decode("S:4x2|P:a=#ff0000,b=#00ff00|3a/4b", upscale=1, output_path=None)
    assert [im.getpixel((x, 0)) for x in range(4)] == [(255, 0, 0)] * 4
    assert [im.getpixel((x, 1)) for x in range(4)] == [(0, 255, 0)] * 4


def test_decode_fills_missing_rows():
    im = llmimg.decode("S:2x3|P:a=#ff0000,b=#00ff00|2a", upscale=1, output_path=None)
    assert im.size == (2, 3)
    for y in range(3):
        assert [im.getpixel((x, y)) for x in range(2)] == [(255, 0, 0)] * 2


def test_decode_ignores_extra_rows():
    im = llmimg.decode("S:2x1|P:a=#ff0000|2a/2a/2a", upscale=1, output_path=None)
    assert im.size == (2, 1)


def test_decode_tolerates_unknown_letters_and_space():
    data = llmimg.encode(_gradient_image(), size=(16, 16), colors=8)
    broken = data.replace("|", " | ").replace("a", "Q", 3)
    result = llmimg.decode(broken, upscale=2, output_path=None)
    assert result.size == (32, 32)


def test_decode_seed_is_reproducible():
    data = llmimg.encode(_textured_image(), size=(32, 24), colors=12)
    a = llmimg.decode(data, upscale=4, output_path=None, seed=42)
    b = llmimg.decode(data, upscale=4, output_path=None, seed=42)
    c = llmimg.decode(data, upscale=4, output_path=None, seed=7)
    assert np.array_equal(np.asarray(a), np.asarray(b))
    # different seeds → (almost surely) different texture
    assert not np.array_equal(np.asarray(a), np.asarray(c))


# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------

def test_prompt_contains_examples_and_format():
    p = llmimg.get_prompt("realistic")
    assert "S:16x16" in p and "S:24x12" in p
    assert "llmage" in p.lower()
    assert "P:" in p
    assert "comma" in p.lower()


def test_prompt_examples_are_canonical_and_render():
    for data in (TREE_EXAMPLE, LANDSCAPE_EXAMPLE):
        w, h = _check_canonical(data)
        im = llmimg.decode(data, upscale=1, output_path=None)
        assert im.size == (w, h)
        assert _unique_colors(im) > 1


def test_get_prompt_extra_styles():
    for style in ("watercolor", "cartoon", "fantasy", "vaporwave", "3d_render"):
        p = llmimg.get_prompt(style)
        assert "llmage" in p.lower()
        assert p.startswith("You are an expert")
