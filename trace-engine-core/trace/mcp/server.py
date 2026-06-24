"""FastMCP server exposing the 7 TRACE tools over stdio.

Launch: `trace mcp` (or `python -m trace.mcp`). Register with Claude Code:
    claude mcp add trace -- trace mcp
    claude mcp add trace -- env TRACE_INDEX_DIR=/path trace mcp

The index singleton is loaded from TRACE_INDEX_DIR (default ~/.trace/default_index)
with all five families enabled. Tool names and response shapes are a contract
(TRACE_Agent_Integration_Guide.md). Logic lives in tools.py (no mcp dependency).
"""
from __future__ import annotations

import os
from typing import List, Optional

from trace import TraceIndex, config
from . import tools as T

_index: Optional[TraceIndex] = None


def get_index() -> TraceIndex:
    """Lazily open the shared index from TRACE_INDEX_DIR (all families enabled)."""
    global _index
    if _index is None:
        index_dir = os.environ.get("TRACE_INDEX_DIR", str(config.TRACE_INDEX_DIR))
        require_license = os.environ.get("TRACE_REQUIRE_LICENSE", "0") == "1"
        _index = TraceIndex(index_dir, families=list(T.ALL_FAMILIES),
                            require_license=require_license)
    return _index


def build_server():
    """Construct the FastMCP server (imports `mcp`; only call when serving)."""
    from mcp.server.fastmcp import FastMCP

    mcp = FastMCP("trace")

    @mcp.tool()
    def trace_ingest(text: str, family: str = "text_dated",
                     timestamp: Optional[float] = None, label: str = "",
                     metadata: Optional[dict] = None) -> dict:
        """Ingest a text document or note into the TRACE index so it is semantically
        searchable later. family='text_dated' for timestamped events, 'text_semantic'
        for undated knowledge, 'persona' for facts/preferences about a person."""
        return T.ingest(get_index(), text, family=family, timestamp=timestamp,
                        label=label, metadata=metadata)

    @mcp.tool()
    def trace_ingest_image(image_path: Optional[str] = None,
                           image_b64: Optional[str] = None,
                           timestamp: Optional[float] = None, label: str = "") -> dict:
        """Ingest an image into the TRACE visual index (file path or base64). A
        thumbnail is created automatically."""
        return T.ingest_image(get_index(), image_path=image_path, image_b64=image_b64,
                              timestamp=timestamp, label=label)

    @mcp.tool()
    def trace_ingest_document(file_path: str, family: str = "text_semantic",
                              chunk_size: int = 400, chunk_overlap: int = 50,
                              timestamp: Optional[float] = None, label: str = "") -> dict:
        """Ingest a text file (Markdown, plain text, extracted PDF text), automatically
        chunked for searchability. Use for documents, manuals, articles, or exports."""
        return T.ingest_document(get_index(), file_path, family=family,
                                 chunk_size=chunk_size, chunk_overlap=chunk_overlap,
                                 timestamp=timestamp, label=label)

    @mcp.tool()
    def trace_search(query: str, family: str = "text_dated", k: int = 10,
                     min_confidence: float = 0.05,
                     timestamp_start: Optional[float] = None,
                     timestamp_end: Optional[float] = None) -> dict:
        """Search the TRACE index by natural language. Returns semantically similar
        records. family='text_dated' for events, 'persona' for personal facts,
        'text_semantic' for knowledge, 'visual'/'gif_mood' for cross-modal."""
        return T.search(get_index(), query, family=family, k=k,
                        min_confidence=min_confidence,
                        timestamp_start=timestamp_start, timestamp_end=timestamp_end)

    @mcp.tool()
    def trace_search_image(query_text: Optional[str] = None,
                           image_path: Optional[str] = None, k: int = 5) -> dict:
        """Search the TRACE visual index by image or by text description (cross-modal:
        text can find visually similar images)."""
        return T.search_image(get_index(), query_text=query_text,
                              image_path=image_path, k=k)

    @mcp.tool()
    def trace_recall_at_time(timestamp: float, window_seconds: float = 7200.0,
                             families: Optional[List[str]] = None, k: int = 20) -> dict:
        """Retrieve all memories across all families near a timestamp (cross-modal
        temporal traversal). Ideal for 'what was happening on X date' queries."""
        return T.recall_at_time(get_index(), timestamp, window_seconds=window_seconds,
                                families=families, k=k)

    @mcp.tool()
    def trace_status() -> dict:
        """Return TRACE index status: per-family record counts, disk usage, license
        status, last check-in. Call before a large ingest to confirm health."""
        return T.status(get_index())

    return mcp


def main() -> None:
    build_server().run()


if __name__ == "__main__":
    main()
