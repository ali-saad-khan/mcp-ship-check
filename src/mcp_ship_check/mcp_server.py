"""MCP server (stdio). `pip install "mcp-ship-check[mcp]"`, run `mcp-ship-check-mcp`."""
# No `from __future__ import annotations` here: pydantic must resolve the Annotated aliases below.
from typing import Annotated

from .checks import CHECK_INFO, run_checks


def _hints(read_only: bool, destructive: bool = False, idempotent: bool = True, open_world: bool = False) -> dict:
    """Explicit MCP tool annotations (all four hints)."""
    return {"readOnlyHint": read_only, "destructiveHint": destructive,
            "idempotentHint": idempotent, "openWorldHint": open_world}


def build_server():
    try:                                         # mcp >= 2
        from mcp.server.mcpserver import MCPServer as _Server
    except ImportError:                          # mcp 1.x
        from mcp.server.fastmcp import FastMCP as _Server

    from pydantic import Field

    mcp = _Server("mcp-ship-check")
    Path_ = Annotated[str, Field(description="Path to the repository directory (the folder with pyproject.toml or package.json).")]

    @mcp.tool(annotations=_hints(read_only=True))
    def check_repo(path: Path_) -> dict:
        """Statically check an MCP server repository for shipping readiness (license, README, tests, annotations, packaging,
        secrets, Glama build spec). Reads files only and never runs the repository's code. Returns score, grade and results with fixes."""
        return run_checks(path).as_dict()

    # Starts a subprocess from the repo: not read-only, and the command may do anything the repo's code can.
    @mcp.tool(annotations=_hints(read_only=False, destructive=True, idempotent=False))
    def check_live(
        path: Path_,
        command: Annotated[str, Field(description="Launch command for the server, e.g. 'my-server'. Empty means the repo's console script.")] = "",
        timeout: Annotated[float, Field(description="Seconds to wait for the stdio handshake.")] = 20.0,
    ) -> dict:
        """Run all static checks plus live checks: start the server with `command` (default: the repo's console script) over stdio,
        do the MCP handshake and inspect the real tool list. This EXECUTES the repository's code: only use it on code you trust."""
        return run_checks(path, live_command=command, live_timeout=timeout).as_dict()

    @mcp.tool(annotations=_hints(read_only=True))
    def list_checks() -> dict:
        """List every check id with a one-line description."""
        return dict(CHECK_INFO)

    return mcp


def main() -> None:
    build_server().run()


if __name__ == "__main__":
    main()
