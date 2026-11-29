from pathlib import Path

from app import config, validate


def _insp(**kw):
    base = {"mesh_count": 1, "meshes": [{"name": "m"}], "triangle_count": 5000,
            "material_count": 1, "max_uv_sets": 1, "textures": []}
    base.update(kw)
    return base


def _conv(**kw):
    base = {"meshes_after": [{"name": "m", "triangles": 5000}], "triangle_count_after": 5000,
            "profile": "roblox_static_prop", "target_format": "fbx"}
    base.update(kw)
    return base


def test_clean_asset_passes(tmp_path):
    out = tmp_path / "asset_roblox.fbx"
    out.write_bytes(b"x" * 1024)
    v = validate.compute_validation(_insp(), _conv(), "verified", out)
    assert v["passed"] is True
    assert v["blocking_errors"] == []


def test_over_triangle_limit_blocks(tmp_path):
    out = tmp_path / "a.fbx"; out.write_bytes(b"x")
    conv = _conv(meshes_after=[{"name": "m", "triangles": config.MAX_TRIANGLES + 1}])
    v = validate.compute_validation(_insp(), conv, "verified", out)
    assert v["passed"] is False
    assert any("triangle_limit" in e for e in v["blocking_errors"])


def test_missing_output_blocks():
    v = validate.compute_validation(_insp(), _conv(), "verified", None)
    assert "output_missing_or_empty" in v["blocking_errors"]


def test_oversize_output_blocks(tmp_path):
    out = tmp_path / "big.fbx"
    out.write_bytes(b"x" * ((config.ROBLOX_MAX_FILE_MB + 1) * 1024 * 1024))
    v = validate.compute_validation(_insp(), _conv(), "verified", out)
    assert any("exceeds" in e for e in v["blocking_errors"])


def test_forbidden_license_blocks(tmp_path):
    out = tmp_path / "a.fbx"; out.write_bytes(b"x")
    v = validate.compute_validation(_insp(), _conv(), "forbidden", out)
    assert "license_forbidden" in v["blocking_errors"]


def test_no_mesh_blocks(tmp_path):
    out = tmp_path / "a.fbx"; out.write_bytes(b"x")
    v = validate.compute_validation(_insp(mesh_count=0, meshes=[]), _conv(), "verified", out)
    assert "no_mesh_found" in v["blocking_errors"]


def test_publish_gate_needs_all_three():
    clean = {"blocking_errors": []}
    assert validate.compute_publish_allowed(clean, "verified", True) is True
    assert validate.compute_publish_allowed(clean, "verified", False) is False
    assert validate.compute_publish_allowed(clean, "missing", True) is False
    assert validate.compute_publish_allowed({"blocking_errors": ["x"]}, "verified", True) is False


def test_warnings_flag_rig_and_large_texture(tmp_path):
    out = tmp_path / "a.fbx"; out.write_bytes(b"x")
    insp = _insp(has_rig=True, textures=[{"name": "t", "width": 4096, "height": 4096}])
    v = validate.compute_validation(insp, _conv(), "verified", out)
    assert "armature_present" in v["warnings"]
    assert any("large_texture" in w for w in v["warnings"])
