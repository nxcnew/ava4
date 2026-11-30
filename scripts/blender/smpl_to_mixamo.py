"""Retarget SMPL motion (EDGE music-to-dance output, .pkl) onto a Mixamo rig and export an FBX dance for dances/.

Run headless:
  Blender -b --python scripts/blender/smpl_to_mixamo.py -- in.pkl out.fbx [rig.fbx]
rig.fbx: any Mixamo dance FBX with the standard mixamorig: skeleton (default dances/Bboy Uprock 01.fbx).

pkl keys (EDGE test.py --save_motions): smpl_poses (N,72 axis-angle), smpl_trans (N,3), full_pose (N,24,3), 30 fps.
Method: both rigs rest in a T-pose facing +Z with Y up. SMPL's rest frames are all world-aligned, so a joint's
global SMPL rotation G is "rest -> posed" in world space; the Mixamo bone gets the same world delta:
  posed(b) = G(j) @ rest(b)   and   basis(b) = (rest(b)^-1 @ rest(p)) @ posed(p)^-1 @ posed(b)
Fingers/eyes/end bones keep their rest pose. Hips travel is scaled by the rigs' hip heights.
EDGE works Z-up; the script detects the up axis from full_pose and turns Z-up into Y-up.
"""
import pickle
import sys

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

argv = sys.argv[sys.argv.index("--") + 1:]
SRC, OUT = argv[0], argv[1]
RIG = argv[2] if len(argv) > 2 else __file__.rsplit("/scripts/", 1)[0] + "/dances/Bboy Uprock 01.fbx"
FPS = 30

SMPL = ["pelvis", "l_hip", "r_hip", "spine1", "l_knee", "r_knee", "spine2", "l_ankle", "r_ankle", "spine3",
        "l_foot", "r_foot", "neck", "l_collar", "r_collar", "head", "l_shoulder", "r_shoulder", "l_elbow",
        "r_elbow", "l_wrist", "r_wrist", "l_hand", "r_hand"]
PARENT = [-1, 0, 0, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 9, 9, 12, 13, 14, 16, 17, 18, 19, 20, 21]
MIXAMO = {"pelvis": "Hips", "l_hip": "LeftUpLeg", "r_hip": "RightUpLeg", "spine1": "Spine", "l_knee": "LeftLeg",
          "r_knee": "RightLeg", "spine2": "Spine1", "l_ankle": "LeftFoot", "r_ankle": "RightFoot",
          "spine3": "Spine2", "l_foot": "LeftToeBase", "r_foot": "RightToeBase", "neck": "Neck",
          "l_collar": "LeftShoulder", "r_collar": "RightShoulder", "head": "Head", "l_shoulder": "LeftArm",
          "r_shoulder": "RightArm", "l_elbow": "LeftForeArm", "r_elbow": "RightForeArm", "l_wrist": "LeftHand",
          "r_wrist": "RightHand"}

d = pickle.load(open(SRC, "rb"))
poses = np.asarray(d["smpl_poses"], np.float64).reshape(-1, 24, 3)
trans = np.asarray(d["smpl_trans"], np.float64)
N = len(poses)

# Up axis: head above pelvis. EDGE is Z-up -> rotate -90 deg about X to get Y-up.
fix = Matrix.Identity(3)
if "full_pose" in d:
    fp = np.asarray(d["full_pose"])
    up = np.mean(fp[:, 15] - fp[:, 0], axis=0)
    if abs(up[2]) > abs(up[1]):
        fix = Matrix.Rotation(-np.pi / 2 if up[2] > 0 else np.pi / 2, 3, "X")
print(f"frames {N}, up-axis fix {'none' if fix == Matrix.Identity(3) else 'Z->Y'}")


def aa(v):
    a = float(np.linalg.norm(v))
    return Matrix.Identity(3) if a < 1e-8 else Quaternion(Vector(v / a), a).to_matrix()


bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=RIG, automatic_bone_orientation=False)
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
KEEP = OUT.endswith(".blend")  # .blend out: keep the rig's character mesh and save a scene (for rendering)
for o in list(bpy.data.objects):
    if o is not arm and not (KEEP and o.type == "MESH"):
        bpy.data.objects.remove(o)
pre = next(b.name[:-4] for b in arm.data.bones if b.name.endswith("Hips"))  # "mixamorig:", "mixamorig1:", "" ...
if arm.animation_data:
    arm.animation_data.action = None
act = bpy.data.actions.new("EDGE")
arm.animation_data_create().action = act
sc = bpy.context.scene
sc.render.fps, sc.frame_start, sc.frame_end = FPS, 1, N

bones = list(arm.data.bones)  # parents come before children
rest = {b.name: b.matrix_local.to_3x3() for b in bones}
to_smpl = {pre + v: SMPL.index(k) for k, v in MIXAMO.items()}
hips = arm.data.bones[pre + "Hips"]
hip_h = hips.head_local.y
# EDGE's floor is not at 0 (about +1 m): take it from the toes, so heights are measured from the floor
Rf = np.array(fix)
up_t = (trans @ Rf.T)[:, 1]
if "full_pose" in d:
    floor = float(np.percentile((np.asarray(d["full_pose"]) @ Rf.T)[:, [10, 11], 1].min(axis=1), 2))
else:
    floor = 0.0
src_h = float(np.median(up_t - floor))
scale = hip_h / max(src_h, 1e-3)
print(f"floor {floor:.3f}, source hip height {src_h:.3f}, scale {scale:.2f}")
t0 = Vector(trans[0])
for pb in arm.pose.bones:
    pb.rotation_mode = "QUATERNION"

for f in range(N):
    G = [None] * 24
    for j in range(24):
        R = aa(poses[f, j])
        G[j] = (fix @ R) if j == 0 else G[PARENT[j]] @ R
    posed = {}
    for b in bones:
        pb = arm.pose.bones[b.name]
        p = b.parent
        if b.name in to_smpl:
            posed[b.name] = G[to_smpl[b.name]] @ rest[b.name]
            pp = posed[p.name] if p else Matrix.Identity(3)
            prest = rest[p.name] if p else Matrix.Identity(3)
            basis = rest[b.name].inverted() @ prest @ pp.inverted() @ posed[b.name]
            pb.rotation_quaternion = basis.to_quaternion()
            pb.keyframe_insert("rotation_quaternion", frame=f + 1)
        else:  # keeps its rest pose relative to the (posed) parent
            pp = posed[p.name] if p else Matrix.Identity(3)
            posed[b.name] = pp @ rest[p.name].inverted() @ rest[b.name] if p else rest[b.name]
    # horizontal: travel from the first frame; vertical: absolute height, so jumps and crouches survive
    t = fix @ (Vector(trans[f]) - t0)
    world = Vector((t.x * scale, (up_t[f] - floor) * scale - hip_h, t.z * scale))
    hips_pb = arm.pose.bones[pre + "Hips"]
    hips_pb.location = rest[hips.name].inverted() @ world
    hips_pb.keyframe_insert("location", frame=f + 1)

if KEEP:
    bpy.ops.wm.save_as_mainfile(filepath=OUT)
    print("wrote", OUT, N, "frames")
    sys.exit()
bpy.ops.export_scene.fbx(filepath=OUT, use_selection=False, object_types={"ARMATURE"}, add_leaf_bones=False,
                         bake_anim=True, bake_anim_use_all_actions=False, bake_anim_use_nla_strips=False,
                         bake_anim_force_startend_keying=True, bake_anim_simplify_factor=1.0)
print("wrote", OUT, N, "frames")
