"""Roblox Open Cloud upload (Faz 4). Dry-run by default; never sends without key + explicit flag."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from . import config, jobs, security, validate

ASSETS_URL = "https://apis.roblox.com/assets/v1/assets"
OPERATIONS_URL = "https://apis.roblox.com/assets/v1/operations"


def _key() -> str:
    return os.environ.get("ROBLOX_API_KEY", "")


def _proxy_url() -> str | None:
    """Return the optional proxy used only for Roblox Open Cloud calls."""
    return os.environ.get("ROBLOX_PROXY_URL", "").strip() or None


def _creator_block() -> dict:
    creator_id = os.environ.get("ROBLOX_CREATOR_ID", "")
    creator_type = os.environ.get("ROBLOX_CREATOR_TYPE", "User")
    if creator_type.lower() == "group":
        return {"groupId": creator_id}
    return {"userId": creator_id}


def _build_request_json(manifest: dict, display_name: str) -> dict:
    return {
        "assetType": "Model",
        "displayName": display_name[:50],
        "description": f"Converted via roblox-asset-pipeline job {manifest['job_id']}",
        "creationContext": {"creator": _creator_block()},
    }


def prepare(job_id: str) -> dict:
    """Recompute the publish gate and assemble the exact request. No network here."""
    state = jobs.load_state(job_id)
    if state is None:
        return {"ok": False, "error": "job not found"}
    mpath = jobs.job_dir(job_id) / "manifest.json"
    if not mpath.exists():
        return {"ok": False, "error": "manifest not found"}
    manifest = json.loads(mpath.read_text(encoding="utf-8"))

    license_status = manifest["source"]["license_status"]
    user_approved = manifest["review"].get("user_approved", False)
    allowed = validate.compute_publish_allowed(manifest["validation"], license_status, user_approved)

    fbx_rel = manifest["conversion"].get("output_path")
    fbx = (config.DATA_ROOT / fbx_rel) if fbx_rel else None
    request_json = _build_request_json(manifest, state["request"].get("asset_name", "asset"))

    return {
        "ok": True,
        "publish_allowed": allowed,
        "manifest": manifest,
        "fbx_path": str(fbx) if fbx else None,
        "fbx_exists": bool(fbx and fbx.exists()),
        "request_json": request_json,
        "has_api_key": bool(_key()),
        "creator_configured": bool(os.environ.get("ROBLOX_CREATOR_ID", "")),
        "proxy_configured": bool(_proxy_url()),
    }


def upload(job_id: str, dry_run: bool = True) -> dict:
    """Upload to Open Cloud. Sends ONLY when dry_run=False AND key present AND gate passes."""
    prep = prepare(job_id)
    if not prep.get("ok"):
        return prep

    summary = {
        "job_id": job_id,
        "endpoint": ASSETS_URL,
        "request_json": prep["request_json"],
        "publish_allowed": prep["publish_allowed"],
        "fbx_exists": prep["fbx_exists"],
        "has_api_key": prep["has_api_key"],
        "proxy_configured": prep["proxy_configured"],
    }

    # Hard gates before any network call.
    if not prep["publish_allowed"]:
        return {**summary, "status": "BLOCKED", "reason": "publish gate failed (blocking errors / license / approval)"}
    if not prep["fbx_exists"]:
        return {**summary, "status": "BLOCKED", "reason": "fbx output missing"}
    if dry_run or not prep["has_api_key"] or not prep["creator_configured"]:
        return {
            **summary,
            "status": "DRY_RUN — GÖNDERİLMEDİ",
            "note": "Set ROBLOX_API_KEY + ROBLOX_CREATOR_ID and call with dry_run=false to send.",
        }

    # --- real send (key present, gate passed, dry_run false) ---
    import httpx

    fbx = Path(prep["fbx_path"])
    files = {
        "request": (None, json.dumps(prep["request_json"]), "application/json"),
        "fileContent": (fbx.name, fbx.read_bytes(), "model/fbx"),
    }
    headers = {"x-api-key": _key()}
    try:
        with httpx.Client(timeout=120, proxy=_proxy_url()) as client:
            r = client.post(ASSETS_URL, headers=headers, files=files)
            if r.status_code >= 400:
                return {**summary, "status": "FAILED", "http_status": r.status_code,
                        "detail": security.redact(r.text[:800])}
            op = r.json()
            operation_id = op.get("operationId") or op.get("path", "").split("/")[-1]
            asset_id, moderation = _poll_operation(client, operation_id, headers)
    except Exception as e:  # noqa: BLE001
        return {**summary, "status": "FAILED", "detail": security.redact(str(e))}

    # Persist result into the manifest.
    mpath = jobs.job_dir(job_id) / "manifest.json"
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    manifest["roblox"].update({
        "publish_allowed": True, "asset_id": asset_id,
        "operation_id": operation_id, "moderation_state": moderation,
    })
    mpath.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    return {**summary, "status": "UPLOADED", "asset_id": asset_id,
            "operation_id": operation_id, "moderation_state": moderation}


def _poll_operation(client, operation_id: str, headers: dict, tries: int = 20):
    for _ in range(tries):
        r = client.get(f"{OPERATIONS_URL}/{operation_id}", headers=headers)
        if r.status_code < 400:
            data = r.json()
            if data.get("done"):
                resp = data.get("response", {})
                asset_id = resp.get("assetId")
                moderation = resp.get("moderationResult", {}).get("moderationState")
                return asset_id, moderation
        time.sleep(3)
    return None, "pending"
