"""File-backed job store + the convert→validate pipeline (runner side)."""
from __future__ import annotations

import json
import shutil
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import blender_executor, config, validate
from .models import JobStatus

_semaphore = threading.Semaphore(config.MAX_CONCURRENT_JOBS)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_job_id() -> str:
    return str(uuid.uuid4())


def job_dir(job_id: str) -> Path:
    return config.JOBS / job_id


def _state_path(job_id: str) -> Path:
    return job_dir(job_id) / "state.json"


def load_state(job_id: str) -> dict[str, Any] | None:
    p = _state_path(job_id)
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def save_state(state: dict[str, Any]) -> None:
    p = _state_path(state["job_id"])
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def _set_status(state: dict, status: JobStatus, **extra) -> None:
    state["status"] = status.value
    state["updated_at"] = _now()
    state.update(extra)
    save_state(state)


def create_job(source_file: Path, request: dict) -> dict:
    """Copy the source read-only into the job dir and register a queued job."""
    job_id = new_job_id()
    jd = job_dir(job_id)
    (jd / "source").mkdir(parents=True, exist_ok=True)
    (jd / "output").mkdir(parents=True, exist_ok=True)

    src_copy = jd / "source" / source_file.name
    shutil.copy2(source_file, src_copy)  # original never modified

    state = {
        "job_id": job_id,
        "created_at": _now(),
        "updated_at": _now(),
        "status": JobStatus.queued.value,
        "request": request,
        "source_copy": str(src_copy.relative_to(config.DATA_ROOT)),
        "original_filename": source_file.name,
        "review": {"manual_review_required": False, "user_approved": False, "approved_at": None},
        "error": None,
    }
    save_state(state)
    return state


def _sha256(path: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def process_job(job_id: str) -> None:
    """Full pipeline. Runs in a background thread; guarded by the concurrency semaphore."""
    with _semaphore:
        state = load_state(job_id)
        if state is None:
            return
        jd = job_dir(job_id)
        src = config.DATA_ROOT / state["source_copy"]
        outdir = jd / "output"
        req = state["request"]

        try:
            # --- inspect ---
            _set_status(state, JobStatus.inspecting)
            insp_out = jd / "inspection.json"
            r = blender_executor.run_script(
                "inspect_asset.py",
                ["--input", str(src), "--out", str(insp_out)],
            )
            if not r.ok or not insp_out.exists():
                return _fail(state, "inspecting", r)
            inspection = json.loads(insp_out.read_text(encoding="utf-8"))

            # --- convert + glb + preview ---
            _set_status(state, JobStatus.converting)
            slug = req.get("asset_slug") or "asset"
            r = blender_executor.run_script(
                "process_asset.py",
                [
                    "--input", str(src),
                    "--outdir", str(outdir),
                    "--profile", req.get("profile", "roblox_static_prop"),
                    "--max-tri", str(config.MAX_TRIANGLES),
                    "--tex-size", str(config.DEFAULT_TEXTURE_SIZE),
                    "--slug", slug,
                ],
            )
            conv_out = outdir / "conversion.json"
            if not r.ok or not conv_out.exists():
                return _fail(state, "converting", r)
            conversion = json.loads(conv_out.read_text(encoding="utf-8"))

            # --- validate (pure python) ---
            _set_status(state, JobStatus.validating)
            output_fbx = None
            if conversion.get("output_fbx"):
                output_fbx = config.DATA_ROOT / conversion["output_fbx"]
            license_status = req.get("license", {}).get("status", "missing")
            validation = validate.compute_validation(inspection, conversion, license_status, output_fbx)
            (jd / "validation-report.json").write_text(
                json.dumps(validation, indent=2, ensure_ascii=False), encoding="utf-8"
            )

            # --- manifest ---
            source_block = {
                "platform": req.get("source_platform", "other"),
                "original_filename": state["original_filename"],
                "sha256": _sha256(src),
                "license_type": req.get("license", {}).get("type", "unknown"),
                "license_status": license_status,
                "license_proof_path": req.get("license", {}).get("proof_path"),
                "attribution_required": req.get("license", {}).get("attribution_required", False),
                "attribution_text": req.get("license", {}).get("attribution_text"),
            }
            roblox_block = {
                "publish_allowed": False,
                "asset_id": None,
                "operation_id": None,
                "moderation_state": None,
            }
            manifest = validate.build_manifest(
                job_id=job_id,
                created_at=state["created_at"],
                source=source_block,
                inspection=inspection,
                conversion=conversion,
                validation=validation,
                review=state["review"],
                roblox=roblox_block,
            )
            (jd / "manifest.json").write_text(
                json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
            )

            # Forbidden license -> quarantine, otherwise wait for human review.
            if license_status == "forbidden":
                _set_status(state, JobStatus.quarantined)
            else:
                _set_status(state, JobStatus.awaiting_review)

        except Exception as e:  # noqa: BLE001
            from . import security
            _set_status(state, JobStatus.failed, error={"stage": "pipeline", "detail": security.redact(str(e))})


def _fail(state: dict, stage: str, r: "blender_executor.BlenderResult") -> None:
    from . import security
    tail = security.redact((r.stderr or "")[-1500:])
    _set_status(
        state,
        JobStatus.failed,
        error={"stage": stage, "exit_code": r.returncode, "stderr_tail": tail, "job_id": state["job_id"]},
    )


def approve(job_id: str) -> dict | None:
    state = load_state(job_id)
    if state is None:
        return None
    state["review"]["user_approved"] = True
    state["review"]["approved_at"] = _now()
    # Recompute publish gate honestly from the manifest on disk.
    jd = job_dir(job_id)
    mpath = jd / "manifest.json"
    if mpath.exists():
        manifest = json.loads(mpath.read_text(encoding="utf-8"))
        license_status = manifest["source"]["license_status"]
        allowed = validate.compute_publish_allowed(manifest["validation"], license_status, True)
        manifest["roblox"]["publish_allowed"] = allowed
        manifest["review"] = state["review"]
        mpath.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    _set_status(state, JobStatus.approved)
    return state


def reject(job_id: str, reason: str) -> dict | None:
    state = load_state(job_id)
    if state is None:
        return None
    state["review"]["reject_reason"] = reason  # files are retained, not deleted
    _set_status(state, JobStatus.rejected)
    return state
