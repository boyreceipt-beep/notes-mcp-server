#!/usr/bin/env python3
"""Notes MCP Server — give your AI assistant safe access to a local notes folder.

A Model Context Protocol (MCP) server over stdio, pure Python standard library
(no pip installs). Works with Claude Desktop, Claude Code, Cursor, and any
other MCP client that speaks newline-delimited JSON-RPC 2.0 over stdio.

Tools exposed to the AI:
  list_notes    List Markdown/text notes in the notes folder (recursive)
  read_note     Read one note by its relative path
  search_notes  Full-text search across all notes, with matching lines
  create_note   Create a new note (refuses to overwrite an existing file)
  append_note   Append text to an existing note

Safety: every path is resolved and must stay inside the notes folder you
pass with --notes-dir. Path traversal ("../") is rejected. Notes are capped
at 1 MB per read so a huge file can't blow up the model's context.

Usage:
  python3 notes_mcp_server.py --notes-dir ~/notes
  python3 notes_mcp_server.py --help
"""
import argparse
import json
import os
import sys
from pathlib import Path

__version__ = "1.0.0"
MAX_READ_BYTES = 1_000_000
MAX_SEARCH_RESULTS = 50
NOTE_EXTENSIONS = {".md", ".markdown", ".txt"}

TOOLS = [
    {
        "name": "list_notes",
        "description": "List all notes (.md/.markdown/.txt) in the notes folder, recursively, with sizes.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "read_note",
        "description": "Read the full contents of one note by its relative path (as shown by list_notes).",
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "Relative path, e.g. 'ideas/app.md'"}},
            "required": ["path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "search_notes",
        "description": "Case-insensitive full-text search across all notes. Returns matching lines with file and line number.",
        "inputSchema": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "Text to search for"}},
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "create_note",
        "description": "Create a new note with the given relative path and content. Fails if the file already exists (use append_note instead). Parent folders are created automatically.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative path, e.g. 'meetings/2026-12-13.md'"},
                "content": {"type": "string", "description": "Full text of the new note"},
            },
            "required": ["path", "content"],
            "additionalProperties": False,
        },
    },
    {
        "name": "append_note",
        "description": "Append text to an existing note. A separating newline is added automatically if needed.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative path of an existing note"},
                "content": {"type": "string", "description": "Text to append"},
            },
            "required": ["path", "content"],
            "additionalProperties": False,
        },
    },
]


class ToolError(Exception):
    """An error that should be returned to the model as a tool result."""


