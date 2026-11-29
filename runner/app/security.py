"""Path-safety, auth, and log redaction. No free-form shell/Python is ever accepted."""
from __future__ import annotations

import hmac
import re
from pathlib import Path

from . import config


class SecurityError(Exception):
    """Raised on any path-traversal, extension, or profile violation."""


def check_token(provided: str | None) -> bool:
    """Constant-time shared-secret comparison. Empty configured token = deny all."""
    if not config.RUNNER_TOKEN:
        return False
    if not provided:
        return False
    return hmac.compare_digest(provided, config.RUNNER_TOKEN)


def safe_extension(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in config.ALLOWED_EXTENSIONS:
        raise SecurityError(f"extension not allowed: {ext or '(none)'}")
    return ext


def safe_profile(profile: str) -> str:
    if profile not in config.ALLOWED_PROFILES:
        raise SecurityError(f"profile not allowed: {profile}")
    return profile


def resolve_within(root: Path, relative: str) -> Path:
    """Resolve `relative` under `root`, rejecting traversal and symlink escape.

    Returns an absolute path guaranteed to sit inside `root`.
    """
    root = root.resolve()
    parts = re.split(r"[\\/]+", relative)
    if relative.startswith(("/", "\\")) or ".." in parts:
        raise SecurityError(f"illegal path component: {relative}")
    candidate = (root / relative).resolve()
    # `resolve()` follows symlinks; verify the real path is still under root.
    if root not in candidate.parents and candidate != root:
        raise SecurityError(f"path escapes data root: {relative}")
    return candidate


def safe_slug(name: str) -> str:
    """ASCII slug for filenames; original name is preserved in the manifest."""
    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", name.strip()).strip("_")
    return slug[:64] or "asset"


# Patterns scrubbed from any text before it lands in a log or manifest.
# Keep the key label, drop the value.
_KV_PATTERN = re.compile(
    r"(?i)\b(api[_-]?key|authorization|x-api-key|cookie|token|secret)\b(\s*[:=]\s*)\S+"
)
_BEARER_PATTERN = re.compile(r"(?i)\bbearer\s+\S+")
_AWS_PATTERN = re.compile(r"(?i)\bAKIA[0-9A-Z]{16}\b")


def redact(text: str) -> str:
    if not text:
        return text
    out = _BEARER_PATTERN.sub("Bearer [REDACTED]", text)
    out = _KV_PATTERN.sub(lambda m: f"{m.group(1)}{m.group(2)}[REDACTED]", out)
    out = _AWS_PATTERN.sub("[REDACTED]", out)
    return out
