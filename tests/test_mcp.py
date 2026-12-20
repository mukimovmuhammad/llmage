"""Tests for the stdio MCP server (``llmimg.mcp_server`` / ``llmimg mcp``)."""

from __future__ import annotations

import base64
import io
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image

import llmimg
from llmimg.examples import ALPHA_EXAMPLE, ANIMATION_EXAMPLE, TREE_EXAMPLE
from llmimg.mcp_server import TOOLS, call_tool, handle_message

ROOT = Path(__file__).resolve().parent.parent
EXPECTED_TOOLS = ["encode", "decode", "validate", "normalize", "get_prompt"]


class MCPProcess:
    def __init__(self, args=("-m", "llmimg.mcp_server")):
        self.proc = subprocess.Popen(
            [sys.executable, "-X", "utf8", *args],
            cwd=ROOT,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        self._done = False

    def send(self, message):
        self.proc.stdin.write(json.dumps(message) + "\n")
        self.proc.stdin.flush()

    def send_raw(self, line: str):
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()

    def read(self):
        line = self.proc.stdout.readline()
        if not line:
            raise AssertionError("MCP server closed stdout; stderr=" + self.close())
        return json.loads(line)

    def request(self, req_id, method, params=None):
        msg = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            msg["params"] = params
        self.send(msg)
        return self.read()

    def notify(self, method, params=None):
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        self.send(msg)

    def call(self, req_id, name, arguments):
        response = self.request(
            req_id, "tools/call", {"name": name, "arguments": arguments}
        )
        assert "result" in response, response
        return response["result"]

    def close(self):
        if self._done:
            return ""
        self._done = True
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        try:
            self.proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        return self.proc.stderr.read()


def _png_b64(image: Image.Image) -> str:
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _gradient(w: int = 24, h: int = 16) -> Image.Image:
    im = Image.new("RGB", (w, h))
    for x in range(w):
        for y in range(h):
            im.putpixel((x, y), (x * 10, y * 15, 120))
    return im


def test_mcp_initialize_list_and_protocol_errors():
    client = MCPProcess()
    try:
        init = client.request(1, "initialize", {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "pytest", "version": "1"},
        })
        result = init["result"]
        assert result["protocolVersion"] == "2025-03-26"
        assert result["serverInfo"] == {"name": "llmimg", "version": llmimg.__version__}
        assert "tools" in result["capabilities"]
        assert ".llmage" in result["instructions"]

        # notifications produce no response, so the next line is the ping reply
        client.notify("notifications/initialized")
        client.notify("notifications/unknown-things", {"x": 1})
        ping = client.request(2, "ping")
        assert ping == {"jsonrpc": "2.0", "id": 2, "result": {}}

        listed = client.request(3, "tools/list")["result"]["tools"]
        assert [tool["name"] for tool in listed] == EXPECTED_TOOLS
        for tool in listed:
            assert tool["description"] and tool["inputSchema"]["type"] == "object"
            assert isinstance(tool["inputSchema"]["properties"], dict)
        assert listed == TOOLS

        missing = client.request(4, "bogus/method")
        assert missing["error"]["code"] == -32601
        assert "bogus/method" in missing["error"]["message"]

        client.send_raw("{not valid json")
        parse_error = client.read()
        assert parse_error["error"]["code"] == -32700 and parse_error["id"] is None

        assert client.request(5, "ping")["id"] == 5
    finally:
        stderr = client.close()
    assert stderr == ""
    assert client.proc.returncode == 0


