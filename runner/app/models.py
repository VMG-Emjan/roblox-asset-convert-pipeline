"""Request/response schemas and the job status vocabulary."""
from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class JobStatus(str, Enum):
    queued = "queued"
    inspecting = "inspecting"
    converting = "converting"
    validating = "validating"
    rendering_preview = "rendering_preview"
    awaiting_review = "awaiting_review"
    approved = "approved"
    rejected = "rejected"
    failed = "failed"
    quarantined = "quarantined"


class LicenseInfo(BaseModel):
    type: str = "unknown"
    proof_path: Optional[str] = None
    attribution_required: bool = False
    attribution_text: Optional[str] = None
    # verified | missing | forbidden | needs_review
    status: str = "missing"


class JobRequest(BaseModel):
    # Either source_path (already in inbox) or an uploaded file (multipart) is used.
    source_path: Optional[str] = None
    asset_name: str = Field(default="asset")
    source_platform: str = "other"
    license: LicenseInfo = Field(default_factory=LicenseInfo)
    profile: str = "roblox_static_prop"
    requested_output: str = "fbx"
    publish_after_approval: bool = False


class JobCreated(BaseModel):
    job_id: str
    status: JobStatus
    status_url: str
