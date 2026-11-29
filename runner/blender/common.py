"""Shared Blender helpers. Imported by inspect_asset.py / process_asset.py."""
import os
import sys
from pathlib import Path

import bpy  # provided by Blender's bundled Python
from mathutils import Vector


def get_args():
    """Return the arg list after the '--' separator Blender passes to the script."""
    argv = sys.argv
    if "--" in argv:
        return argv[argv.index("--") + 1:]
    return []


def parse_kv(args):
    """Tiny --key value parser (no argparse, avoids Blender/argparse conflicts)."""
    out = {}
    i = 0
    while i < len(args):
        if args[i].startswith("--"):
            key = args[i][2:]
            val = args[i + 1] if i + 1 < len(args) and not args[i + 1].startswith("--") else True
            out[key] = val
            i += 2 if val is not True else 1
        else:
            i += 1
    return out


def reset_empty():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def import_asset(path):
    ext = Path(path).suffix.lower()
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=path)
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=path)
    else:
        raise ValueError(f"unsupported extension: {ext}")


def mesh_objects():
    return [o for o in bpy.data.objects if o.type == "MESH"]


def triangle_count(obj):
    mesh = obj.data
    mesh.calc_loop_triangles()
    return len(mesh.loop_triangles)


def collect_textures():
    seen = {}
    for img in bpy.data.images:
        if img.size[0] > 0 and img.size[1] > 0 and img.name.lower() != "render result":
            seen[img.name] = {"name": img.name, "width": img.size[0], "height": img.size[1]}
    return list(seen.values())


def scene_bbox():
    """World-space bounding box over all mesh objects -> (center, radius)."""
    mins = Vector((1e18, 1e18, 1e18))
    maxs = Vector((-1e18, -1e18, -1e18))
    found = False
    for obj in mesh_objects():
        for corner in obj.bound_box:
            world = obj.matrix_world @ Vector(corner)
            mins = Vector((min(mins[i], world[i]) for i in range(3)))
            maxs = Vector((max(maxs[i], world[i]) for i in range(3)))
            found = True
    if not found:
        return Vector((0, 0, 0)), 1.0
    center = (mins + maxs) / 2.0
    radius = max((maxs - mins).length / 2.0, 0.001)
    return center, radius


def data_root():
    return Path(os.environ.get("DATA_ROOT", "/data")).resolve()


def rel_to_data(path):
    """Path relative to DATA_ROOT, forward-slashed, for storage in manifests."""
    p = Path(path).resolve()
    try:
        return str(p.relative_to(data_root())).replace("\\", "/")
    except ValueError:
        return str(p)


def blender_version():
    return bpy.app.version_string
