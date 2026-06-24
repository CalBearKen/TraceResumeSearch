"""`trace index` — create / ingest / search / status."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import List, Optional

import typer

from trace import TraceIndex, config

app = typer.Typer(help="Index operations", no_args_is_help=True)

DEFAULT_DIR = str(config.TRACE_INDEX_DIR)
_DEFAULT_FAMILIES = ["text_dated", "text_semantic", "visual", "persona"]


def _cfg_path(index_dir: Path) -> Path:
    return index_dir / "index.config.json"


def _load_families(index_dir: Path) -> List[str]:
    p = _cfg_path(index_dir)
    if p.exists():
        return list(json.loads(p.read_text()).get("families", [])) or ["text_dated", "text_semantic"]
    return ["text_dated", "text_semantic"]


def _save_families(index_dir: Path, families: List[str]) -> None:
    index_dir.mkdir(parents=True, exist_ok=True)
    _cfg_path(index_dir).write_text(json.dumps({"families": families}))


def _open(index_dir: str, family: Optional[str] = None) -> TraceIndex:
    d = Path(index_dir)
    fams = _load_families(d)
    if family and family not in fams:
        fams = fams + [family]
        _save_families(d, fams)
    return TraceIndex(d, families=fams, require_license=False)


@app.command("create")
def create(
    index_dir: str = typer.Option(DEFAULT_DIR, "--index-dir", "-d"),
    families: str = typer.Option(",".join(_DEFAULT_FAMILIES), "--families", "-f",
                                 help="comma-separated family names"),
) -> None:
    """Create (or open) an index and persist its enabled families."""
    fams = [f.strip() for f in families.split(",") if f.strip()]
    _save_families(Path(index_dir), fams)
    TraceIndex(index_dir, families=fams, require_license=False).close()
    typer.echo(f"index ready at {index_dir}  families={fams}")


@app.command("ingest")
def ingest(
    text: Optional[str] = typer.Argument(None, help="text to ingest (or use --file / --image)"),
    file: Optional[str] = typer.Option(None, "--file"),
    image: Optional[str] = typer.Option(None, "--image"),
    family: str = typer.Option("text_dated", "--family", "-F"),
    timestamp: Optional[float] = typer.Option(None, "--timestamp", "-t"),
    label: str = typer.Option("", "--label", "-l"),
    index_dir: str = typer.Option(DEFAULT_DIR, "--index-dir", "-d"),
) -> None:
    """Ingest text, a text file, or an image; prints the new memory_id."""
    idx = _open(index_dir, family)
    try:
        if image:
            mid = idx.ingest_image(image, family=family, timestamp=timestamp, label=label)
        else:
            content = Path(file).read_text(encoding="utf-8") if file else text
            if content is None:
                raise typer.BadParameter("provide TEXT, --file, or --image")
            if timestamp is None and family == "text_dated":
                timestamp = time.time()
            mid = idx.ingest(content, family=family, timestamp=timestamp, label=label)
        typer.echo(mid)
    finally:
        idx.close()


@app.command("search")
def search(
    query: Optional[str] = typer.Argument(None, help="text query (or use --image)"),
    image: Optional[str] = typer.Option(None, "--image", help="image path for visual search"),
    family: str = typer.Option("text_dated", "--family", "-F"),
    k: int = typer.Option(10, "--k", "-k"),
    min_confidence: float = typer.Option(0.0, "--min-confidence"),
    index_dir: str = typer.Option(DEFAULT_DIR, "--index-dir", "-d"),
) -> None:
    """Search a family by text (cross-modal for visual) or by image."""
    idx = _open(index_dir, family)
    try:
        if image:
            results = idx.search_image(image, family=family, k=k, min_confidence=min_confidence)
        elif query is not None:
            results = idx.search(query, family=family, k=k, min_confidence=min_confidence)
        else:
            raise typer.BadParameter("provide a QUERY or --image")
        for r in results:
            ts = f" ts={r.timestamp:.0f}" if r.timestamp else ""
            typer.echo(f"{r.rank:>2}. conf={r.confidence:.3f} h={r.hamming_distance} "
                       f"[{r.label}]{ts} {r.preview or ''}")
        if not results:
            typer.echo("(no results)")
    finally:
        idx.close()


@app.command("status")
def status(
    index_dir: str = typer.Option(DEFAULT_DIR, "--index-dir", "-d"),
) -> None:
    """Show per-family counts, disk usage, and license status."""
    idx = _open(index_dir)
    try:
        st = idx.status()
        typer.echo(f"index : {st.index_dir}")
        typer.echo(f"license: {st.license_status}   records: {st.total_records}   "
                   f"bytes: {st.total_bytes}")
        for name, s in st.families.items():
            typer.echo(f"  {name:<14} n={s.record_count:<7} {s.sig_bytes}B  {s.encoder}")
        typer.echo(f"timeline records: {st.timeline_records}")
    finally:
        idx.close()
