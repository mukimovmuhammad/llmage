# MCP server (`llmimg-mcp`)

`llmimg` ships a Model Context Protocol server over stdio. It uses only the
Python standard library (newline-delimited JSON-RPC 2.0), needs no MCP SDK and
exposes the library to Claude Desktop, Cursor, OpenCode and other MCP clients.

## Run

```bash
pip install llmimg        # or pip install -e . from the checkout
llmimg-mcp                # console script
llmimg mcp                # same, via the CLI
python -m llmimg.mcp_server
```

The server reads JSON-RPC requests from stdin and writes responses to stdout;
logs/errors never go to stdout.

## Client configuration

Claude Desktop (`claude_desktop_config.json`), Cursor (`.cursor/mcp.json`) or
any other MCP client:

```json
{
  "mcpServers": {
    "llmimg": {
      "command": "llmimg-mcp",
      "args": []
    }
  }
}
```

If the script is not on `PATH`, use the interpreter instead:

```json
{
  "mcpServers": {
    "llmimg": {
      "command": "python",
      "args": ["-m", "llmimg", "mcp"]
    }
  }
}
```

OpenCode (`opencode.json`):

```json
{
  "mcp": {
    "llmimg": {
      "type": "local",
      "command": ["llmimg-mcp"]
    }
  }
}
```

## Protocol

Supported methods:

| Method | Result |
| --- | --- |
| `initialize` | protocol version (echoes the client's, default `2024-11-05`), `capabilities.tools`, `serverInfo` (`llmimg`, current version), `instructions` |
| `notifications/initialized`, other `notifications/*` | no response |
| `ping` | `{}` |
| `tools/list` | tool schemas (see below) |
| `tools/call` | `{content: [...], isError: bool}` |
| `resources/list`, `prompts/list` | empty lists |

Errors: JSON-RPC `-32700` parse error, `-32600` invalid request, `-32601`
unknown method. Tool-level failures (bad arguments, invalid `.llmage`, missing
file) are returned as a normal `tools/call` result with `isError: true` and a
text explanation, so the model can fix its input and retry.

## Tools

| Tool | Arguments | Returns |
| --- | --- | --- |
| `encode` | `image_base64` (base64 or data URL) **or** `image_path`; optional `size` (`"64x64"`, max `256x256`), `colors` (1..52), `max_chars`, `dither` (`none`/`floyd`), `quantizer` (`mediancut`/`kmeans`/`octree`), `seed`, `macros` | text content: the `.llmage` string |
| `decode` | `text` **or** `llmage_path`; optional `upscale` (default 8), `seed`, `frame`, `format` (`png`/`gif`), `save_to` | image content (`image/png`, or `image/gif` for multi-frame documents with `format="gif"`) plus a text summary; optionally saves the file |
| `validate` | `text` or `llmage_path` | text content: JSON `ValidationReport` (`ok`, `width`, `height`, `colors`, `rows`, `runs`, `chars`, `frames`, `macros`, `materials`, `has_alpha`, `errors`, `warnings`) |
| `normalize` | `text` or `llmage_path` | text content: canonical one-line `.llmage` (macros expanded, runs merged, unused colours removed) |
| `get_prompt` | optional `style` (default `realistic`; 17 styles) | text content: LLM system prompt from `llmimg.get_prompt()` |

`decode` returns RGBA PNGs when the palette uses alpha (`#rrggbbaa`), applies
format 1.1 material textures (`*g *f *w *b *s`) automatically and picks the
requested `frame` of `;`-separated animations.

## Examples

Manual session (one JSON object per line):

```json
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"demo","version":"1"}}}
{"jsonrpc":"2.0","method":"notifications/initialized"}
{"jsonrpc":"2.0","id":2,"method":"tools/list"}
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"validate","arguments":{"text":"S:16x16|P:a=#87ceeb,b=#2d5a27,c=#7cb342,d=#4a3520,e=#4caf50|16a/16a/16a/5a,6c,5a/4a,8c,4a/3a,10c,3a/2a,12c,2a/1a,14c,1a/1a,6c,2b,6c,1a/1a,6c,2b,6c,1a/1a,14c,1a/2a,12c,2a/4a,8c,4a/7a,2d,7a/7a,2d,7a/16e"}}}
```

A shortened `decode` call:

```json
{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"decode","arguments":{"text":"S:4x2|P:a=#ff0000,b=#00ff00|2a,2b/4b","upscale":4,"seed":1}}}
```

Typical LLM workflow with the tools: `get_prompt` → generate `.llmage` text →
`validate` → `normalize` if needed → `decode` to look at the picture → adjust.

## Tests

`tests/test_mcp.py` spawns the real server as a subprocess and checks the
handshake, notifications, tool listing, every tool's happy path (base64 and
file-path inputs, PNG/RGBA/GIF output, `.llmage` files, `save_to`), protocol
errors, tool errors and both entry points (`llmimg-mcp` module and
`llmimg mcp` subcommand).
