"""Generate 3 test fixtures into DATA_ROOT/inbox. Run once inside the container.

  blender --background --factory-startup --python blender/make_fixtures.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

import bpy  # noqa: E402


def inbox():
    d = common.data_root() / "inbox"
    d.mkdir(parents=True, exist_ok=True)
    return d


def export_glb(path):
    bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=False)


def export_fbx(path):
    bpy.ops.export_scene.fbx(filepath=str(path), use_selection=False)


def export_obj(path):
    bpy.ops.wm.obj_export(filepath=str(path))


def fixture_small_glb():
    common.reset_empty()
    bpy.ops.mesh.primitive_cube_add(size=2)
    export_glb(inbox() / "small_prop.glb")


def fixture_highpoly_fbx():
    common.reset_empty()
    bpy.ops.mesh.primitive_uv_sphere_add(segments=160, ring_count=160)  # ~50k tris
    export_fbx(inbox() / "highpoly.fbx")


def fixture_multimat_obj():
    common.reset_empty()
    bpy.ops.mesh.primitive_cube_add(size=2)
    obj = bpy.context.active_object
    for name, col in (("red", (1, 0, 0, 1)), ("blue", (0, 0, 1, 1))):
        mat = bpy.data.materials.new(name)
        mat.diffuse_color = col
        obj.data.materials.append(mat)
    # Assign second material to half the faces.
    for i, poly in enumerate(obj.data.polygons):
        poly.material_index = i % 2
    export_obj(inbox() / "multimat.obj")


def main():
    fixture_small_glb()
    fixture_highpoly_fbx()
    fixture_multimat_obj()
    print("[fixtures] wrote small_prop.glb, highpoly.fbx, multimat.obj to inbox/")


if __name__ == "__main__":
    main()
