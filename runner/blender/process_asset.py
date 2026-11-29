"""Blender headless: normalize -> optimize -> export FBX+GLB -> render 4 previews -> conversion.json."""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402


def select_only(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def normalize():
    """Remove non-mesh clutter, apply transforms, triangulate, drop unused material slots."""
    # Delete cameras/lights/empties that came in with the import.
    for obj in list(bpy.data.objects):
        if obj.type in {"CAMERA", "LIGHT", "EMPTY"}:
            bpy.data.objects.remove(obj, do_unlink=True)

    for obj in common.mesh_objects():
        select_only(obj)
        try:
            bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        except RuntimeError:
            pass
        # Triangulate via modifier (deterministic).
        mod = obj.modifiers.new(name="tri", type="TRIANGULATE")
        mod.quad_method = "BEAUTY"
        bpy.ops.object.modifier_apply(modifier=mod.name)
        try:
            bpy.ops.object.material_slot_remove_unused()
        except RuntimeError:
            pass


def optimize(max_tri):
    """Decimate any mesh above the triangle ceiling; report worst-case loss."""
    max_loss = 0.0
    for obj in common.mesh_objects():
        before = common.triangle_count(obj)
        if before > max_tri:
            ratio = max(min(max_tri / float(before), 1.0), 0.01)
            select_only(obj)
            mod = obj.modifiers.new(name="dec", type="DECIMATE")
            mod.decimate_type = "COLLAPSE"
            mod.ratio = ratio
            bpy.ops.object.modifier_apply(modifier=mod.name)
            after = common.triangle_count(obj)
            loss = 1.0 - (after / before) if before else 0.0
            max_loss = max(max_loss, loss)
    return max_loss


def downscale_textures(tex_size):
    """Scale any image whose longest side exceeds tex_size down to it (aspect kept).

    Operates on the image datablocks, so the GLB/FBX exports embed the smaller textures.
    """
    resized, after = [], []
    for img in bpy.data.images:
        w, h = img.size
        if w == 0 or h == 0 or img.name.lower() == "render result":
            continue
        longest = max(w, h)
        if longest > tex_size:
            scale = tex_size / float(longest)
            nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
            img.scale(nw, nh)
            try:
                img.pack()
            except Exception:  # noqa: BLE001
                pass
            resized.append({"name": img.name, "before": [w, h], "after": [nw, nh]})
            after.append({"name": img.name, "width": nw, "height": nh})
        else:
            after.append({"name": img.name, "width": w, "height": h})
    return resized, after


def look_at(cam, target):
    direction = target - cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def render_previews(outdir, slug):
    scene = bpy.context.scene
    # Cycles CPU: renders headless without any GL/EGL context (GPU-zero friendly).
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 16
    scene.cycles.use_denoising = False
    scene.render.resolution_x = 512
    scene.render.resolution_y = 512
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False

    # World + a sun so the model isn't rendered pitch black.
    if scene.world is None:
        scene.world = bpy.data.worlds.new("qa_world")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.05, 0.05, 0.06, 1.0)
        bg.inputs[1].default_value = 1.2
    sun_data = bpy.data.lights.new("qa_sun", "SUN")
    sun_data.energy = 3.0
    sun = bpy.data.objects.new("qa_sun", sun_data)
    scene.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(50), 0.0, math.radians(40))

    center, radius = common.scene_bbox()
    dist = radius * 3.2 + 0.5

    cam_data = bpy.data.cameras.new("qa_cam")
    cam = bpy.data.objects.new("qa_cam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    angles = {"front": 0.0, "right": 90.0, "back": 180.0, "left": 270.0}
    written = []
    for name, deg in angles.items():
        rad = math.radians(deg)
        cam.location = center + Vector((math.sin(rad) * dist, -math.cos(rad) * dist, radius * 0.6))
        look_at(cam, center)
        path = os.path.join(outdir, f"preview_{name}.png")
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)
        written.append(path)
    return written


def export(outdir, slug):
    fbx_path = os.path.join(outdir, "asset_roblox.fbx")
    glb_path = os.path.join(outdir, "asset_roblox.glb")

    bpy.ops.object.select_all(action="DESELECT")
    for obj in common.mesh_objects():
        obj.select_set(True)

    bpy.ops.export_scene.fbx(
        filepath=fbx_path,
        use_selection=True,
        path_mode="COPY",
        embed_textures=False,
        mesh_smooth_type="FACE",
        add_leaf_bones=False,
        bake_space_transform=True,
        apply_scale_options="FBX_SCALE_ALL",
    )
    bpy.ops.export_scene.gltf(
        filepath=glb_path,
        export_format="GLB",
        use_selection=True,
    )
    return fbx_path, glb_path


def main():
    args = common.parse_kv(common.get_args())
    src = args["input"]
    outdir = args["outdir"]
    profile = args.get("profile", "roblox_static_prop")
    max_tri = int(args.get("max-tri", 20000))
    tex_size = int(args.get("tex-size", 1024))
    slug = args.get("slug", "asset")
    os.makedirs(outdir, exist_ok=True)

    common.reset_empty()
    common.import_asset(src)

    if not common.mesh_objects():
        # Emit a conversion.json so the validator can flag no_mesh_found deterministically.
        conv = {"profile": profile, "target_format": "fbx", "meshes_after": [],
                "triangle_count_after": 0, "output_fbx": None, "output_glb": None,
                "blender_version": common.blender_version(), "no_mesh": True}
        with open(os.path.join(outdir, "conversion.json"), "w", encoding="utf-8") as f:
            json.dump(conv, f, indent=2, ensure_ascii=False)
        print("[process] no mesh found")
        return

    normalize()
    loss = optimize(max_tri)
    resized, textures_after = downscale_textures(tex_size)
    fbx_path, glb_path = export(outdir, slug)
    previews = render_previews(outdir, slug)

    meshes_after = [{"name": o.name, "triangles": common.triangle_count(o)} for o in common.mesh_objects()]
    total_after = sum(m["triangles"] for m in meshes_after)

    conv = {
        "profile": profile,
        "target_format": "fbx",
        "blender_version": common.blender_version(),
        "meshes_after": meshes_after,
        "triangle_count_after": total_after,
        "decimate_loss_ratio": round(loss, 4),
        "normal_direction": "unknown",  # DirectX/OpenGL not auto-detected -> validator warns
        "missing_required_texture": False,
        "textures_resized": resized,
        "textures_after": textures_after,
        "output_fbx": common.rel_to_data(fbx_path),
        "output_glb": common.rel_to_data(glb_path),
        "previews": [common.rel_to_data(p) for p in previews],
    }
    with open(os.path.join(outdir, "conversion.json"), "w", encoding="utf-8") as f:
        json.dump(conv, f, indent=2, ensure_ascii=False)
    print(f"[process] fbx={fbx_path} tris_after={total_after} loss={loss:.2f}")


if __name__ == "__main__":
    main()
