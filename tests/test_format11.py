"""Tests for .llmage format 1.1: materials, alpha, frames and macros."""

from __future__ import annotations

import numpy as np
import pytest
from PIL import Image

import llmimg

MATERIALS = ("g", "f", "w", "b", "s")


# ---------------------------------------------------------------------------
# Material modifiers and combined modifiers
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("material", MATERIALS)
def test_material_modifier_validates_normalizes_and_renders(material):
    data = (
        f"S:8x4|P:a=#4caf50,b=#87ceeb|"
        f"8a*{material}/8a*{material}/8b*{material}/8b*{material}"
    )
    report = llmimg.validate(data)
    assert report.ok, report.errors
    assert report.materials == [material]
    assert llmimg.normalize(data) == data

    a = llmimg.decode(data, upscale=4, output_path=None, seed=5)
    b = llmimg.decode(data, upscale=4, output_path=None, seed=5)
    c = llmimg.decode(data, upscale=4, output_path=None, seed=6)
    assert a.size == (32, 16) and a.mode == "RGB"
    assert np.array_equal(np.asarray(a), np.asarray(b))
    assert not np.array_equal(np.asarray(a), np.asarray(c))


def test_materials_differ_from_plain_and_from_each_other():
    outs = {}
    for mod in ("", "*", "*g", "*f", "*w", "*b", "*s"):
        data = f"S:6x3|P:a=#6a8f4a|6a{mod}/6a{mod}/6a{mod}"
        assert llmimg.validate(data).ok
        outs[mod] = np.asarray(
            llmimg.decode(data, upscale=4, output_path=None, seed=3)
        )
    first_pixel = np.asarray(
        llmimg.decode("S:6x3|P:a=#6a8f4a|6a/6a/6a", upscale=4, output_path=None)
    )[0, 0]
    assert (outs[""] == first_pixel).all()  # no modifier → flat colour
    for mod in ("*", "*g", "*f", "*w", "*b", "*s"):
        assert outs[mod].std() > 0, mod
        assert outs[mod].shape == outs["*"].shape
    for material in MATERIALS:
        assert not np.array_equal(outs["*"], outs[f"*{material}"]), material


def test_combined_modifiers_validate_and_normalize():
    for mod, canonical in (("*~", "*~"), ("*g~", "*g~"), ("~*s", "*s~")):
        data = f"S:4x2|P:a=#4caf50|4a{mod}/4a{mod}"
        report = llmimg.validate(data)
        assert report.ok, (mod, report.errors)
        assert llmimg.normalize(data) == (
            f"S:4x2|P:a=#4caf50|4a{canonical}/4a{canonical}"
        )
    assert llmimg.validate("S:4x1|P:a=#4caf50|4a*g~").materials == ["g"]
    assert llmimg.normalize("S:4x1|P:a=#4caf50|4a~*g") == "S:4x1|P:a=#4caf50|4a*g~"
    assert llmimg.normalize("S:2x1|P:a=#4caf50|1a*,1a~") == "S:2x1|P:a=#4caf50|1a*,1a~"
    im = llmimg.decode(
        "S:4x2|P:a=#4caf50|4a*g~/4a*s~", upscale=3, output_path=None, seed=2
    )
    assert im.size == (12, 6)


@pytest.mark.parametrize(
    ("mod", "needle"),
    [
        ("*g*f", "conflicting materials"),
        ("**", "repeated '*'"),
        ("*g*", "mixed with a material"),
        ("~~", "repeated '~'"),
    ],
)
def test_invalid_modifier_combinations(mod, needle):
    report = llmimg.validate(f"S:2x1|P:a=#4caf50|2a{mod}")
    assert not report.ok
    assert any(needle in e for e in report.errors), report.errors


# ---------------------------------------------------------------------------
# Transparency (#rrggbbaa)
# ---------------------------------------------------------------------------