class NotesStore:
    def __init__(self, root: Path):
        self.root = root.expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve(self, rel_path: str) -> Path:
        if not rel_path or not isinstance(rel_path, str):
            raise ToolError("path must be a non-empty string")
        candidate = (self.root / rel_path).resolve()
        # Sandbox: the resolved path must be the root itself or inside it.
        if candidate != self.root and self.root not in candidate.parents:
            raise ToolError(f"path escapes the notes folder: {rel_path}")
        return candidate

    def _note_files(self):
        files = []
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
            for name in filenames:
                if Path(name).suffix.lower() in NOTE_EXTENSIONS and not name.startswith("."):
                    files.append(Path(dirpath) / name)
        return sorted(files)

    def list_notes(self) -> str:
        files = self._note_files()
        if not files:
            return "No notes found. The notes folder is empty."
        lines = [f"{len(files)} note(s):"]
        for f in files:
            lines.append(f"- {f.relative_to(self.root)} ({f.stat().st_size} bytes)")
        return "\n".join(lines)

    def read_note(self, path: str) -> str:
        target = self._resolve(path)
        if not target.is_file():
            raise ToolError(f"note not found: {path}")
        if target.stat().st_size > MAX_READ_BYTES:
            raise ToolError(f"note is larger than {MAX_READ_BYTES} bytes; refusing to read: {path}")
        return target.read_text(encoding="utf-8", errors="replace")

    def search_notes(self, query: str) -> str:
        if not query or not query.strip():
            raise ToolError("query must be a non-empty string")
        needle = query.lower()
        hits = []
        for f in self._note_files():
            try:
                text = f.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for lineno, line in enumerate(text.splitlines(), start=1):
                if needle in line.lower():
                    hits.append(f"{f.relative_to(self.root)}:{lineno}: {line.strip()}")
                    if len(hits) >= MAX_SEARCH_RESULTS:
                        return "\n".join(hits) + f"\n... (stopped at {MAX_SEARCH_RESULTS} matches)"
        if not hits:
            return f"No matches for {query!r}."
        return "\n".join(hits)

    def create_note(self, path: str, content: str) -> str:
        target = self._resolve(path)
        if target.suffix.lower() not in NOTE_EXTENSIONS:
            raise ToolError("note path must end in .md, .markdown, or .txt")
        if target.exists():
            raise ToolError(f"note already exists, not overwriting: {path}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return f"Created {path} ({len(content.encode('utf-8'))} bytes)."

    def append_note(self, path: str, content: str) -> str:
        target = self._resolve(path)
        if not target.is_file():
            raise ToolError(f"note not found: {path} (use create_note for a new note)")
        existing = target.read_text(encoding="utf-8", errors="replace")
        separator = "" if existing.endswith("\n") or not existing else "\n"
        with target.open("a", encoding="utf-8") as fh:
            fh.write(separator + content)
            if not content.endswith("\n"):
                fh.write("\n")
        return f"Appended {len(content.encode('utf-8'))} bytes to {path}."


def call_tool(store: NotesStore, name: str, args: dict) -> str:
    if name == "list_notes":
        return store.list_notes()
    if name == "read_note":
        return store.read_note(args.get("path", ""))
    if name == "search_notes":
        return store.search_notes(args.get("query", ""))
    if name == "create_note":
        return store.create_note(args.get("path", ""), args.get("content", ""))
    if name == "append_note":
        return store.append_note(args.get("path", ""), args.get("content", ""))
    raise ToolError(f"unknown tool: {name}")


def handle(store: NotesStore, message: dict):
    """Return a JSON-RPC response dict, or None for notifications."""
    method = message.get("method", "")
    msg_id = message.get("id")
    params = message.get("params") or {}

    def result(value):
        return {"jsonrpc": "2.0", "id": msg_id, "result": value}

    def error(code, text):
        return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": text}}

    if method == "initialize":
        client_version = params.get("protocolVersion", "2024-11-05")
        return result({
            "protocolVersion": client_version,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "notes-mcp-server", "version": __version__},
        })
    if method.startswith("notifications/"):
        return None
    if method == "ping":
        return result({})
    if method == "tools/list":
        return result({"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name", "")
        args = params.get("arguments") or {}
        try:
            text = call_tool(store, name, args)
            return result({"content": [{"type": "text", "text": text}], "isError": False})
        except ToolError as exc:
            return result({"content": [{"type": "text", "text": str(exc)}], "isError": True})
        except Exception as exc:  # never crash the server on a tool call
            return result({"content": [{"type": "text", "text": f"error: {exc}"}], "isError": True})
    if msg_id is None:
        return None
    return error(-32601, f"method not found: {method}")


def serve(store: NotesStore, stdin=None, stdout=None) -> None:
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            continue  # ignore malformed input, keep serving
        response = handle(store, message)
        if response is not None:
            stdout.write(json.dumps(response) + "\n")
            stdout.flush()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="notes-mcp-server",
        description="MCP server that gives your AI assistant safe access to a local Markdown notes folder. Pure stdlib, no pip installs.",
    )
    parser.add_argument("--notes-dir", default="~/notes",
                        help="Folder containing your notes (default: ~/notes). Created if missing.")
    parser.add_argument("--version", action="version", version=f"notes-mcp-server {__version__}")
    args = parser.parse_args(argv)
    store = NotesStore(Path(args.notes_dir))
    print(f"notes-mcp-server {__version__} serving {store.root}", file=sys.stderr)
    serve(store)
    return 0


if __name__ == "__main__":
    sys.exit(main())
