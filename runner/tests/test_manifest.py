import json
from pathlib import Path

import jsonschema

from app import validate

SCHEMA = json.loads(
    (Path(__file__).resolve().parents[1] / "schemas" / "asset-manifest.schema.json").read_text(encoding="utf-8")
)


def test_built_manifest_matches_schema():
    manifest = validate.build_manifest(
        job_id="11111111-1111-1111-1111-111111111111",
        created_at="2026-07-22T00:00:00+00:00",
        source={
            "platform": "meshy",
            "original_filename": "chair.glb",
            "sha256": "a" * 64,
            "license_type": "paid-private",
            "license_status": "verified",
            "license_proof_path": "inbox/chair-license.txt",
            "attribution_required": False,
            "attribution_text": None,
        },
        inspection={"mesh_count": 1, "triangle_count": 42000, "material_count": 1,
                    "max_uv_sets": 1, "has_rig": False, "has_animation": False},
        conversion={"profile": "roblox_static_prop", "target_format": "fbx",
                    "blender_version": "4.2.0", "triangle_count_after": 18500,
                    "output_fbx": "jobs/x/output/asset_roblox.fbx",
                    "output_glb": "jobs/x/output/asset_roblox.glb"},
        validation={"passed": True, "blocking_errors": [], "warnings": ["no_collision_defined"]},
        review={"manual_review_required": False, "user_approved": False, "approved_at": None},
        roblox={"publish_allowed": False, "asset_id": None, "operation_id": None, "moderation_state": None},
    )
    jsonschema.validate(manifest, SCHEMA)  # raises on failure


def test_publish_blocked_without_approval():
    m = {"validation": {"blocking_errors": []}}
    assert validate.compute_publish_allowed(m["validation"], "verified", False) is False
