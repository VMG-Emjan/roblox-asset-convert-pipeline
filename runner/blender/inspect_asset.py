"""Blender headless: import an asset and dump metrics as JSON. Never saves the .blend."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

import bpy  # noqa: E402


def main():
    args = common.parse_kv(common.get_args())
    src = args["input"]
    out = args["out"]

    common.reset_empty()
    common.import_asset(src)

    meshes = []
    total_tris = 0
    max_uv = 0
    materials = set()
    for obj in common.mesh_objects():
        tris = common.triangle_count(obj)
        total_tris += tris
        uv = len(obj.data.uv_layers)
        max_uv = max(max_uv, uv)
        for slot in obj.material_slots:
            if slot.material:
                materials.add(slot.material.name)
        meshes.append({
            "name": obj.name,
            "triangles": tris,
            "vertices": len(obj.data.vertices),
            "faces": len(obj.data.polygons),
            "material_slots": len(obj.material_slots),
            "uv_sets": uv,
            "dimensions": [round(d, 4) for d in obj.dimensions],
        })

    has_rig = any(o.type == "ARMATURE" for o in bpy.data.objects) or any(
        any(m.type == "ARMATURE" for m in o.modifiers) for o in common.mesh_objects()
    )
    has_anim = len(bpy.data.actions) > 0
    has_shape = any(o.data.shape_keys is not None for o in common.mesh_objects())
    center, radius = common.scene_bbox()

    report = {
        "mesh_count": len(meshes),
        "object_count": len(bpy.data.objects),
        "triangle_count": total_tris,
        "material_count": len(materials),
        "max_uv_sets": max_uv,
        "has_rig": bool(has_rig),
        "has_animation": bool(has_anim),
        "has_shape_keys": bool(has_shape),
        "textures": common.collect_textures(),
        "bbox": {"center": [round(c, 4) for c in center], "radius": round(radius, 4)},
        "meshes": meshes,
        "blender_version": common.blender_version(),
    }

    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    print(f"[inspect] wrote {out}: {len(meshes)} meshes, {total_tris} tris")


if __name__ == "__main__":
    main()
