# Notes MCP Server — $15

Give Claude (or any MCP client) safe access to a folder of local Markdown
notes — **one Python file, zero dependencies, no pip installs, no API keys,
no cloud**. Your notes never leave your machine; the AI can only touch the
one folder you point it at.

**Buy: [PayPal — $15](https://www.paypal.me/FadhlurRahman185/15)** ·
Storefront: https://boyreceipt-beep.github.io/notes-mcp-server/ ·
Source: https://github.com/boyreceipt-beep/notes-mcp-server

## Why

MCP (Model Context Protocol) is how AI assistants like Claude Desktop,
Claude Code, and Cursor use real tools. Most notes MCP servers need Node,
npm packages, or an account. This one is a single stdlib-only Python file
you can read in five minutes — and audit before you trust it with your notes.

## Tools the AI gets

| Tool | What it does |
|---|---|
| `list_notes` | List `.md` / `.markdown` / `.txt` notes recursively, with sizes |
| `read_note` | Read one note by relative path (1 MB cap) |
| `search_notes` | Case-insensitive full-text search, returns `file:line: text` |
| `create_note` | Create a new note (refuses to overwrite; makes parent folders) |
| `append_note` | Append text to an existing note |

Then you can just ask: *"Search my notes for the Q3 budget"*, *"Summarize
meetings/2026-12-13.md"*, *"Create ideas/app.md with these bullet points"*.

## Safety

- **Sandboxed:** every path is resolved and must stay inside your notes
  folder. `../` traversal and absolute paths outside the folder are rejected.
- **No overwrite:** `create_note` fails if the file exists — the AI can't
  silently clobber a note.
- **Hidden files skipped:** dotfiles/dotfolders (e.g. `.obsidian/`) are never
  listed or searched.
- **Size cap:** reads over 1 MB are refused so one huge file can't flood the
  model's context.
- **No network, no telemetry:** stdio only, pure Python standard library.

## Install

Requires Python 3.8+. Nothing to pip install.

```bash
git clone https://github.com/boyreceipt-beep/notes-mcp-server.git
cd notes-mcp-server
python3 notes_mcp_server.py --help
```

### Claude Desktop

Add to `claude_desktop_config.json` (see `example_config.json`), adjusting
the paths to your machine, then restart Claude Desktop:

```json
{
  "mcpServers": {
    "notes": {
      "command": "python3",
      "args": ["/absolute/path/to/notes_mcp_server.py", "--notes-dir", "/absolute/path/to/your/notes"]
    }
  }
}
```

### Claude Code

```bash
claude mcp add notes -- python3 /absolute/path/to/notes_mcp_server.py --notes-dir ~/notes
```

### Cursor / other MCP clients

Use the same command + args in your client's MCP server settings. The server
speaks newline-delimited JSON-RPC 2.0 over stdio (`initialize`, `ping`,
`tools/list`, `tools/call`).

Works great pointed at an Obsidian vault folder, a `~/notes` directory, or a
project `docs/` folder.

## Test it yourself

```bash
mkdir -p /tmp/notes && echo "# Hello" > /tmp/notes/hello.md
printf '%s\n%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05"}}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"list_notes","arguments":{}}}' \
  | python3 notes_mcp_server.py --notes-dir /tmp/notes
```

## License

MIT — use it in personal and commercial projects. See `LICENSE`.

## Support

Open an issue on GitHub: https://github.com/boyreceipt-beep/notes-mcp-server/issues
