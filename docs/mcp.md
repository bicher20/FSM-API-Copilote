# Serveur MCP — l'API dans ton agent IA

[← Retour au README](../README.md) · 🇬🇧 [English](en/mcp.md)

Tu veux que ton agent (Claude, Cursor, VS Code) appelle l'API lui-même, sans risque. Les agents compatibles MCP
(Claude Desktop, Claude Code, Cursor, VS Code…) appellent directement ces outils :
`nomadia_validate` (gratuit) · `nomadia_schedule` · `nomadia_geocode` · `nomadia_explain_plan` ·
`nomadia_csv_to_payload` · `nomadia_fit_check` · `nomadia_code_snippet` (le client dans ton langage) · `nomadia_schema`.

## Le brancher

- **Claude Code** : le fichier `.mcp.json` du dépôt le déclare déjà (lance Claude Code à la racine du dépôt).
- **Autres clients** (Claude Desktop, Cursor, VS Code…), **sans cloner le dépôt** — `uv` installé :
  ```json
  {"mcpServers": {"nomadia": {"command": "uvx",
    "args": ["--from", "git+https://github.com/bicher20/FSM-API-Copilote", "nomadia-mcp"],
    "env": {"NOMADIA_TEST_API_KEY": "ta clé de test"}}}}
  ```
  Après `pip install "git+https://github.com/bicher20/FSM-API-Copilote"`, mettre simplement `"command": "nomadia-mcp"`.
- Vérifier que le serveur répond : `nomadia mcp --self-test`.

## Garde-fous

Environnement de **test**, clé jamais passée en argument ni renvoyée, et tout outil payant fait un
**essai à blanc** (coût maximum) tant que l'agent n'a pas `confirm=true` — après ton accord.

Quels outils demandent la clé : voir [Clé API : laquelle, où, et quand](../README.md#clé-api--laquelle-où-et-quand-il-en-faut-une).
