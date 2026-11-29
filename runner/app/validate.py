"""Pure-Python validator + manifest builder. No Blender here (runs even if Blender absent)."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import config


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def compute_validation(
    inspection: dict[str, Any],
    conversion: dict[str, Any],
    license_status: str,
    output_path: Path | None,
) -> dict[str, Any]:
    """Apply blocking/warning rules from the handoff spec. Pure and deterministic."""
    blocking: list[str] = []
    warnings: list[str] = []

    meshes = inspection.get("meshes", [])
    if not meshes and inspection.get("mesh_count", 0) == 0:
        blocking.append("no_mesh_found")

    # Output existence + size
    if output_path is None or not output_path.exists() or output_path.stat().st_size == 0:
        blocking.append("output_missing_or_empty")
    else:
        size_mb = output_path.stat().st_size / (1024 * 1024)
        if size_mb > config.ROBLOX_MAX_FILE_MB:
            blocking.append(f"output_exceeds_{config.ROBLOX_MAX_FILE_MB}mb ({size_mb:.1f}MB)")

    # Per-mesh triangle ceiling (after optimization)
    for m in conversion.get("meshes_after", []):
        tris = m.get("triangles", 0)
        if tris > config.MAX_TRIANGLES:
            blocking.append(f"mesh_over_triangle_limit: {m.get('name','?')}={tris}")

    if conversion.get("missing_required_texture"):
        blocking.append("missing_required_texture")

    if license_status == "forbidden":
        blocking.append("license_forbidden")

    # --- Warnings ---
    if license_status in ("missing", "needs_review"):
        warnings.append(f"license_{license_status}")
    if inspection.get("max_uv_sets", 1) > 1:
        warnings.append("multiple_uv_sets")
    if inspection.get("material_count", 0) > 1:
        warnings.append("multiple_material_slots")
    if inspection.get("has_rig"):
        warnings.append("armature_present")
    if inspection.get("has_animation"):
        warnings.append("animation_present")
    if inspection.get("has_shape_keys"):
        warnings.append("shape_keys_present")
    # Prefer post-conversion texture sizes (after auto-downscale); fall back to inspection.
    tex_list = conversion.get("textures_after") or inspection.get("textures", [])
    for tex in tex_list:
        w, h = tex.get("width", 0), tex.get("height", 0)
        if max(w, h) > config.DEFAULT_TEXTURE_SIZE:
            warnings.append(f"large_texture: {tex.get('name','?')} {w}x{h}")
    if conversion.get("textures_resized"):
        n = len(conversion["textures_resized"])
        warnings.append(f"textures_downscaled_to_{config.DEFAULT_TEXTURE_SIZE}: {n}")
    if conversion.get("normal_direction") == "unknown":
        warnings.append("normal_map_direction_ambiguous")
    if conversion.get("decimate_loss_ratio", 0) > 0.4:
        warnings.append(f"high_decimate_loss: {conversion['decimate_loss_ratio']:.2f}")
    warnings.append("no_collision_defined")  # MVP always flags this

    return {
        "passed": len(blocking) == 0,
        "blocking_errors": blocking,
        "warnings": warnings,
        "checked_at": _now(),
    }


def compute_publish_allowed(validation: dict, license_status: str, user_approved: bool) -> bool:
    return (
        len(validation.get("blocking_errors", [])) == 0
        and license_status == "verified"
        and user_approved is True
    )


def build_manifest(
    *,
    job_id: str,
    created_at: str,
    source: dict,
    inspection: dict,
    conversion: dict,
    validation: dict,
    review: dict,
    roblox: dict,
) -> dict[str, Any]:
    return {
        "schema_version": "1.0",
        "job_id": job_id,
        "created_at": created_at,
        "source": source,
        "inspection": {
            "mesh_count": inspection.get("mesh_count", 0),
            "triangle_count_before": inspection.get("triangle_count", 0),
            "triangle_count_after": conversion.get("triangle_count_after", 0),
            "material_count": inspection.get("material_count", 0),
            "uv_set_count": inspection.get("max_uv_sets", 0),
            "has_rig": inspection.get("has_rig", False),
            "has_animation": inspection.get("has_animation", False),
        },
        "conversion": {
            "profile": conversion.get("profile", "roblox_static_prop"),
            "target_format": conversion.get("target_format", "fbx"),
            "blender_version": conversion.get("blender_version", "runtime"),
            "output_path": conversion.get("output_fbx"),
            "glb_path": conversion.get("output_glb"),
        },
        "validation": {
            "passed": validation.get("passed", False),
            "blocking_errors": validation.get("blocking_errors", []),
            "warnings": validation.get("warnings", []),
        },
        "review": review,
        "roblox": roblox,
    }
