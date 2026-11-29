"""Runtime configuration, read once from the environment."""
from __future__ import annotations

import os
from pathlib import Path


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


DATA_ROOT = Path(os.environ.get("DATA_ROOT", "/data")).resolve()
BLENDER_BIN = os.environ.get("BLENDER_BIN", "/opt/blender/blender")

RUNNER_TOKEN = os.environ.get("RUNNER_TOKEN", "")

MAX_UPLOAD_MB = _int("MAX_UPLOAD_MB", 200)
MAX_CONCURRENT_JOBS = _int("MAX_CONCURRENT_JOBS", 1)
JOB_TIMEOUT_SEC = _int("JOB_TIMEOUT_SEC", 600)
MAX_TRIANGLES = _int("MAX_TRIANGLES", 20000)
DEFAULT_TEXTURE_SIZE = _int("DEFAULT_TEXTURE_SIZE", 1024)
ROBLOX_MAX_FILE_MB = _int("ROBLOX_MAX_FILE_MB", 20)

# Only these extensions may enter the pipeline.
ALLOWED_EXTENSIONS = {".fbx", ".glb", ".gltf", ".obj"}

# Allowlisted conversion profiles. Free-form profiles are rejected.
ALLOWED_PROFILES = {"roblox_static_prop"}

# Directory layout under DATA_ROOT.
INBOX = DATA_ROOT / "inbox"
JOBS = DATA_ROOT / "jobs"
QUARANTINE = DATA_ROOT / "quarantine"
APPROVED = DATA_ROOT / "approved"


def ensure_dirs() -> None:
    for d in (INBOX, JOBS, QUARANTINE, APPROVED):
        d.mkdir(parents=True, exist_ok=True)