def test_alpha_decode_returns_rgba_and_opaque_stays_rgb():
    data = "S:4x1|P:a=#ff000080,b=#00ff00|2a,2b"
    report = llmimg.validate(data)
    assert report.ok and report.has_alpha
    im = llmimg.decode(data, upscale=1, output_path=None, seed=1)
    assert im.mode == "RGBA"
    assert im.getpixel((0, 0)) == (255, 0, 0, 128)
    assert im.getpixel((3, 0)) == (0, 255, 0, 255)

    opaque = "S:4x1|P:a=#ff0000,b=#00ff00|2a,2b"
    assert llmimg.validate(opaque).has_alpha is False
    assert llmimg.decode(opaque, upscale=1, output_path=None).mode == "RGB"

    three = llmimg.decode("S:2x1|P:a=#f00|2a", upscale=1, output_path=None)
    assert three.mode == "RGB" and three.getpixel((1, 0)) == (255, 0, 0)


def test_alpha_normalize_and_warnings():
    data = "S:4x2|P:a=#ff000080,b=#00ff00|2a,2b/4b"
    assert llmimg.normalize(data) == data
    assert llmimg.normalize(data) == llmimg.normalize(llmimg.normalize(data))
    assert llmimg.normalize("S:4x1|P:a=#f00,b=#0f0|2a,2b") == (
        "S:4x1|P:a=#ff0000,b=#00ff00|2a,2b"
    )

    opaque8 = llmimg.validate("S:2x1|P:a=#ff0000ff|2a")
    assert opaque8.ok and not opaque8.has_alpha
    assert any("opaque alpha" in w for w in opaque8.warnings)
    alpha8 = llmimg.validate("S:2x1|P:a=#ff000001|2a")
    assert alpha8.ok and alpha8.has_alpha and alpha8.warnings == []

    im = llmimg.decode(data, upscale=1, output_path=None, seed=1)
    assert im.mode == "RGBA"
    assert im.getpixel((0, 0))[3] == 128
    assert im.getpixel((2, 1))[3] == 255


# ---------------------------------------------------------------------------
# Animation frames (;)
# ---------------------------------------------------------------------------

FRAMES = "S:4x2|P:a=#ff0000,b=#0000ff,c=#00ff00|4a/4a;4b/4b;4c/4c"


def test_frames_validate_decode_and_normalize():
    report = llmimg.validate(FRAMES)
    assert report.ok, report.errors
    assert report.frames == 3 and report.rows == 6
    assert "frames" in report.summary()

    colours = [(255, 0, 0), (0, 0, 255), (0, 255, 0)]
    for idx, rgb in enumerate(colours):
        im = llmimg.decode(FRAMES, upscale=1, output_path=None, seed=1, frame=idx)
        assert im.getpixel((0, 0)) == rgb
    last = llmimg.decode(FRAMES, upscale=1, output_path=None, frame=-1)
    assert last.getpixel((0, 0)) == (0, 255, 0)
    with pytest.raises(ValueError, match="frame"):
        llmimg.decode(FRAMES, upscale=1, output_path=None, frame=3)

    assert llmimg.normalize(FRAMES) == FRAMES
    assert ";" not in llmimg.normalize("S:2x1|P:a=#ff0000|2a")


def test_frames_errors():
    bad = llmimg.validate("S:4x2|P:a=#ff0000|4a/4a;4a")
    assert not bad.ok
    assert any("frame 2 expected 2 rows, got 1" in e for e in bad.errors)
    trailing = llmimg.validate("S:2x1|P:a=#ff0000|2a;")
    assert not trailing.ok
    assert any("frame 2" in e for e in trailing.errors)


# ---------------------------------------------------------------------------
# Macros (R:name=... / @name / N@name)
# ---------------------------------------------------------------------------

MACRO_DOC = "S:8x2|P:a=#ff0000,b=#00ff00|2a,2b,@m/2@m|R:m=2a,2b"
EXPANDED = "S:8x2|P:a=#ff0000,b=#00ff00|2a,2b,2a,2b/2a,2b,2a,2b"


