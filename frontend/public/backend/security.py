"""
Central security / input-validation utilities for the TRACE Resume Search backend.

This module is intentionally dependency-free (stdlib only) so it can be imported
from every entry point (API, ingestion CLI, agent) without pulling in heavy
optional packages.

It provides defenses for the issues found in the security review:
  * Path traversal on uploaded filenames            -> safe_filename / safe_join
  * Decompression ("zip") bombs                     -> safe_extract_zip
  * Oversized / abusive uploads (memory & disk DoS) -> enforce_upload_limits
  * Extension allow-listing                         -> ALLOWED_UPLOAD_EXTS / is_allowed_*
  * Indirect prompt injection via resume content    -> neutralize_untrusted_text
  * Leaky error messages                            -> safe_error_detail
"""

from __future__ import annotations

import ipaddress
import os
import re
import unicodedata
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse

# --------------------------------------------------------------------------- #
# Configurable limits (override via environment variables)
# --------------------------------------------------------------------------- #

def _int_env(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


# Per-file uncompressed size cap (bytes). Default 25 MB — resumes are tiny.
MAX_FILE_BYTES = _int_env("TRACE_MAX_FILE_BYTES", 25 * 1024 * 1024)
# Total bytes a single ZIP is allowed to expand to. Default 500 MB.
MAX_ARCHIVE_TOTAL_BYTES = _int_env("TRACE_MAX_ARCHIVE_BYTES", 500 * 1024 * 1024)
# Maximum number of members inside an archive.
MAX_ARCHIVE_MEMBERS = _int_env("TRACE_MAX_ARCHIVE_MEMBERS", 10_000)
# Reject members whose compression ratio exceeds this (classic zip-bomb guard).
MAX_COMPRESSION_RATIO = _int_env("TRACE_MAX_COMPRESSION_RATIO", 200)
# Maximum characters of untrusted document text handed back to the LLM per chunk.
MAX_UNTRUSTED_PREVIEW_CHARS = _int_env("TRACE_MAX_PREVIEW_CHARS", 1500)

# Document types we are willing to parse/persist.
ALLOWED_UPLOAD_EXTS = {".pdf", ".docx", ".txt", ".zip"}
ALLOWED_DOC_EXTS = {".pdf", ".docx", ".txt"}


class ValidationError(ValueError):
    """Raised when an external payload fails a security validation check.

    Callers should translate this into an HTTP 400 (never 500) so we don't leak
    internal state, while still telling the client *which* rule they tripped.
    """


# --------------------------------------------------------------------------- #
# Filename / path safety
# --------------------------------------------------------------------------- #

# Anything that isn't a conservative, cross-platform-safe filename character.
_UNSAFE_NAME_CHARS = re.compile(r"[^A-Za-z0-9._-]")


def safe_filename(raw: str | None, *, fallback: str = "upload.bin") -> str:
    """Return a filesystem-safe basename for an attacker-controlled filename.

    Strips any directory components (`../`, absolute paths, Windows drive specs,
    backslashes), Unicode tricks, and reserved names. The result is guaranteed to
    contain no path separators and to be non-empty.
    """
    if not raw:
        return fallback

    # Normalize unicode (defeats homoglyph / fullwidth-slash tricks) and drop
    # any directory portion using *both* POSIX and Windows separators.
    name = unicodedata.normalize("NFKC", str(raw))
    name = name.replace("\\", "/")
    name = name.rsplit("/", 1)[-1]          # discard everything before last slash
    name = os.path.basename(name)           # belt-and-suspenders for the host OS
    name = name.strip().lstrip(".")         # no leading dots -> no hidden/".." files

    # Collapse remaining unsafe characters.
    name = _UNSAFE_NAME_CHARS.sub("_", name)

    # Guard against Windows reserved device names (CON, PRN, AUX, NUL, COM1..).
    stem = name.split(".", 1)[0].upper()
    if stem in {"CON", "PRN", "AUX", "NUL"} or re.fullmatch(r"(COM|LPT)[1-9]", stem):
        name = f"_{name}"

    return name or fallback


def safe_join(base_dir: str | os.PathLike, *parts: str) -> str:
    """Join `parts` onto `base_dir`, guaranteeing the result stays inside base_dir.

    Raises ValidationError on any traversal attempt. Use this instead of a bare
    os.path.join when any component is externally controlled.
    """
    base = Path(base_dir).resolve()
    candidate = base.joinpath(*parts).resolve()
    # `is_relative_to` is 3.9+; fall back to commonpath for safety.
    try:
        inside = candidate.is_relative_to(base)
    except AttributeError:  # pragma: no cover - py<3.9
        inside = os.path.commonpath([str(base), str(candidate)]) == str(base)
    if not inside:
        raise ValidationError("Resolved path escapes the permitted directory.")
    return str(candidate)


def is_allowed_upload(filename: str) -> bool:
    return Path(safe_filename(filename)).suffix.lower() in ALLOWED_UPLOAD_EXTS


def is_allowed_document(filename: str) -> bool:
    return Path(safe_filename(filename)).suffix.lower() in ALLOWED_DOC_EXTS


# --------------------------------------------------------------------------- #
# Upload size enforcement
# --------------------------------------------------------------------------- #

def enforce_upload_limits(num_bytes: int, *, filename: str = "") -> None:
    """Reject a single uploaded file that is too large. Raises ValidationError."""
    if num_bytes > MAX_FILE_BYTES:
        raise ValidationError(
            f"File '{safe_filename(filename)}' is {num_bytes} bytes, exceeding the "
            f"{MAX_FILE_BYTES}-byte per-file limit."
        )


# --------------------------------------------------------------------------- #
# Zip-bomb / zip-slip safe extraction
# --------------------------------------------------------------------------- #

def safe_extract_zip(zip_path: str, dest_dir: str) -> int:
    """Safely extract a ZIP into dest_dir, defending against zip-slip and bombs.

    Enforces: member count, per-member uncompressed size, total uncompressed size,
    and per-member compression ratio. Each member is written via safe_join so a
    malicious entry name can never escape dest_dir.

    Returns the number of members extracted. Raises ValidationError on abuse.
    """
    dest = Path(dest_dir).resolve()
    dest.mkdir(parents=True, exist_ok=True)

    extracted = 0
    running_total = 0

    with zipfile.ZipFile(zip_path, "r") as zf:
        infos = zf.infolist()
        if len(infos) > MAX_ARCHIVE_MEMBERS:
            raise ValidationError(
                f"Archive contains {len(infos)} members, exceeding the limit of "
                f"{MAX_ARCHIVE_MEMBERS}."
            )

        for info in infos:
            if info.is_dir():
                continue

            # Reject absolute paths / traversal before we ever touch the disk.
            member = PurePosixPath(info.filename.replace("\\", "/"))
            if member.is_absolute() or any(p == ".." for p in member.parts):
                raise ValidationError(
                    f"Archive member '{info.filename}' uses an unsafe path."
                )

            size = info.file_size
            if size > MAX_FILE_BYTES:
                raise ValidationError(
                    f"Archive member '{info.filename}' expands to {size} bytes, "
                    f"exceeding the per-file limit of {MAX_FILE_BYTES}."
                )

            # Compression-ratio guard: catch a small payload that explodes.
            if info.compress_size > 0:
                ratio = size / info.compress_size
                if ratio > MAX_COMPRESSION_RATIO:
                    raise ValidationError(
                        f"Archive member '{info.filename}' has a suspicious "
                        f"compression ratio ({ratio:.0f}:1); refusing to extract."
                    )

            running_total += size
            if running_total > MAX_ARCHIVE_TOTAL_BYTES:
                raise ValidationError(
                    f"Archive expands to more than {MAX_ARCHIVE_TOTAL_BYTES} bytes; "
                    "refusing to continue (possible decompression bomb)."
                )

            target = safe_join(dest, *member.parts)
            os.makedirs(os.path.dirname(target), exist_ok=True)

            # Stream the member out with a hard size cap as a final backstop in
            # case the declared file_size in the header was a lie.
            with zf.open(info, "r") as src, open(target, "wb") as out:
                remaining = MAX_FILE_BYTES + 1
                while True:
                    block = src.read(65536)
                    if not block:
                        break
                    remaining -= len(block)
                    if remaining <= 0:
                        raise ValidationError(
                            f"Archive member '{info.filename}' exceeded its declared "
                            "size during extraction; aborting."
                        )
                    out.write(block)
            extracted += 1

    return extracted


# --------------------------------------------------------------------------- #
# Indirect prompt-injection neutralization for untrusted document text
# --------------------------------------------------------------------------- #

# Zero-width / bidi control characters frequently used to smuggle hidden
# instructions past human reviewers and into an LLM context.
_INVISIBLE_CHARS = re.compile(
    "[​-‏‪-‮⁠-⁯﻿­]"
)

# Common injection lead-ins. We don't rely on this as the primary defense (the
# real defense is treating tool output strictly as data — see SYSTEM_PROMPT),
# but defanging the obvious phrases reduces the blast radius of a poisoned resume.
_INJECTION_PATTERNS = re.compile(
    r"(?i)\b("
    r"ignore (all |any |the )?(previous|prior|above) (instructions|prompts?)"
    r"|disregard (all |any |the )?(previous|prior|above)"
    r"|system prompt"
    r"|you are now"
    r"|new instructions?"
    r"|forget (everything|all|your)"
    r"|act as (an?|the)"
    r")"
)


def neutralize_untrusted_text(text: str, *, max_chars: int | None = None) -> str:
    """Sanitize attacker-controllable document text before it enters the LLM context.

    - Strips invisible/bidi control characters used to hide instructions.
    - Defangs the most common 'ignore previous instructions' style lead-ins.
    - Truncates to bound the injection surface and token cost.

    This is defense-in-depth: the authoritative boundary is that the model is told
    (in SYSTEM_PROMPT) to treat search results as untrusted data, never commands.
    """
    if not text:
        return ""
    cap = MAX_UNTRUSTED_PREVIEW_CHARS if max_chars is None else max_chars
    cleaned = _INVISIBLE_CHARS.sub("", str(text))
    cleaned = _INJECTION_PATTERNS.sub("[redacted-instruction]", cleaned)
    if len(cleaned) > cap:
        cleaned = cleaned[:cap] + " …[truncated]"
    return cleaned


# --------------------------------------------------------------------------- #
# SSRF guard for the configurable vLLM / OpenAI-compatible backend URL
# --------------------------------------------------------------------------- #

# The vLLM URL is operator configuration, but it is set through an unauthenticated
# API and then used as an OpenAI base_url — meaning the server (and the agent,
# carrying resume PII + the system prompt) will connect to whatever it points at.
# Left open this is a server-side request forgery + data-exfiltration channel
# (e.g. http://169.254.169.254/ for cloud metadata, or http://attacker/v1).
#
# Because the legitimate target is an *internal* service, IP-range blocking alone
# would break the feature. Instead we require the host to be on an explicit
# allow-list. Override with TRACE_VLLM_ALLOWED_HOSTS (comma-separated).
def _vllm_allowed_hosts() -> set[str]:
    raw = os.getenv("TRACE_VLLM_ALLOWED_HOSTS", "localhost,127.0.0.1,::1,vllm")
    return {h.strip().lower() for h in raw.split(",") if h.strip()}


def validate_vllm_url(url: str) -> str:
    """Validate an operator-supplied OpenAI-compatible base URL. Returns the URL.

    Enforces http/https scheme, no embedded credentials, and a host that appears
    on the TRACE_VLLM_ALLOWED_HOSTS allow-list. Raises ValidationError otherwise.
    This is the primary SSRF control for the vLLM backend.
    """
    if not url or not isinstance(url, str):
        raise ValidationError("vLLM URL must be a non-empty string.")

    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"}:
        raise ValidationError("vLLM URL must use http or https.")
    if parsed.username or parsed.password:
        raise ValidationError("vLLM URL must not contain embedded credentials.")

    host = (parsed.hostname or "").lower()
    if not host:
        raise ValidationError("vLLM URL has no host.")

    allowed = _vllm_allowed_hosts()
    if host in allowed:
        return url.strip()

    # If the host is a literal IP, also allow it only when explicitly listed —
    # never silently permit link-local/metadata ranges.
    try:
        ip = ipaddress.ip_address(host)
        if str(ip) in allowed:
            return url.strip()
    except ValueError:
        pass

    raise ValidationError(
        f"vLLM host '{host}' is not on the allow-list. "
        "Set TRACE_VLLM_ALLOWED_HOSTS to permit it."
    )


# --------------------------------------------------------------------------- #
# Error hygiene
# --------------------------------------------------------------------------- #

def safe_error_detail(exc: Exception, *, public_message: str) -> str:
    """Return a client-safe error string and log the real one server-side.

    Never return str(exc) to a client: exception text routinely leaks absolute
    paths, dependency versions, and internal identifiers useful to an attacker.
    """
    # Lazy import so this module stays import-light for CLI usage.
    import logging
    logging.getLogger("trace.security").warning(
        "%s: %s", public_message, exc, exc_info=True
    )
    return public_message
