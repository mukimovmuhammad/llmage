"""Tests for the VS Code extension files (grammar, snippets, metadata)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import llmimg
from llmimg.examples import get_examples
from llmimg.prompts import LANDSCAPE_EXAMPLE, TREE_EXAMPLE

ROOT = Path(__file__).resolve().parent.parent
EXT = ROOT / "editors" / "vscode"


def _load(rel: str):
    return json.loads((EXT / rel).read_text(encoding="utf-8"))


def test_extension_manifest_and_files():
    pkg = _load("package.json")
    assert pkg["name"] == "llmimg-llmage"
    assert pkg["version"] == llmimg.__version__
    assert pkg["engines"]["vscode"]
    contributes = pkg["contributes"]
    assert pkg["activationEvents"] == ["onLanguage:llmimg"]

    language = contributes["languages"][0]
    assert language["id"] == "llmimg" and ".llmage" in language["extensions"]
    assert (EXT / language["configuration"]).is_file()

    grammar = contributes["grammars"][0]
    assert grammar["language"] == "llmimg" and grammar["scopeName"] == "source.llmimg"
    assert (EXT / grammar["path"]).is_file()
    assert _load(grammar["path"])["scopeName"] == "source.llmimg"

    snippets = contributes["snippets"][0]
    assert snippets["language"] == "llmimg" and (EXT / snippets["path"]).is_file()
    assert _load(snippets["path"])

    commands = [c["command"] for c in contributes["commands"]]
    assert "llmimg.openPlayground" in commands
    js = (EXT / "extension.js").read_text(encoding="utf-8")
    assert "llmimg.openPlayground" in js and "llmimg web" in js
    assert "module.exports" in js
    for rel in ("main",):
        assert (EXT / pkg[rel]).is_file()
    assert (EXT / "README.md").is_file()
    web_readme = (ROOT / "web" / "README.md").read_text(encoding="utf-8")
    assert "llmimg web" in web_readme and "/api/decode" in web_readme
    assert (ROOT / "llmimg" / "web" / "index.html").is_file()


def test_language_configuration():
    cfg = _load("language-configuration.json")
    word = re.compile(cfg["wordPattern"])
    for token in ("@wall", "2@m1", "*g~", "a=#ff000080", "16a"):
        assert word.fullmatch(token), token
    inc = re.compile(cfg["indentationRules"]["increaseIndentPattern"])
    dec = re.compile(cfg["indentationRules"]["decreaseIndentPattern"])
    assert inc.search("| P:") and inc.search("| D:")
    assert dec.search("| P:") and dec.search("| D:")
    assert not inc.search("| P: a=#fff") and not inc.search("467N, 1a*")


def test_grammar_patterns_compile_and_match_real_documents():
    grammar = _load("syntaxes/llmimg.tmLanguage.json")
    assert grammar["$schema"].startswith("https://")
    repo = grammar["repository"]
    compiled = {}
    for name, block in repo.items():
        compiled[name] = [re.compile(p["match"]) for p in block["patterns"]]
    assert len(grammar["patterns"]) == len(repo)

    section = compiled["sections"][0]
    size = compiled["sections"][1]
    palette = compiled["palette"][0]
    macro_def = compiled["macros"][0]
    run, reversed_run = compiled["runs"]
    macro_ref = compiled["macro-ref"][0]

    for prefix in ("S:", "|P:", "|D:", "|R:", ";P:"):
        assert section.search("S:16x16" if prefix == "S:" else "x" + prefix + "y"), prefix
    assert size.search("S:16x16").group(0) == "16x16"
    assert size.search("S: 64 x 32").group(0).replace(" ", "") == "64x32"

    for entry, letter, colour in (
        ("a=#87ceeb", "a", "#87ceeb"),
        ("b=#f00", "b", "#f00"),
        ("c=#ff000080", "c", "#ff000080"),
    ):
        m = palette.search("P:" + entry + ",d=#000000")
        assert m and m.group(1) == letter and m.group(2) == "=" and m.group(3) == colour

    m = macro_def.search("R:wall=2b,12a,2b")
    assert m and m.group(1) == "wall" and m.group(2) == "="
    assert palette.search("P:a=#ff0000").group(1) == "a"

    for text, count, letter, mods in (
        ("16a", "16", "a", ""),
        ("4b*", "4", "b", "*"),
        ("6c~", "6", "c", "~"),
        ("6a*~", "6", "a", "*~"),
        ("4d*g~", "4", "d", "*g~"),
        ("2A*", "2", "A", "*"),
    ):
        m = run.fullmatch(text)
        assert m, text
        assert (m.group(1), m.group(2), m.group(3)) == (count, letter, mods), text

    assert reversed_run.fullmatch("a4") and reversed_run.fullmatch("b12*~")
    assert not run.fullmatch("a4")

    assert macro_ref.fullmatch("@wall").group(1) == ""
    m = macro_ref.fullmatch("2@m1")
    assert m and (m.group(1), m.group(2)) == ("2", "m1")

    # Every run and macro reference in the data section of real example
    # documents is recognised by the grammar.
    for example in get_examples():
        data = example["text"].split("|")[2]
        for match in re.finditer(
            r"\d+[A-Za-z](?:\*[gfwbs]?|~)*|\d*@[A-Za-z_]\w*", data
        ):
            token = match.group(0)
            assert run.fullmatch(token) or macro_ref.fullmatch(token), token


def test_snippets_are_valid_and_examples_verify():
    grammar = _load("syntaxes/llmimg.tmLanguage.json")
    palette = re.compile(grammar["repository"]["palette"]["patterns"][0]["match"])
    snippets = _load("snippets/llmimg.json")
    assert len(snippets) >= 8
    prefixes = []
    for name, body in snippets.items():
        assert isinstance(body["prefix"], str) and body["prefix"], name
        assert isinstance(body["body"], list) and body["body"], name
        assert isinstance(body["description"], str) and body["description"], name
        prefixes.append(body["prefix"])
    assert len(prefixes) == len(set(prefixes))

    by_prefix = {s["prefix"]: "\n".join(s["body"]) for s in snippets.values()}
    assert by_prefix["llmimg-tree"] == TREE_EXAMPLE
    assert llmimg.validate(by_prefix["llmimg-tree"]).ok
    assert by_prefix["llmimg-landscape"] == LANDSCAPE_EXAMPLE
    assert llmimg.validate(by_prefix["llmimg-landscape"]).ok
    assert "|g,f,w,b,s|" in by_prefix["llmimg-material"]
    alpha = re.sub(r"\$\{\d+:([^}]*)\}", r"\1", by_prefix["llmimg-alpha"])
    assert alpha == "c=#ffcc0080" and palette.fullmatch(alpha)
    anim = re.sub(r"\$\{\d+:([^}]*)\}", r"\1", by_prefix["llmimg-anim"])
    report = llmimg.validate(anim)
    assert report.ok and report.frames == 2, report.errors
    macro = by_prefix["llmimg-macro"]
    assert macro.startswith("|R:") and "=" in macro
    ref = re.sub(r"\$\{\d+:([^}]*)\}", r"\1", by_prefix["llmimg-ref"])
    assert re.fullmatch(r"\d*@[A-Za-z_]\w*", ref)
    doc = re.sub(r"\$\{\d+:([^}]*)\}", r"\1", by_prefix["llmimg"])
    assert doc.startswith("S:64x64|P:a=#87ceeb,b=#2d5a27|")
    assert palette.search(doc.split("|")[1]).group(1) == "a"
