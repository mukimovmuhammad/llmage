"""Artwork tests: create pictures, render them and verify they actually work.

Covers the "photo creation + verification" workflow:
- every gallery ``.llmage`` is structurally valid and renders to the checked-in PNG;
- generators deterministically recreate the gallery (text + pixels);
- a synthetic photo survives ``encode -> .llmage -> decode -> PNG`` round-trip.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

import llmimg

ROOT = Path(__file__).resolve().parent.parent
GALLERY = ROOT / "examples" / "gallery"
GENERATORS = ROOT / "examples" / "generators"

ARTWORKS = {
    "cat": {
        "size": (512, 512),
        "colors": [
            (246, 169, 74),   # ginger fur
            (102, 187, 106),  # green eyes
            (255, 138, 128),  # pink nose / inner ears
            (62, 39, 35),     # pupils / whiskers
            (255, 230, 199),  # cream muzzle
            (207, 232, 247),  # background
        ],
    },
    "house": {
        "size": (512, 512),
        "colors": [
            (176, 58, 46),    # roof
            (245, 230, 200),  # wall
            (109, 76, 65),    # door
            (142, 202, 230),  # sky
            (141, 110, 99),   # chimney
            (207, 207, 207),  # path
        ],
    },
    "tree": {
        "size": (512, 512),
        "colors": [
            (142, 202, 230),  # sky
            (124, 179, 66),   # light leaves
            (47, 93, 46),     # dark leaves
            (78, 52, 46),     # trunk
            (76, 175, 80),    # grass
        ],
    },
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load_text(name: str) -> str:
    return (GALLERY / f"{name}.llmage").read_text(encoding="utf-8").strip()


def _validate_llmage(data: str, expected_size: tuple[int, int] | None = None):
    s, p, d = data.split("|", 2)
    m = re.fullmatch(r"S:(\d+)x(\d+)", s)
    assert m, f"bad size section: {s!r}"
    w, h = int(m.group(1)), int(m.group(2))
    if expected_size is not None:
        assert (w, h) == expected_size

    palette = {}
    for item in (p[2:] if p.startswith("P:") else p).split(","):
        letter, color = item.split("=")
        assert len(letter) == 1, f"bad palette letter: {letter!r}"
        assert re.fullmatch(r"#[0-9a-fA-F]{6}", color), f"bad hex color: {color!r}"
        palette[letter] = tuple(int(color[i : i + 2], 16) for i in (1, 3, 5))

    rows = d.split("/")
    assert len(rows) == h, f"expected {h} rows, got {len(rows)}"
    for row in rows:
        total = 0
        for run in row.split(","):
            rm = re.fullmatch(r"(\d+)([a-zA-Z])([*~]?)", run)
            assert rm, f"bad run {run!r} (runs must be comma-separated)"
            total += int(rm.group(1))
            assert rm.group(2) in palette, f"undefined letter {rm.group(2)!r}"
        assert total == w, f"row sum {total} != width {w}"
    return w, h, palette, rows


def _has_color(im: Image.Image, rgb: tuple[int, int, int], tol: int = 8) -> bool:
    arr = np.asarray(im.convert("RGB"), dtype=np.int16)
    dist = np.abs(arr - np.array(rgb, dtype=np.int16)).max(axis=2)
    return bool((dist <= tol).any())


def _unique_colors(im: Image.Image) -> int:
    colors = im.convert("RGB").getcolors(maxcolors=1 << 20)
    return len(colors) if colors else (1 << 20)


def _load_generator(name: str):
    path = GENERATORS / f"make_{name}.py"
    spec = importlib.util.spec_from_file_location(f"_gen_{name}", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def _patch_color(im: Image.Image, x: int, y: int, r: int = 5) -> tuple[int, int, int]:
    arr = np.asarray(im.convert("RGB"))
    patch = arr[max(0, y - r) : y + r + 1, max(0, x - r) : x + r + 1]
    med = np.median(patch.reshape(-1, 3), axis=0)
    return tuple(int(round(v)) for v in med)


def _near(a, b, tol: int = 45) -> bool:
    return max(abs(int(a[i]) - int(b[i])) for i in range(3)) <= tol


def assert_images_close(
    a: Image.Image,
    b: Image.Image,
    max_mean: float = 0.6,
    max_diff: int = 10,
) -> None:
    """Compare two rendered images with a small cross-platform tolerance.

    ``Image.resize(BICUBIC)`` can differ by 1–3 RGB levels between Pillow
    builds/platforms (e.g. macOS arm64 vs x86_64), so checked-in reference
    PNGs are compared statistically: the mean channel difference must be tiny
    and no single pixel may differ wildly. Real rendering bugs (wrong palette,
    shifted rows, broken textures) fail this easily.
    """
    aa = np.asarray(a.convert("RGB")).astype(np.int16)
    bb = np.asarray(b.convert("RGB")).astype(np.int16)
    assert aa.shape == bb.shape, f"shape mismatch {aa.shape} != {bb.shape}"
    diff = np.abs(aa - bb)
    assert diff.mean() <= max_mean, f"mean pixel diff {diff.mean():.4f} > {max_mean}"
    assert diff.max() <= max_diff, f"max pixel diff {diff.max()} > {max_diff}"


# ---------------------------------------------------------------------------
# Gallery artwork: structure, rendering, checked-in PNG
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name", sorted(ARTWORKS))
def test_gallery_structure(name):
    _validate_llmage(_load_text(name), (64, 64))


@pytest.mark.parametrize("name", sorted(ARTWORKS))
def test_gallery_renders_not_flat(name):
    spec = ARTWORKS[name]
    im = llmimg.decode(_load_text(name), upscale=8, output_path=None, seed=7)
    assert im.size == spec["size"]
    assert _unique_colors(im) > 200, f"{name}: render looks flat"
    for rgb in spec["colors"]:
        assert _has_color(im, rgb), f"{name}: missing colour {rgb}"


@pytest.mark.parametrize("name", sorted(ARTWORKS))
def test_gallery_png_matches_decode(name):
    png = Image.open(GALLERY / f"{name}.png").convert("RGB")
    im = llmimg.decode(_load_text(name), upscale=8, output_path=None, seed=7)
    assert png.size == im.size == ARTWORKS[name]["size"]
    assert np.array_equal(np.asarray(png), np.asarray(im))


@pytest.mark.parametrize("name", sorted(ARTWORKS))
def test_generator_recreates_gallery(name, tmp_path):
    mod = _load_generator(name)
    llm = mod.build(tmp_path)
    assert llm == _load_text(name)
    assert (tmp_path / f"{name}.llmage").read_text(encoding="utf-8") == llm
    gen_png = Image.open(tmp_path / f"{name}.png").convert("RGB")
    ref_png = Image.open(GALLERY / f"{name}.png").convert("RGB")
    assert gen_png.size == ref_png.size == ARTWORKS[name]["size"]
    assert np.array_equal(np.asarray(gen_png), np.asarray(ref_png))


# ---------------------------------------------------------------------------
# Photo creation + verification (encode -> decode round-trip)
# ---------------------------------------------------------------------------

def test_photo_creation_encode_decode_roundtrip(tmp_path):
    """Create a fake photo, encode it, render it and check the content survived."""
    img = Image.new("RGB", (64, 48), (135, 206, 235))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 34, 63, 47], fill=(76, 175, 80))            # grass
    draw.ellipse([48, 5, 58, 15], fill=(255, 209, 102))             # sun
    draw.rectangle([20, 20, 42, 34], fill=(245, 230, 200))          # wall
    draw.polygon([(17, 22), (31, 10), (45, 22)], fill=(176, 58, 46))  # roof
    src = tmp_path / "photo.png"
    img.save(src)

    llm_path = tmp_path / "photo.llmage"
    text = llmimg.encode(src, size=(64, 48), colors=16, save_to=llm_path)
    assert llm_path.read_text(encoding="utf-8") == text
    w, h, palette, rows = _validate_llmage(text, (64, 48))
    assert any("," in row for row in rows)  # multi-run rows are comma-separated

    out_path = tmp_path / "photo_out.png"
    out = llmimg.decode(llm_path, upscale=4, output_path=out_path, seed=1)
    assert out_path.is_file()
    assert out.size == (64 * 4, 48 * 4)
    assert _unique_colors(out) > 20

    # Main regions keep their approximate colours (upscale 4 → coordinates ×4).
    samples = [
        ((40, 24), (135, 206, 235)),   # sky
        ((40, 168), (76, 175, 80)),    # grass
        ((124, 112), (245, 230, 200)), # wall
        ((124, 68), (176, 58, 46)),    # roof
        ((212, 40), (255, 209, 102)),  # sun
    ]
    for (x, y), expected in samples:
        got = _patch_color(out, x, y)
        assert _near(got, expected), f"at ({x},{y}) expected ~{expected}, got {got}"


# ---------------------------------------------------------------------------
# Human-readable multi-line example (img.llmage)
# ---------------------------------------------------------------------------

def test_multiline_sunset_example():
    """The checked-in 512×512 example is multi-line, canonical and reproducible."""
    text = (ROOT / "img.llmage").read_text(encoding="utf-8")
    assert text.lstrip().startswith("S:512x512")
    assert "| P:" in text and "| D:" in text
    assert text.count("\n") > 500  # one grid row per line, not one long line

    d = text.split("| D:", 1)[1]
    rows = d.split("/")
    assert len(rows) == 512
    for row in rows:
        total = sum(int(n) for n in re.findall(r"(\d+)[a-zA-Z][*~]?", row))
        assert total == 512, f"row sum {total} != 512"

    im = llmimg.decode(text, upscale=1, output_path=None, seed=7)
    png = Image.open(ROOT / "img.png").convert("RGB")
    assert im.size == png.size == (512, 512)
    assert_images_close(im, png)
    assert _unique_colors(im) > 1000

    # warm sun, purple night sky, orange water
    for rgb in [(254, 197, 120), (21, 17, 51), (236, 135, 96)]:
        assert _has_color(im, rgb, tol=16), f"missing sunset colour {rgb}"


def test_sunset_generator_recreates_example(tmp_path):
    """Running make_sunset.build() must reproduce the checked-in files exactly."""
    mod = _load_generator("sunset")
    llm = mod.build(tmp_path)
    assert llm == (ROOT / "img.llmage").read_text(encoding="utf-8")
    gen_png = Image.open(tmp_path / "img.png").convert("RGB")
    ref_png = Image.open(ROOT / "img.png").convert("RGB")
    assert gen_png.size == ref_png.size == (512, 512)
    assert_images_close(gen_png, ref_png)
