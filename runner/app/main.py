"""FastAPI runner: convert Unity/Unreal/Meshy assets to Roblox-ready output + serve a QA viewer."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from fastapi import (
    BackgroundTasks, Depends, FastAPI, File, Form, Header, HTTPException,
    Query, UploadFile,
)
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import blender_executor, config, jobs, roblox_upload, security
from .models import JobCreated, JobRequest, JobStatus

app = FastAPI(title="roblox-asset-runner", version="1.0.0")

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

config.ensure_dirs()

_PREVIEWS = {"front", "back", "left", "right"}


def require_token(
    x_runner_token: str | None = Header(default=None),
    token: str | None = Query(default=None),
) -> None:
    """Guards mutating + job-data endpoints. Accepts header or ?token= (for n8n convenience)."""
    if not security.check_token(x_runner_token or token):
        raise HTTPException(status_code=401, detail="invalid or missing runner token")


@app.get("/health")
def health() -> dict:
    available, version = blender_executor.blender_available()
    return {
        "ok": True,
        "service": "roblox-asset-runner",
        "blender_available": available,
        "blender_version": version,
    }


def _save_upload(upload: UploadFile) -> Path:
    """Stream an upload into inbox with an enforced size cap and extension allowlist."""
    ext = security.safe_extension(upload.filename or "")
    slug = security.safe_slug(Path(upload.filename or "asset").stem)
    dest = config.INBOX / f"{slug}{ext}"
    limit = config.MAX_UPLOAD_MB * 1024 * 1024
    written = 0
    with dest.open("wb") as out:
        while chunk := upload.file.read(1 << 20):
            written += len(chunk)
            if written > limit:
                out.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(status_code=413, detail=f"upload exceeds {config.MAX_UPLOAD_MB}MB")
            out.write(chunk)
    return dest


@app.post("/v1/jobs", response_model=JobCreated, dependencies=[Depends(require_token)])
def create_job(
    background: BackgroundTasks,
    payload: str = Form(...),
    file: UploadFile | None = File(default=None),
) -> JSONResponse:
    try:
        req = JobRequest.model_validate_json(payload)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=422, detail=f"bad payload: {e}")

    security.safe_profile(req.profile)

    # Resolve source: uploaded file OR an existing inbox-relative path.
    if file is not None and file.filename:
        source = _save_upload(file)
    elif req.source_path:
        try:
            source = security.resolve_within(config.INBOX, req.source_path)
            security.safe_extension(source.name)
        except security.SecurityError as e:
            raise HTTPException(status_code=400, detail=str(e))
        if not source.exists():
            raise HTTPException(status_code=404, detail="source_path not found in inbox")
    else:
        raise HTTPException(status_code=400, detail="provide a file upload or source_path")

    request_dict = req.model_dump()
    request_dict["asset_slug"] = security.safe_slug(req.asset_name)
    state = jobs.create_job(source, request_dict)

    background.add_task(jobs.process_job, state["job_id"])
    return JSONResponse(
        status_code=202,
        content={
            "job_id": state["job_id"],
            "status": JobStatus.queued.value,
            "status_url": f"/v1/jobs/{state['job_id']}",
        },
    )


@app.get("/v1/jobs/{job_id}", dependencies=[Depends(require_token)])
def get_job(job_id: str) -> dict:
    state = jobs.load_state(job_id)
    if state is None:
        raise HTTPException(status_code=404, detail="job not found")
    manifest_path = jobs.job_dir(job_id) / "manifest.json"
    validation_path = jobs.job_dir(job_id) / "validation-report.json"
    out = dict(state)
    if manifest_path.exists():
        out["manifest"] = json.loads(manifest_path.read_text(encoding="utf-8"))
    if validation_path.exists():
        out["validation"] = json.loads(validation_path.read_text(encoding="utf-8"))
    out["viewer_url"] = f"/v1/jobs/{job_id}/viewer"
    return out


@app.post("/v1/jobs/{job_id}/approve", dependencies=[Depends(require_token)])
def approve_job(job_id: str) -> dict:
    state = jobs.approve(job_id)
    if state is None:
        raise HTTPException(status_code=404, detail="job not found")
    return {"job_id": job_id, "status": state["status"], "review": state["review"]}


@app.post("/v1/jobs/{job_id}/reject", dependencies=[Depends(require_token)])
def reject_job(job_id: str, reason: str = Form(default="")) -> dict:
    state = jobs.reject(job_id, reason)
    if state is None:
        raise HTTPException(status_code=404, detail="job not found")
    return {"job_id": job_id, "status": state["status"]}


@app.post("/v1/jobs/{job_id}/roblox-upload", dependencies=[Depends(require_token)])
def roblox_upload_job(job_id: str, dry_run: bool = Query(default=True)) -> dict:
    """Faz 4 Open Cloud upload. dry_run=true (default) never sends; recomputes gate + builds request."""
    return roblox_upload.upload(job_id, dry_run=dry_run)


# --- Read-only asset endpoints: open on localhost so a browser can render the viewer ---

@app.get("/v1/jobs/{job_id}/preview/{view}")
def preview(job_id: str, view: str) -> FileResponse:
    if view not in _PREVIEWS:
        raise HTTPException(status_code=404, detail="unknown view")
    png = jobs.job_dir(job_id) / "output" / f"preview_{view}.png"
    if not png.exists():
        raise HTTPException(status_code=404, detail="preview not ready")
    return FileResponse(str(png), media_type="image/png")


@app.get("/v1/jobs/{job_id}/model.glb")
def model_glb(job_id: str) -> FileResponse:
    glb = jobs.job_dir(job_id) / "output" / "asset_roblox.glb"
    if not glb.exists():
        raise HTTPException(status_code=404, detail="glb not ready")
    return FileResponse(str(glb), media_type="model/gltf-binary")


@app.get("/v1/jobs/{job_id}/viewer", response_class=HTMLResponse)
def viewer(job_id: str) -> HTMLResponse:
    state = jobs.load_state(job_id)
    if state is None:
        raise HTTPException(status_code=404, detail="job not found")
    jd = jobs.job_dir(job_id)
    data = {"job_id": job_id, "status": state["status"], "original_filename": state.get("original_filename")}
    mpath = jd / "manifest.json"
    vpath = jd / "validation-report.json"
    data["manifest"] = json.loads(mpath.read_text(encoding="utf-8")) if mpath.exists() else None
    data["validation"] = json.loads(vpath.read_text(encoding="utf-8")) if vpath.exists() else None
    data["config"] = {
        "max_triangles": config.MAX_TRIANGLES,
        "roblox_max_file_mb": config.ROBLOX_MAX_FILE_MB,
        "default_texture_size": config.DEFAULT_TEXTURE_SIZE,
    }
    html = (STATIC_DIR / "viewer.html").read_text(encoding="utf-8")
    html = html.replace("__JOB_ID__", job_id).replace(
        "__JOB_DATA__", json.dumps(data, ensure_ascii=False)
    )
    return HTMLResponse(html)
