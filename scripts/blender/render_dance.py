"""Render a character dancing (a .blend from smpl_to_mixamo.py with a .blend output) to a vertical video:
plain light-grey backdrop and floor, soft key/fill/rim lights, fixed front camera framing the whole dance.
Used as the driving video for Wan Animate.
  Blender -b scene.blend --python scripts/blender/render_dance.py -- out_dir [width height]
Writes out_dir/frames/0001.png ...; mux with ffmpeg afterwards (see scripts/README.md)."""
import math
import sys

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
out = argv[0]
W, H = (int(argv[1]), int(argv[2])) if len(argv) > 2 else (720, 1280)
sc = bpy.context.scene
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")

# Where the dance goes: head and toe positions every 15 frames (world space, Z up)
lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
for f in range(sc.frame_start, sc.frame_end + 1, 15):
    sc.frame_set(f)
    for pb in arm.pose.bones:
        if any(k in pb.name for k in ("HeadTop_End", "Toe_End", "LeftHand", "RightHand", "Hips")):
            p = arm.matrix_world @ pb.head
            lo = Vector(map(min, lo, p)); hi = Vector(map(max, hi, p))
floor_z = lo.z
cx, cy = (lo.x + hi.x) / 2, (lo.y + hi.y) / 2
tall = (hi.z - floor_z) * 1.12 + 0.1  # head room for the top of the hair
wide = (hi.x - lo.x) + 0.6
print(f"dance box x {lo.x:.2f}..{hi.x:.2f} y {lo.y:.2f}..{hi.y:.2f} z {floor_z:.2f}..{hi.z:.2f}")

# Camera: 50 mm, far enough that the whole box fits (vertical frame), slightly above hip height
cam_d = bpy.data.cameras.new("cam"); cam_d.lens = 50; cam_d.sensor_fit = "VERTICAL"; cam_d.sensor_height = 24
cam = bpy.data.objects.new("cam", cam_d); sc.collection.objects.link(cam); sc.camera = cam
vfov = 2 * math.atan(12 / 50); hfov = 2 * math.atan(math.tan(vfov / 2) * W / H)
dist = max(tall / 2 / math.tan(vfov / 2), wide / 2 / math.tan(hfov / 2)) + (hi.y - lo.y) / 2 + 0.5
cam.location = (cx, lo.y - dist, floor_z + tall / 2)
cam.rotation_euler = (math.radians(90), 0, 0)

# Backdrop: floor + wall in one light-grey material; world light grey
mat = bpy.data.materials.new("grey"); mat.use_nodes = True
mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.62, 0.62, 0.64, 1)
mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.9
bpy.ops.mesh.primitive_plane_add(size=60, location=(cx, cy, floor_z)); bpy.context.object.data.materials.append(mat)
bpy.ops.mesh.primitive_plane_add(size=60, location=(cx, hi.y + 4, floor_z + 30), rotation=(math.radians(90), 0, 0))
bpy.context.object.data.materials.append(mat)
sc.world = sc.world or bpy.data.worlds.new("w"); sc.world.use_nodes = True
sc.world.node_tree.nodes["Background"].inputs[0].default_value = (0.55, 0.55, 0.57, 1)
sc.world.node_tree.nodes["Background"].inputs[1].default_value = 0.25
for name, loc, e, s in (("key", (cx - 3, lo.y - 4, floor_z + 4), 300, 3), ("fill", (cx + 4, lo.y - 3, floor_z + 2.5), 120, 4),
                        ("rim", (cx + 1, hi.y + 3, floor_z + 4), 200, 2)):
    ld = bpy.data.lights.new(name, "AREA"); ld.energy = e; ld.size = s
    lo_ = bpy.data.objects.new(name, ld); sc.collection.objects.link(lo_); lo_.location = loc
    lo_.rotation_euler = (Vector((cx, cy, floor_z + 1)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()

sc.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items.keys() else "BLENDER_EEVEE"
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = W, H, 100
sc.render.image_settings.file_format = "PNG"
sc.render.filepath = f"{out}/frames/"
sc.view_settings.view_transform = "Standard"
bpy.ops.render.render(animation=True)
print("rendered", sc.frame_end - sc.frame_start + 1, "frames")
