"""llmimg.mcp_server — Model Context Protocol server over stdio (stdlib only).

Exposes ``encode``, ``decode``, ``validate``, ``normalize`` and ``get_prompt``
tools (see :mod:`llmimg.mcp_tools`) to MCP clients such as Claude Desktop,
Cursor, OpenCode and others. Run with ``llmimg-mcp`` or ``llmimg mcp``.

The transport is newline-delimited JSON-RPC 2.0 on stdin/stdout, as required
by the MCP stdio transport. No third-party MCP SDK is needed.
"""

from __future__ import annotations

import json
import sys
from typing import Any, Dict, List, Optional

from . import __version__
from .mcp_tools import TOOLS, call_tool

__all__ = ["PROTOCOL_VERSION", "TOOLS", "call_tool", "handle_message", "main"]

PROTOCOL_VERSION = "2024-11-05"


def handle_message(request: Any) -> Optional[Dict[str, Any]]:
    """Handle one JSON-RPC message; return a response or None for notifications."""
    if not isinstance(request, dict):
        return {"jsonrpc": "2.0", "id": None,
                "error": {"code": -32600, "message": "invalid request"}}
    method = request.get("method")
    req_id = request.get("id")
    is_notification = "id" not in request
    params = request.get("params")
    if not isinstance(params, dict):
        params = {}

    if method == "initialize":
        version = str(params.get("protocolVersion") or PROTOCOL_VERSION)
        result: Dict[str, Any] = {
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "llmimg", "version": __version__},
            "instructions": (
                "Tools for the .llmage text image format: encode images to "
                "text, decode/render .llmage back to PNG/GIF, validate, "
                "normalize and get LLM prompts."
            ),
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        arguments = params.get("arguments")
        result = call_tool(
            str(params.get("name", "")),
            {} if arguments is None else arguments,
        )
    elif method == "resources/list":
        result = {"resources": []}
    elif method == "prompts/list":
        result = {"prompts": []}
    elif method and str(method).startswith("notifications/"):
        return None
    else:
        if is_notification:
            return None
        return {"jsonrpc": "2.0", "id": req_id,
                "error": {"code": -32601,
                          "message": f"method not found: {method}"}}
    if is_notification:
        return None
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _write(payload: Dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main(argv: Optional[List[str]] = None) -> int:
    """Run the stdio JSON-RPC loop until EOF."""
    for stream in (sys.stdin, sys.stdout):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except (AttributeError, OSError):
            pass
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError as exc:
            _write({"jsonrpc": "2.0", "id": None,
                    "error": {"code": -32700,
                              "message": f"parse error: {exc}"}})
            continue
        response = handle_message(request)
        if response is not None:
            _write(response)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
