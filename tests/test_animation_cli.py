"""Tests for encode_animation/decode_animation and format-1.1 CLI features."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

import llmimg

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


def _solid_frames() -> list[Image.Image]:
    colours = [(220, 40, 40), (40, 180, 60), (40, 80, 220)]
    return [Image.new("RGB", (16, 12), c) for c in colours]


# ---------------------------------------------------------------------------
# encode_animation / decode_animation
# ---------------------------------------------------------------------------

def test_encode_animation_roundtrip_and_validation():
    frames = _solid_frames()
    text = llmimg.encode_animation(frames, size=(8, 6), colors=4)
    report = llmimg.validate(text)
    assert report.ok, report.errors
    assert report.frames == 3 and report.macros == 0
    assert text.split("|")[2].count(";") == 2

    decoded = llmimg.decode_animation(text, upscale=2, output_path=None, seed=3)
    assert len(decoded) == 3
    assert all(im.size == (16, 12) and im.mode == "RGB" for im in decoded)
    expected = [(220, 40, 40), (40, 180, 60), (40, 80, 220)]
    for im, rgb in zip(decoded, expected):
        assert im.getpixel((8, 6)) == rgb

    first = llmimg.decode(text, upscale=2, output_path=None, seed=3, frame=0)
    second = llmimg.decode(text, upscale=2, output_path=None, seed=3, frame=1)
    assert np.array_equal(np.asarray(first), np.asarray(decoded[0]))
    assert np.array_equal(np.asarray(second), np.asarray(decoded[1]))
    assert llmimg.normalize(text) == text


def test_encode_animation_reproducible_and_validates_args():
    frames = _solid_frames()
    a = llmimg.encode_animation(frames, size=(8, 6), colors=4)
    b = llmimg.encode_animation(frames, size=(8, 6), colors=4, quantizer="mediancut")
    assert a == b
    with pytest.raises(ValueError, match="at least one frame"):
        llmimg.encode_animation([], size=(8, 6))
    with pytest.raises(ValueError, match="size"):
        llmimg.encode_animation(frames, size=(0, 6))
    with pytest.raises(ValueError, match="colors"):
        llmimg.encode_animation(frames, colors=0)
    with pytest.raises(ValueError, match="dither"):
        llmimg.encode_animation(frames, dither="bayer")
    with pytest.raises(ValueError, match="quantizer"):
        llmimg.encode_animation(frames, quantizer="magic")


def test_encode_animation_from_gif_and_save_all_formats(tmp_path):
    frames = _solid_frames()
    gif = tmp_path / "in.gif"
    frames[0].save(gif, save_all=True, append_images=frames[1:], duration=60, loop=0)
    text = llmimg.encode_animation(gif, size=(8, 6), colors=4)
    assert llmimg.validate(text).frames == 3

    out_gif = tmp_path / "out.gif"
    out_png = tmp_path / "out.png"
    out_webp = tmp_path / "out.webp"
    rendered = llmimg.decode_animation(
        text, upscale=2, seed=1, output_path=out_gif, duration=70, loop=0
    )
    assert len(rendered) == 3
    with Image.open(out_gif) as im:
        assert getattr(im, "n_frames", 1) == 3
        assert im.info.get("duration") == 70
        assert im.info.get("loop") == 0
        im.seek(1)
        assert im.convert("RGB").getpixel((8, 6)) == (40, 180, 60)

    for path in (out_png, out_webp):
        llmimg.decode_animation(text, upscale=2, seed=1, output_path=path)
        with Image.open(path) as im:
            assert getattr(im, "n_frames", 1) == 3
            im.seek(2)
            assert im.convert("RGB").getpixel((8, 6)) == (40, 80, 220)


def test_rgba_animation_preserves_transparency(tmp_path):
    doc = "S:4x2|P:a=#ff000080,b=#00ff0000,c=#0000ff80|4a/4a;4b/4b;4c/4c"
    gif = tmp_path / "a.gif"
    png = tmp_path / "a.png"
    webp = tmp_path / "a.webp"
    llmimg.decode_animation(doc, upscale=2, output_path=gif, duration=50)
    with Image.open(gif) as im:
        assert im.n_frames == 3
        assert im.info.get("transparency") == 255
        im.seek(1)
        assert np.asarray(im.convert("RGBA"))[2, 2, 3] == 0
        im.seek(0)
        assert np.asarray(im.convert("RGBA"))[2, 2, 3] == 255

    for path in (png, webp):
        llmimg.decode_animation(doc, upscale=2, output_path=path)
        with Image.open(path) as im:
            assert getattr(im, "n_frames", 1) == 3
            assert im.mode == "RGBA"
            im.seek(1)
            assert np.asarray(im.convert("RGBA"))[2, 2, 3] == 0
            im.seek(0)
            px = np.asarray(im.convert("RGBA"))[2, 2]
            assert int(px[3]) == 128
            if path == png:
                assert tuple(int(v) for v in px[:3]) == (255, 0, 0)


# ---------------------------------------------------------------------------
# CLI: format 1.1 flags
# ---------------------------------------------------------------------------

def _repetitive_png(path: Path) -> None:
    arr = np.zeros((12, 24, 3), dtype=np.uint8)
    arr[:, ::2] = (200, 60, 50)
    arr[:, 1::2] = (40, 150, 80)
    arr[:3] = (30, 80, 200)
    Image.fromarray(arr).save(path)


def test_cli_encode_macros_info_and_validate_json(tmp_path):
    src = tmp_path / "in.png"
    _repetitive_png(src)
    out = tmp_path / "out.llmage"
    r = _run_cli(
        "encode", str(src), "-o", str(out), "--size", "16x8", "--colors", "4",
        "--macros",
    )
    assert r.returncode == 0, r.stderr
    text = out.read_text(encoding="utf-8")
    assert "|R:" in text and llmimg.validate(text).ok

    r = _run_cli("info", str(out))
    assert r.returncode == 0 and "macros:" in r.stdout
    r = _run_cli("info", str(out), "--json")
    assert json.loads(r.stdout)["macros"] >= 1
    r = _run_cli("validate", str(out), "--json")
    payload = json.loads(r.stdout)
    assert payload[0]["ok"] is True and payload[0]["macros"] >= 1


def test_cli_encode_anim_and_decode_frames_and_animation(tmp_path):
    frames = _solid_frames()
    paths = []
    for i, frame in enumerate(frames):
        p = tmp_path / f"f{i}.png"
        frame.save(p)
        paths.append(str(p))
    llm = tmp_path / "anim.llmage"
    r = _run_cli("encode-anim", *paths, "--size", "8x6", "--colors", "4", "-o", str(llm))
    assert r.returncode == 0, r.stderr
    assert "3 frames" in r.stdout
    text = llm.read_text(encoding="utf-8")
    assert llmimg.validate(text).frames == 3

    r = _run_cli("validate", str(llm), "--json")
    assert json.loads(r.stdout)[0]["frames"] == 3
    r = _run_cli("info", str(llm))
    assert "frames:   3" in r.stdout

    out_frame = tmp_path / "frame1.png"
    r = _run_cli("decode", str(llm), "--frame", "1", "--upscale", "1", "-o", str(out_frame))
    assert r.returncode == 0, r.stderr
    assert Image.open(out_frame).convert("RGB").getpixel((4, 3)) == (40, 180, 60)

    gif = tmp_path / "anim.gif"
    r = _run_cli(
        "decode", str(llm), "--animation", "--upscale", "1", "--duration", "60",
        "-o", str(gif),
    )
    assert r.returncode == 0, r.stderr
    assert "3 frames" in r.stdout
    with Image.open(gif) as im:
        assert im.n_frames == 3


def test_cli_decode_alpha_and_info_alpha(tmp_path):
    data = tmp_path / "alpha.llmage"
    data.write_text("S:4x1|P:a=#ff000080,b=#00ff00|2a,2b", encoding="utf-8")
    r = _run_cli("info", str(data))
    assert r.returncode == 0 and "alpha:    yes" in r.stdout
    out = tmp_path / "alpha.png"
    r = _run_cli("decode", str(data), "--upscale", "1", "-o", str(out))
    assert r.returncode == 0, r.stderr
    with Image.open(out) as im:
        assert im.mode == "RGBA"
        assert im.getpixel((0, 0)) == (255, 0, 0, 128)