def test_macros_validate_decode_and_normalize():
    report = llmimg.validate(MACRO_DOC)
    assert report.ok, report.errors
    assert report.macros == 1 and report.frames == 1 and report.runs == 4
    assert report.warnings == []

    a = llmimg.decode(MACRO_DOC, upscale=1, output_path=None, seed=1)
    b = llmimg.decode(EXPANDED, upscale=1, output_path=None, seed=1)
    assert np.array_equal(np.asarray(a), np.asarray(b))
    assert llmimg.normalize(MACRO_DOC) == (
        "S:8x2|P:a=#ff0000,b=#00ff00|2a,2b,2a,2b/2a,2b,2a,2b"
    )
    assert llmimg.validate(llmimg.normalize(MACRO_DOC)).ok

    # nested macros, R anywhere after P, and macros inside animation frames
    nested = "S:8x1|P:a=#ff0000,b=#00ff00|4a,4b|R:pair=2a,2b;double=2@pair"
    assert llmimg.validate(nested).ok
    assert llmimg.normalize(nested) == "S:8x1|P:a=#ff0000,b=#00ff00|4a,4b"

    early = "S:8x1|P:a=#ff0000,b=#00ff00|R:m=2a,2b|2@m"
    assert llmimg.validate(early).ok
    assert np.array_equal(
        np.asarray(llmimg.decode(early, upscale=1, output_path=None)),
        np.asarray(llmimg.decode("S:8x1|P:a=#ff0000,b=#00ff00|2a,2b,2a,2b",
                                 upscale=1, output_path=None)),
    )

    framed = "S:4x1|P:a=#ff0000,b=#00ff00|@m;@m|R:m=2a,2b"
    rep = llmimg.validate(framed)
    assert rep.ok and rep.frames == 2
    assert llmimg.normalize(framed) == "S:4x1|P:a=#ff0000,b=#00ff00|2a,2b;2a,2b"


def test_macro_validation_errors_and_warnings():
    unused = llmimg.validate("S:2x1|P:a=#ff0000|2a|R:m=2a")
    assert unused.ok and any("unused macros: m" in w for w in unused.warnings)

    cases = [
        ("S:4x1|P:a=#ff0000|2a,@x,2a", "undefined macro '@x'"),
        ("S:4x1|P:a=#ff0000|4a|R:a=2@b;b=2@a", "macro cycle"),
        ("S:4x1|P:a=#ff0000|4a|R:1bad=2a", "bad macro definition"),
        ("S:4x1|P:a=#ff0000|4a|R:m=4a;m=4a", "duplicate macro 'm'"),
        ("S:4x1|P:a=#ff0000|4a|R:m=", "empty body"),
        ("S:4x1|P:a=#ff0000|4a|R:m=4a;", "empty macro entry"),
        ("S:4x1|P:a=#ff0000|0@m,4a|R:m=4a", "zero count"),
        ("S:4x1|P:a=#ff0000|4a|R:m=2z", "undefined palette letter"),
    ]
    for data, needle in cases:
        report = llmimg.validate(data)
        assert not report.ok, data
        assert any(needle in e for e in report.errors), (data, report.errors)


def test_encode_macros_flag_shortens_and_preserves_pixels():
    arr = np.zeros((12, 24, 3), dtype=np.uint8)
    arr[:, ::2] = (200, 60, 50)
    arr[:, 1::2] = (40, 150, 80)
    arr[:3] = (30, 80, 200)
    img = Image.fromarray(arr)

    plain = llmimg.encode(img, size=(16, 8), colors=4)
    assert plain == llmimg.encode(img, size=(16, 8), colors=4)
    macro = llmimg.encode(img, size=(16, 8), colors=4, macros=True)
    assert len(macro) < len(plain)
    assert "|R:" in macro

    report = llmimg.validate(macro)
    assert report.ok, report.errors
    assert report.macros >= 1
    a = llmimg.decode(plain, upscale=1, output_path=None, seed=9)
    b = llmimg.decode(macro, upscale=1, output_path=None, seed=9)
    assert np.array_equal(np.asarray(a), np.asarray(b))
    assert llmimg.normalize(macro) == llmimg.normalize(plain)

    fit = llmimg.encode(img, size=(16, 8), colors=4, max_chars=len(plain), macros=True)
    assert len(fit) <= len(plain) and llmimg.validate(fit).ok
