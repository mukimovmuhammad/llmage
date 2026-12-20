# llmimg — VS Code extension for `.llmage`

Language support for [llmimg](https://github.com/mukimovmuhammad/llmage) format
1.1 text images (`.llmage` files):

- **Syntax highlighting** (`syntaxes/llmimg.tmLanguage.json`, scope
  `source.llmimg`):
  - sections `S:`, `P:`, `D:`, `R:` and grid sizes (`16x16`);
  - palette entries `a=#rrggbb` / `#rgb` / `#rrggbbaa` (alpha);
  - runs `8a`, `4b*`, `6c~`, material textures `*g` grass, `*f` foliage,
    `*w` water, `*b` brick, `*s` sky and combined modifiers `*g~`;
  - macro definitions (`R:wall=2b,12a,2b`) and references (`@wall`, `2@wall`);
  - separators `|`, `;` (frames), `/` (rows), `,` (runs);
  - reversed runs such as `a4` are flagged as invalid.
- **Snippets** (`snippets/llmimg.json`): type `llmimg` in a `.llmage` file for
  the header skeleton; also `llmimg-tree`, `llmimg-landscape`,
  `llmimg-material`, `llmimg-alpha`, `llmimg-anim`, `llmimg-macro`,
  `llmimg-ref`.
- **Command** `llmimg: Open web playground` (command palette) runs
  `llmimg web` in an integrated terminal to validate, render and encode files
  in the browser.
- **Language configuration**: word pattern for `@name`/modifiers and
  indentation after `| P:` / `| D:` for human-readable multi-line files.

## Install (from source)

Copy this folder into your VS Code extensions directory and restart VS Code:

```powershell
Copy-Item -Recurse editors\vscode "$env:USERPROFILE\.vscode\extensions\llmimg-llmage-0.2.0"
```

Or package it with [`@vscode/vsce`](https://github.com/microsoft/vscode-vsce):
`cd editors/vscode && npx @vscode/vsce package` and install the `.vsix`.

## Example

```text
S:16x6|P:a=#f4d03f,b=#2c3e50,c=#e74c3c|@wall/@wall/@wall/@wall/@wall/@roof|R:wall=2b,12a,2b;roof=4c,8c,4c
```

Rendering is done by the Python library:

```bash
pip install llmimg
llmimg web                       # interactive playground
llmimg decode image.llmage -o image.png
```
