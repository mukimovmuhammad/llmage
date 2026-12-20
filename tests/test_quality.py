"""Tests for compare()/PSNR/SSIM, dithering, k-means++ and the benchmark."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

import llmimg

ROOT = Path(__file__).resolve().parent.parent


def _gradient(w: int = 64, h: int = 64) -> Image.Image:
    arr = np.zeros((h, w, 3), dtype=np.float64)
    x = np.linspace(0.0, 1.0, w)[None, :]
    y = np.linspace(0.0, 1.0, h)[:, None]
    arr[..., 0] = 40 + 200 * x
    arr[..., 1] = 60 + 160 * y
    arr[..., 2] = 220 - 150 * (x + y) / 2
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def _noisy(w: int = 40, h: int = 32, seed: int = 0) -> Image.Image:
    rng = np.random.default_rng(seed)
    return Image.fromarray(rng.integers(0, 256, (h, w, 3), dtype=np.uint8))


# ---------------------------------------------------------------------------
# compare()
# ---------------------------------------------------------------------------

def test_compare_identical():
    im = _gradient()
    report = llmimg.compare(im, im)
    assert report.mse == 0.0 and report.mae == 0.0
    assert math.isinf(report.psnr)
    assert report.ssim == pytest.approx(1.0, abs=1e-6)
    assert report.size == (64, 64)
    assert "PSNR inf" in str(report)
    assert report.to_dict()["ssim"] == report.ssim


def test_compare_perturbed_and_unrelated():
    base = _gradient()
    arr = np.asarray(base, dtype=np.int16)
    rng = np.random.default_rng(1)
    noisy = Image.fromarray(np.clip(arr + rng.integers(-8, 9, arr.shape), 0, 255).astype(np.uint8))
    close = llmimg.compare(base, noisy)
    assert 0 < close.mse < 100
    assert 20 < close.psnr < 50
    assert 0.8 < close.ssim < 1.0

    other = llmimg.compare(base, _noisy(64, 64, seed=2))
    assert other.psnr < close.psnr
    assert other.ssim < 0.3
    assert "SSIM" in str(other)


def test_compare_resize_paths_and_rgba(tmp_path):
    a = _gradient(64, 64)
    b = a.resize((32, 32), Image.LANCZOS)
    pa, pb = tmp_path / "a.png", tmp_path / "b.png"
    a.save(pa)
    b.save(pb)
    report = llmimg.compare(pa, pb)
    assert report.size == (64, 64)
    assert report.psnr > 25 and report.ssim > 0.8
    with pytest.raises(ValueError, match="sizes differ"):
        llmimg.compare(a, b, resize=False)

    rgba = a.convert("RGBA")
    opaque = llmimg.compare(a, rgba)
    assert opaque.mse == 0.0
    rgba.putalpha(128)
    flat = llmimg.compare(a, rgba)  # alpha composited over white
    assert flat.mse > 0 and flat.ssim > 0.5


# ---------------------------------------------------------------------------
# dithering / k-means++ / octree
# ---------------------------------------------------------------------------

def test_encode_dither_and_quantizer_options():
    img = _gradient(32, 32)
    plain = llmimg.encode(img, size=(16, 16), colors=4)
    floyd = llmimg.encode(img, size=(16, 16), colors=4, dither="floyd")
    assert plain != floyd
    for data in (plain, floyd):
        assert llmimg.validate(data).ok
        assert llmimg.decode(data, upscale=1, output_path=None).size == (16, 16)
    with pytest.raises(ValueError, match="dither"):
        llmimg.encode(img, dither="bayer")
    with pytest.raises(ValueError, match="quantizer"):
        llmimg.encode(img, quantizer="magic")


def test_encode_kmeans_is_reproducible_and_octree_works():
    img = _noisy(32, 24, seed=5)
    a = llmimg.encode(img, size=(24, 18), colors=8, quantizer="kmeans", seed=7)
    b = llmimg.encode(img, size=(24, 18), colors=8, quantizer="kmeans", seed=7)
    assert a == b
    assert llmimg.validate(a).ok
    out = llmimg.decode(a, upscale=2, output_path=None, seed=1)
    assert out.size == (48, 36)

    octree = llmimg.encode(img, size=(24, 18), colors=8, quantizer="octree", dither="floyd")
    assert llmimg.validate(octree).ok
    assert llmimg.decode(octree, upscale=1, output_path=None).size == (24, 18)


def test_encode_kmeans_with_budget():
    img = _gradient(64, 48)
    data = llmimg.encode(img, size=(32, 24), colors=8, max_chars=350,
                         quantizer="kmeans", dither="floyd", seed=3)
    assert len(data) <= 350
    assert llmimg.validate(data).ok


def test_cli_encode_quality_options(tmp_path):
    src = tmp_path / "in.png"
    _gradient(48, 32).save(src)
    out = tmp_path / "out.llmage"
    r = subprocess.run(
        [
            sys.executable, "-X", "utf8", "-m", "llmimg", "encode", str(src),
            "-o", str(out), "--size", "24x16", "--colors", "6",
            "--dither", "floyd", "--quantizer", "kmeans", "--seed", "3",
        ],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
    )
    assert r.returncode == 0, r.stderr
    assert llmimg.validate(out.read_text(encoding="utf-8")).ok


# ---------------------------------------------------------------------------
# benchmark script
# ---------------------------------------------------------------------------

def _load_benchmark():
    path = ROOT / "benchmarks" / "benchmark.py"
    spec = importlib.util.spec_from_file_location("_llmimg_benchmark", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def test_benchmark_rows_and_json(tmp_path):
    mod = _load_benchmark()
    img = _gradient(64, 48)
    rows = mod.benchmark_image(img, budgets=(400, 800), max_side=32, seed=7)
    assert len(rows) == 6
    assert {r["format"] for r in rows} == {"llmage", "jpeg", "webp"}
    for r in rows:
        assert r["budget"] in (400, 800)
        assert r["ssim"] <= 1.0001 and r["size"] > 0
        if r["format"] == "llmage":
            assert r["size"] <= r["budget"]
    table = mod.format_table(rows)
    assert "| Budget | Format |" in table and "llmage" in table

    src = tmp_path / "in.png"
    img.save(src)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = mod.main([str(src), "--budgets", "500", "--json", "--max-side", "32"])
    assert rc == 0
    payload = json.loads(buf.getvalue())
    assert len(payload) == 3 and {p["format"] for p in payload} == {"llmage", "jpeg", "webp"}
