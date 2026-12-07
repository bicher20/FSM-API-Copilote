# MCP server — the API inside your AI agent

[← Back to the README](../../README.en.md) · 🇫🇷 [Français](../mcp.md)

You want your agent (Claude, Cursor, VS Code) to call the API itself, safely. MCP-compatible agents (Claude
Desktop, Claude Code, Cursor, VS Code…) call these tools directly:
`nomadia_validate` (free) · `nomadia_schedule` · `nomadia_geocode` · `nomadia_explain_plan` ·
`nomadia_csv_to_payload` · `nomadia_fit_check` · `nomadia_code_snippet` (the client in your language) · `nomadia_schema`.

## Plugging it in

- **Claude Code**: the repository's `.mcp.json` file already declares it (start Claude Code at the root of the repository).
- **Other clients** (Claude Desktop, Cursor, VS Code…), **without cloning the repository** — with `uv` installed:
  ```json
  {"mcpServers": {"nomadia": {"command": "uvx",
    "args": ["--from", "git+https://github.com/bicher20/FSM-API-Copilote", "nomadia-mcp"],
    "env": {"NOMADIA_TEST_API_KEY": "your test key"}}}}
  ```
  After `pip install "git+https://github.com/bicher20/FSM-API-Copilote"`, simply use `"command": "nomadia-mcp"`.
- To check that the server responds: `nomadia mcp --self-test`.

## Safeguards

**Test** environment, the key is never passed as an argument nor sent back, and every paid tool does a
**dry run** (maximum cost) until the agent sets `confirm=true` — after you have agreed.

Which tools need the key: see [API key: which one, where, and when](../../README.en.md#api-key-which-one-where-and-when-you-need-one).
