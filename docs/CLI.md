# llmimg CLI

Installed as `llmimg` (or `python -m llmimg`). Requires `pip install llmimg`
(or an editable install from the repository).

```bash
llmimg encode photo.jpg -o photo.llmage --size 64x64 --colors 16
llmimg encode photo.jpg --size 128x128 --max-chars 2000 -o small.llmage
llmimg decode photo.llmage -o photo.png --upscale 8 --seed 7
llmimg validate photo.llmage            # --json for machine-readable output
llmimg normalize broken.llmage -o fixed.llmage   # '-' reads stdin; --check
llmimg info photo.llmage                # grid / colours / runs / chars / ~tokens
llmimg prompt --style anime -o prompt.txt
llmimg --version
```

## Commands

| Command | Key options | What it does |
| --- | --- | --- |
| `encode IMAGE` | `-o FILE`, `--size WxH` (64x64), `--colors N` (16), `--max-chars N`, `--dither none\|floyd`, `--quantizer mediancut\|kmeans\|octree`, `--seed N` | image → `.llmage` (stdout without `-o`) |
| `decode INPUT` | `-o FILE` (`result.png`), `--upscale N` (8), `--seed N`, `--strict` (0.2.0+) | `.llmage` → PNG |
| `validate FILE...` | `--json` | structural report for one or more files / `-` |
| `normalize INPUT` | `-o FILE`, `--check` | repair + re-emit a canonical one-line `.llmage` |
| `info FILE` | `--json` | grid, colours, rows, runs, chars, rough token estimate |
| `prompt` | `--style STYLE` (17 styles), `-o FILE` | LLM system prompt |

`validate` accepts file paths or `-` for stdin. `normalize` accepts a file path
or `-`; with `--check` it prints nothing and exits `1` when the input is not
already canonical.

## Exit codes

| Code | Meaning |
| ---: | --- |
| `0` | success / valid `.llmage` |
| `1` | invalid `.llmage`, `--check` mismatch, or processing error |
| `2` | usage error, missing file, or invalid arguments |

## Examples

```powershell
# Fit an image into a 2000-character budget and validate the result
llmimg encode photo.jpg --size 128x128 --max-chars 2000 -o photo.llmage
llmimg validate photo.llmage

# Repair a hallucinated LLM output from stdin and decode it
Get-Content broken.llmage | llmimg normalize - | Set-Content fixed.llmage
llmimg decode fixed.llmage -o fixed.png --seed 7

# JSON validation report for automation
llmimg validate photo.llmage --json
```
