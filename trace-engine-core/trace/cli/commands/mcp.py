"""`trace mcp` — launch the MCP server over stdio."""
from __future__ import annotations

import os
from typing import Optional

import typer


def run_mcp(
    index_dir: Optional[str] = typer.Option(None, "--index-dir", "-d",
                                            help="overrides TRACE_INDEX_DIR"),
) -> None:
    """Start the TRACE MCP server (stdio). Register with: claude mcp add trace -- trace mcp."""
    if index_dir:
        os.environ["TRACE_INDEX_DIR"] = index_dir
    try:
        from trace.mcp.server import main as mcp_main
    except ImportError:
        typer.echo("MCP support requires the extra:  pip install trace-sdk[mcp]", err=True)
        raise typer.Exit(code=1)
    mcp_main()
