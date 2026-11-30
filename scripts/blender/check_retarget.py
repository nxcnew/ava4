"""Check a retargeted FBX against its SMPL source: per-limb direction error in degrees (every 10th frame).
Blender -b --python scripts/blender/check_retarget.py -- in.pkl out.fbx
Prints mean/95th-percentile angle error per limb. Under ~10 deg mean = same pose."""
import pickle
import sys

import bpy
import numpy as np

pkl, fbx = sys.argv[sys.argv.index("--") + 1:][:2]
d = pickle.load(open(pkl, "rb"))
fp = np.asarray(d["full_pose"])
up = np.mean(fp[:, 15] - fp[:, 0], axis=0)
if abs(up[2]) > abs(up[1]):  # Z-up -> Y-up, same as smpl_to_mixamo.py
    fp = fp @ np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]]).T

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=fbx, automatic_bone_orientation=False)
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
P = "mixamorig:"
LIMBS = {"L upper arm": (16, 18, "LeftArm", "LeftForeArm"), "L forearm": (18, 20, "LeftForeArm", "LeftHand"),
         "R upper arm": (17, 19, "RightArm", "RightForeArm"), "R forearm": (19, 21, "RightForeArm", "RightHand"),
         "L thigh": (1, 4, "LeftUpLeg", "LeftLeg"), "L shin": (4, 7, "LeftLeg", "LeftFoot"),
         "R thigh": (2, 5, "RightUpLeg", "RightLeg"), "R shin": (5, 8, "RightLeg", "RightFoot"),
         "spine": (0, 12, "Hips", "Neck"), "head": (12, 15, "Neck", "Head")}
err = {k: [] for k in LIMBS}
sc = bpy.context.scene
M = arm.matrix_world
for f in range(0, len(fp), 10):
    sc.frame_set(f + 1)
    for k, (a, b, ba, bb) in LIMBS.items():
        s = fp[f, b] - fp[f, a]
        pa = M @ arm.pose.bones[P + ba].head
        pb = M @ arm.pose.bones[P + bb].head
        m = np.array(pb - pa)
        m = np.array([m[0], m[2], -m[1]])  # Blender world is Z-up; compare in Y-up
        c = np.dot(s, m) / (np.linalg.norm(s) * np.linalg.norm(m) + 1e-9)
        err[k].append(np.degrees(np.arccos(np.clip(c, -1, 1))))
for k, v in err.items():
    print(f"CHECK {k:12s} mean {np.mean(v):5.1f}  p95 {np.percentile(v, 95):5.1f}")
