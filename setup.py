from setuptools import setup

setup(
    name="notes-mcp-server",
    version="1.0.0",
    description="MCP server that gives your AI assistant safe access to a local Markdown notes folder. Pure stdlib.",
    author="Fadhlur Rahman",
    url="https://github.com/boyreceipt-beep/notes-mcp-server",
    py_modules=["notes_mcp_server"],
    python_requires=">=3.8",
    entry_points={"console_scripts": ["notes-mcp-server=notes_mcp_server:main"]},
    license="MIT",
)
