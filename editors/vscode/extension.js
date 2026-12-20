"use strict";

const vscode = require("vscode");

/**
 * Minimal VS Code extension for .llmage files: the language grammar and
 * snippets are declared in package.json; this command launches the bundled
 * web playground (`llmimg web`) in an integrated terminal.
 */
function activate(context) {
  const disposable = vscode.commands.registerCommand(
    "llmimg.openPlayground",
    () => {
      const terminal = vscode.window.createTerminal("llmimg playground");
      terminal.show();
      terminal.sendText("llmimg web");
    }
  );
  context.subscriptions.push(disposable);
}

function deactivate() {}

module.exports = { activate, deactivate };
