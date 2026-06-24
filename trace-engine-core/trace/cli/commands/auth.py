"""`trace auth` — license / authentication commands."""
from __future__ import annotations

import typer

from trace.auth import LicenseManager

app = typer.Typer(help="License / authentication", no_args_is_help=True)


@app.command("login")
def login() -> None:
    """Authenticate via Google OAuth device flow (RFC 8628)."""
    lm = LicenseManager()
    login_fn = getattr(lm, "login", None)
    if callable(login_fn):
        login_fn()
        return
    typer.echo("Device-flow login lands in Phase 6 (license subsystem).")
    typer.echo("Until the cloud check-in backend exists, run with require_license=False.")


@app.command("status")
def status() -> None:
    """Show license status and last check-in."""
    lm = LicenseManager()
    typer.echo(f"license status: {lm.status()}")
    last = lm.last_checkin()
    typer.echo(f"last check-in : {last if last else 'never'}")
