"""TRACE CLI entrypoint. Console script: `trace` -> trace.cli.main:app."""
from __future__ import annotations

import typer

from .commands import auth, benchmark, index as index_cmd, mcp as mcp_cmd

app = typer.Typer(
    name="trace",
    help="TRACE - local-first binary vector search SDK.",
    no_args_is_help=True,
    add_completion=False,
)

app.add_typer(auth.app, name="auth")
app.add_typer(index_cmd.app, name="index")
app.command("mcp")(mcp_cmd.run_mcp)
app.command("benchmark")(benchmark.benchmark)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
