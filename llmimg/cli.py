"""llmimg.cli — command-line interface (``llmimg ...`` or ``python -m llmimg``)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import (
    __version__, decode, decode_animation, encode, encode_animation,
    get_prompt, normalize, validate,
)
from .format import LlmageParseError
from .prompts import STYLE_DESCRIPTORS
from .quantize import DITHERS, QUANTIZERS


def _read_text(source: str) -> str:
    if source == "-":
        return sys.stdin.read()
    return Path(source).read_text(encoding="utf-8")


def _parse_size(value: str):
    try:
        w, h = value.lower().split("x", 1)
        size = (int(w), int(h))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("size must look like 64x64") from exc
    if size[0] <= 0 or size[1] <= 0:
        raise argparse.ArgumentTypeError("size must be positive")
    return size


def _report_lines(path: str, report) -> list[str]:
    if report.width is None:
        lines = [f"FAIL {path}: invalid header"]
    else:
        status = "OK  " if report.ok else "FAIL"
        frames = f", {report.frames} frames" if report.frames > 1 else ""
        lines = [
            f"{status} {path}: {report.width}x{report.height}, "
            f"{report.colors} colours{frames}, {report.rows} rows, "
            f"{report.runs} runs, {report.chars} chars"
        ]
    lines += [f"  error: {e}" for e in report.errors]
    lines += [f"  warning: {w}" for w in report.warnings]
    return lines


def _cmd_encode(args) -> int:
    text = encode(
        args.image,
        size=args.size,
        colors=args.colors,
        save_to=args.output,
        max_chars=args.max_chars,
        dither=args.dither,
        quantizer=args.quantizer,
        seed=args.seed,
        macros=args.macros,
    )
    if args.output:
        print(f"wrote {args.output} ({len(text)} chars)")
    else:
        print(text)
    return 0


def _cmd_encode_anim(args) -> int:
    text = encode_animation(
        args.images,
        size=args.size,
        colors=args.colors,
        save_to=args.output,
        dither=args.dither,
        quantizer=args.quantizer,
        seed=args.seed,
        macros=args.macros,
    )
    if args.output:
        data = text.split("|")[2]
        frames = data.count(";") + 1
        print(f"wrote {args.output} ({frames} frames, {len(text)} chars)")
    else:
        print(text)
    return 0


def _cmd_decode(args) -> int:
    if args.animation:
        frames = decode_animation(
            args.input,
            upscale=args.upscale,
            output_path=args.output,
            seed=args.seed,
            duration=args.duration,
            strict=args.strict,
        )
        if args.output:
            size = frames[0].size
            print(
                f"wrote {args.output} ({len(frames)} frames, "
                f"{size[0]}x{size[1]})"
            )
        return 0
    image = decode(
        args.input,
        upscale=args.upscale,
        output_path=args.output,
        seed=args.seed,
        frame=args.frame,
        strict=args.strict,
    )
    if args.output:
        print(f"wrote {args.output} ({image.size[0]}x{image.size[1]})")
    return 0


def _cmd_validate(args) -> int:
    results = []
    for source in args.files:
        try:
            text = _read_text(source)
        except OSError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        report = validate(text)
        results.append((source, report))
    if args.json:
        payload = [{"path": src, **rep.to_dict()} for src, rep in results]
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for src, rep in results:
            print("\n".join(_report_lines(src, rep)))
    return 0 if all(rep.ok for _, rep in results) else 1


def _cmd_normalize(args) -> int:
    try:
        text = _read_text(args.input)
        canonical = normalize(text)
    except (OSError, LlmageParseError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if args.check:
        if text.strip() == canonical:
            return 0
        print(
            f"{args.input}: not canonical (run `llmimg normalize {args.input}`)",
            file=sys.stderr,
        )
        return 1
    if args.output:
        Path(args.output).write_text(canonical, encoding="utf-8")
    else:
        print(canonical)
    return 0


def _cmd_info(args) -> int:
    try:
        text = _read_text(args.input)
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    report = validate(text)
    if args.json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        return 0 if report.ok else 1
    if report.width is None:
        print("\n".join(_report_lines(args.input, report)))
        return 1
    print(f"file:     {args.input}")
    print(f"grid:     {report.width}x{report.height}")
    print(f"frames:   {report.frames}")
    print(f"colours:  {report.colors}")
    if report.has_alpha:
        print("alpha:    yes")
    if report.macros:
        print(f"macros:   {report.macros}")
    if report.materials:
        print(f"materials: {','.join(report.materials)}")
    print(f"rows:     {report.rows}")
    print(f"runs:     {report.runs}")
    print(f"chars:    {report.chars}")
    print(f"~tokens:  {report.chars // 4} (rough estimate: chars / 4)")
    if report.errors:
        print(f"errors:   {len(report.errors)}")
    if report.warnings:
        print(f"warnings: {len(report.warnings)}")
    return 0 if report.ok else 1


def _cmd_web(args) -> int:
    from .playground import serve

    serve(host=args.host, port=args.port, open_browser=not args.no_browser)
    return 0


def _cmd_mcp(args) -> int:
    from .mcp_server import main as mcp_main

    return mcp_main()


def _cmd_prompt(args) -> int:
    prompt = get_prompt(args.style)
    if args.output:
        Path(args.output).write_text(prompt, encoding="utf-8")
        print(f"wrote {args.output} ({len(prompt)} chars)")
    else:
        print(prompt, end="")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="llmimg", description="Images ⇄ .llmage text format"
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("encode", help="image → .llmage text")
    p.add_argument("image")
    p.add_argument("-o", "--output", help="write .llmage to a file (default: stdout)")
    p.add_argument("--size", type=_parse_size, default=(64, 64), help="base grid WxH (default 64x64)")
    p.add_argument("--colors", type=int, default=16, help="palette size 1..52 (default 16)")
    p.add_argument("--max-chars", type=int, default=None, help="fit into a character budget")
    p.add_argument("--dither", choices=DITHERS, default="none", help="dithering (default none)")
    p.add_argument("--quantizer", choices=QUANTIZERS, default="mediancut", help="palette method (default mediancut)")
    p.add_argument("--seed", type=int, default=0, help="seed for kmeans quantizer")
    p.add_argument("--macros", action="store_true", help="extract repeated runs into an R: macro section")
    p.set_defaults(func=_cmd_encode)

    p = sub.add_parser("encode-anim", help="frames or animated image → animated .llmage")
    p.add_argument("images", nargs="+", help="frame images, or one animated GIF/WebP")
    p.add_argument("-o", "--output", help="write .llmage to a file (default: stdout)")
    p.add_argument("--size", type=_parse_size, default=(64, 64), help="base grid WxH")
    p.add_argument("--colors", type=int, default=16, help="shared palette size 1..52")
    p.add_argument("--dither", choices=DITHERS, default="none")
    p.add_argument("--quantizer", choices=QUANTIZERS, default="mediancut")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--macros", action="store_true")
    p.set_defaults(func=_cmd_encode_anim)

    p = sub.add_parser("decode", help=".llmage → PNG / RGBA PNG / animation")
    p.add_argument("input")
    p.add_argument("-o", "--output", default="result.png")
    p.add_argument("--upscale", type=int, default=8)
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--frame", type=int, default=0, help="frame index (animated .llmage)")
    p.add_argument("--animation", action="store_true", help="decode all frames to animated GIF/APNG/WebP")
    p.add_argument("--duration", type=int, default=100, help="frame duration in ms")
    p.add_argument("--strict", action="store_true",
                   help="raise on invalid .llmage instead of repairing")
    p.set_defaults(func=_cmd_decode)

    p = sub.add_parser("validate", help="check .llmage structure")
    p.add_argument("files", nargs="+", help="files, or '-' for stdin")
    p.add_argument("--json", action="store_true", help="machine-readable report")
    p.set_defaults(func=_cmd_validate)

    p = sub.add_parser("normalize", help="repair and re-emit canonical .llmage")
    p.add_argument("input", help="file, or '-' for stdin")
    p.add_argument("-o", "--output", help="write result to a file (default: stdout)")
    p.add_argument("--check", action="store_true", help="exit 1 if the input is not canonical")
    p.set_defaults(func=_cmd_normalize)

    p = sub.add_parser("info", help="stats for a .llmage file")
    p.add_argument("input")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=_cmd_info)

    p = sub.add_parser("prompt", help="print an LLM system prompt")
    p.add_argument("--style", default="realistic", choices=sorted(STYLE_DESCRIPTORS))
    p.add_argument("-o", "--output")
    p.set_defaults(func=_cmd_prompt)

    p = sub.add_parser("web", help="launch the local web playground")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--no-browser", action="store_true")
    p.set_defaults(func=_cmd_web)

    p = sub.add_parser("mcp", help="run the MCP stdio server")
    p.set_defaults(func=_cmd_mcp)
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (LlmageParseError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
