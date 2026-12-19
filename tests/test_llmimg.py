"""Tests for llmimg (pytest)."""

import numpy as np
from PIL import Image

import llmimg


def _gradient_image(w=64, h=48) -> Image.Image:
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    for y in range(h):
        t = y / max(1, h - 1)
        arr[y, :, 0] = int(40 + 180 * t)
        arr[y, :, 1] = int(90 + 120 * (1 - t))
        arr[y, :, 2] = int(200 - 100 * t)
    return Image.fromarray(arr)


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


def test_decode_tolerates_wrong_width():
    data = llmimg.encode(_gradient_image(), size=(16, 16), colors=8)
    # every row becomes one pixel too long → must be trimmed
    broken = data.replace("/", "a/")
    result = llmimg.decode(broken, upscale=2, output_path=None)
    assert result.size == (32, 32)


def test_decode_tolerates_padding_when_short():
    data = llmimg.encode(_gradient_image(), size=(16, 16), colors=8)
    # drop the first run → rows become short → must be padded
    broken = data.replace("S:16x16", "S:16x16").replace("a/", "/")
    result = llmimg.decode(broken, upscale=2, output_path=None)
    assert result.size == (32, 32)


def test_decode_tolerates_unknown_letters_and_space():
    data = llmimg.encode(_gradient_image(), size=(16, 16), colors=8)
    broken = data.replace("|", " | ").replace("a", "Q", 3)
    result = llmimg.decode(broken, upscale=2, output_path=None)
    assert result.size == (32, 32)


def test_prompt_contains_examples_and_format():
    p = llmimg.get_prompt("realistic")
    assert "S:16x16" in p and "S:24x12" in p
    assert "llmage" in p.lower()
    assert "P:" in p


def test_decode_single_color_palette():
    # palette with exactly one entry must parse too
    s = "S:8x8|P:a=#ff0000|8a/8a/8a/8a/8a/8a/8a/8a"
    result = llmimg.decode(s, upscale=2, output_path=None)
    assert result.size == (16, 16)
    assert llmimg.decode(s, upscale=1, output_path=None).getpixel((4, 4)) == (255, 0, 0)


def test_encode_validation():
    import pytest

    img = _gradient_image()
    with pytest.raises(ValueError):
        llmimg.encode(img, size=(0, 10))
    with pytest.raises(ValueError):
        llmimg.encode(img, colors=0)


def _textured_image(w=64, h=48) -> Image.Image:
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    for y in range(h):  # smooth gradient background
        t = y / max(1, h - 1)
        arr[y, :] = (int(40 + 180 * t), int(90 + 120 * (1 - t)), int(200 - 100 * t))
    rng = np.random.default_rng(3)  # noisy block → star(*) region
    arr[h // 4: 3 * h // 4, w // 4: 3 * w // 4] = rng.integers(
        0, 256, (h // 2, w // 2, 3)
    )
    return Image.fromarray(arr)


def test_decode_seed_is_reproducible():
    data = llmimg.encode(_textured_image(), size=(32, 24), colors=12)
    a = llmimg.decode(data, upscale=4, output_path=None, seed=42)
    b = llmimg.decode(data, upscale=4, output_path=None, seed=42)
    c = llmimg.decode(data, upscale=4, output_path=None, seed=7)
    assert np.array_equal(np.asarray(a), np.asarray(b))
    # different seeds → (almost surely) different texture
    assert not np.array_equal(np.asarray(a), np.asarray(c))


def test_get_prompt_extra_styles():
    for style in ("watercolor", "cartoon", "fantasy", "vaporwave", "3d_render"):
        p = llmimg.get_prompt(style)
        assert "llmage" in p.lower()
        assert p.startswith("You are an expert")