def test_mcp_tools_end_to_end(tmp_path):
    client = MCPProcess()
    try:
        # validate
        res = client.call(1, "validate", {"text": TREE_EXAMPLE})
        report = json.loads(res["content"][0]["text"])
        assert res["isError"] is False and report["ok"] is True
        assert report["width"] == 16 and report["height"] == 16

        res = client.call(2, "validate", {"text": "S:4x1|P:a=#ff0000|a4"})
        report = json.loads(res["content"][0]["text"])
        assert report["ok"] is False and any("reversed run" in e for e in report["errors"])

        # normalize
        res = client.call(3, "normalize", {"text": "S:4x1|P:a=#f00|a4"})
        assert res["content"][0]["text"] == "S:4x1|P:a=#ff0000|4a"

        # get_prompt
        prompt_a = client.call(4, "get_prompt", {})["content"][0]["text"]
        prompt_b = client.call(5, "get_prompt", {"style": "cyberpunk"})["content"][0]["text"]
        assert "procedural image artist" in prompt_a and ".llmage" in prompt_a
        assert prompt_a != prompt_b and "cyberpunk" in prompt_b

        # encode from base64 data URL
        image = _gradient()
        data_url = "data:image/png;base64," + _png_b64(image)
        res = client.call(6, "encode", {
            "image_base64": data_url, "size": "12x8", "colors": 4, "seed": 1,
        })
        text = res["content"][0]["text"]
        assert res["isError"] is False
        assert llmimg.validate(text).ok and text.startswith("S:12x8|P:")

        # decode to PNG and save to disk
        out_png = tmp_path / "decoded.png"
        res = client.call(7, "decode", {
            "text": text, "upscale": 2, "seed": 1, "save_to": str(out_png),
        })
        assert res["isError"] is False
        img_part, text_part = res["content"]
        assert img_part["type"] == "image" and img_part["mimeType"] == "image/png"
        raw = base64.b64decode(img_part["data"])
        assert raw.startswith(b"\x89PNG\r\n\x1a\n")
        decoded = Image.open(io.BytesIO(raw))
        assert decoded.size == (24, 16) and decoded.mode == "RGB"
        assert "24x16" in text_part["text"] and str(out_png) in text_part["text"]
        assert out_png.read_bytes() == raw

        # decode from a .llmage file path, frame selection, RGBA
        doc_path = tmp_path / "doc.llmage"
        frame_doc = "S:4x2|P:a=#ff0000,b=#00ff00|4a/4a;4b/4b"
        doc_path.write_text(frame_doc, encoding="utf-8")
        res = client.call(8, "decode", {"llmage_path": str(doc_path), "upscale": 1, "frame": 1})
        decoded = Image.open(io.BytesIO(base64.b64decode(res["content"][0]["data"])))
        assert decoded.getpixel((0, 0)) == (0, 255, 0)

        res = client.call(9, "decode", {"text": ALPHA_EXAMPLE, "upscale": 1, "seed": 1})
        assert res["content"][0]["mimeType"] == "image/png"
        decoded = Image.open(io.BytesIO(base64.b64decode(res["content"][0]["data"])))
        assert decoded.mode == "RGBA" and decoded.size == (8, 8)

        # animated GIF output
        res = client.call(10, "decode", {
            "text": ANIMATION_EXAMPLE, "upscale": 2, "seed": 1, "format": "gif",
        })
        assert res["isError"] is False
        gif_part, gif_text = res["content"]
        assert gif_part["mimeType"] == "image/gif" and "3 frames" in gif_text["text"]
        gif = Image.open(io.BytesIO(base64.b64decode(gif_part["data"])))
        assert getattr(gif, "n_frames", 1) == 3 and gif.size == (16, 12)

        # encode from local image path (with budget)
        src = tmp_path / "input.png"
        image.save(src)
        res = client.call(11, "encode", {
            "image_path": str(src), "size": "16x8", "colors": 4, "max_chars": 160,
        })
        text = res["content"][0]["text"]
        report = llmimg.validate(text)
        assert report.ok and len(text) <= 160 and report.width >= 1
        decoded = llmimg.decode(text, upscale=1, output_path=None, seed=1)
        assert decoded.size == (report.width, report.height)

        # tool errors are reported as isError=True, server keeps running
        for req_id, name, arguments in (
            (12, "does-not-exist", {}),
            (13, "decode", {"text": "garbage"}),
            (14, "decode", {"text": frame_doc, "upscale": 1, "frame": 9}),
            (15, "encode", {"size": "8x8"}),
            (16, "encode", {"image_path": str(tmp_path / "missing.png")}),
            (17, "normalize", {}),
        ):
            res = client.call(req_id, name, arguments)
            assert res["isError"] is True, (name, res)
            assert res["content"][0]["type"] == "text"
        assert client.request(18, "ping")["id"] == 18
    finally:
        stderr = client.close()
    assert stderr == ""
    assert client.proc.returncode == 0


def test_mcp_unit_helpers_and_cli_subcommand():
    assert handle_message("not a dict")["error"]["code"] == -32600
    assert handle_message({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    bad_args = handle_message({
        "jsonrpc": "2.0", "id": 7, "method": "tools/call",
        "params": {"name": "validate", "arguments": "nope"},
    })
    assert bad_args["id"] == 7 and bad_args["result"]["isError"] is True
    assert call_tool("missing", {})["isError"] is True

    client = MCPProcess(args=("-m", "llmimg", "mcp"))
    try:
        init = client.request(1, "initialize", {"protocolVersion": "2024-11-05"})
        assert init["result"]["serverInfo"]["name"] == "llmimg"
        assert init["result"]["protocolVersion"] == "2024-11-05"
        assert "tools" in client.request(2, "tools/list")["result"]
    finally:
        stderr = client.close()
    assert stderr == "" and client.proc.returncode == 0
