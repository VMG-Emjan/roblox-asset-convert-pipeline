"""Runs Blender headless with a fixed script + argument LIST (never a shell string)."""
from __future__ import annotations

import subprocess
from pathlib import Path

from . import config, security

BLENDER_DIR = Path(__file__).resolve().parent.parent / "blender"


class BlenderResult:
    def __init__(self, returncode: int, stdout: str, stderr: str):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr

    @property
    def ok(self) -> bool:
        return self.returncode == 0


def blender_available() -> tuple[bool, str]:
    try:
        p = subprocess.run(
            [config.BLENDER_BIN, "--version"],
            capture_output=True, text=True, timeout=30,
        )
        first = (p.stdout or "").splitlines()[0] if p.stdout else ""
        return p.returncode == 0, first.strip()
    except Exception as e:  # noqa: BLE001
        return False, str(e)


def run_script(script_name: str, script_args: list[str], timeout: int | None = None) -> BlenderResult:
    """Execute blender --background --python <blender/script_name> -- <args>.

    `script_args` are passed after `--` so Blender hands them to the script, not itself.
    Everything is an argv element: no shell, no interpolation, no injection surface.
    """
    script = BLENDER_DIR / script_name
    if not script.exists():
        return BlenderResult(1, "", f"script not found: {script_name}")
    cmd = [
        config.BLENDER_BIN,
        "--background",
        "--factory-startup",
        "--python-exit-code", "1",
        "--python", str(script),
        "--",
        *script_args,
    ]
    try:
        p = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout or config.JOB_TIMEOUT_SEC,
        )
        return BlenderResult(p.returncode, p.stdout or "", security.redact(p.stderr or ""))
    except subprocess.TimeoutExpired:
        return BlenderResult(124, "", f"blender timed out after {timeout or config.JOB_TIMEOUT_SEC}s")
    except Exception as e:  # noqa: BLE001
        return BlenderResult(1, "", security.redact(str(e)))
