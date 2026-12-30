import math
import sys
from pathlib import Path

import bpy

SCRIPTS_ROOT = Path(__file__).resolve().parent.parent
if str(SCRIPTS_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_ROOT))

from materials import make_toon_material


def apply_lipsync_animation(
    lipsync_data: dict,
    start_frame: int = 1,
    total_frames: int = 288,
    prefix: str = "",
):
    """Animate Char_Mouth scale based on lip-sync openness frames, preserving expression baseline."""
    mouth = bpy.data.objects.get(f"{prefix}Char_Mouth")
    if mouth is None:
        return

    base_x = mouth.scale.x
    base_y = mouth.scale.y
    base_z = mouth.scale.z

    frames = lipsync_data.get("frames", [])
    if not frames:
        return

    # Ensure mouth starts closed at baseline before dialogue
    if start_frame > 1:
        mouth.scale = (base_x, base_y, base_z)
        mouth.keyframe_insert(data_path="scale", frame=start_frame - 1)

    for entry in frames:
        f = start_frame + int(entry["frame"])
        if f > total_frames:
            break
        openness = float(entry.get("openness", 0.0))
        mouth.scale = (
            base_x * (1.0 + 0.18 * openness),
            base_y + openness * 0.032,
            base_z,
        )
        mouth.keyframe_insert(data_path="scale", frame=f)

    end_f = min(total_frames, start_frame + len(frames) + 1)
    mouth.scale = (base_x, base_y, base_z)
    mouth.keyframe_insert(data_path="scale", frame=end_f)


def apply_auto_blink(arm_obj, total_frames: int, fps: int = 24, prefix: str = ""):
    """Create thin skin-toned eyelid strips parented to head bone and keyframe natural blinks."""
    if "head" not in arm_obj.data.bones:
        return

    mat_skin = bpy.data.materials.get("Skin") or make_toon_material(
        "SkinBlink", (0.99, 0.84, 0.76, 1), (0.86, 0.64, 0.56, 1), 0.12
    )
    bone_len = arm_obj.data.bones["head"].length

    eyelids = []
    for side, sx in [("L", -0.044), ("R", 0.044)]:
        name = f"{prefix}Anim_Eyelid_{side}"
        lid = bpy.data.objects.get(name)
        if lid is None:
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0))
            lid = bpy.context.active_object
            lid.name = name
            lid.data.materials.append(mat_skin)
            lid.parent = arm_obj
            lid.parent_type = "BONE"
            lid.parent_bone = "head"
            lid.matrix_parent_inverse.identity()
            lid.location = (sx, -bone_len + 0.118, -0.112)
        eyelids.append(lid)

    blink_interval = max(24, int(fps * 3.0))
    for lid in eyelids:
        lid.scale = (0.048, 0.002, 0.015)
        lid.keyframe_insert(data_path="scale", frame=1)

        f = int(fps * 1.2)
        while f + 4 < total_frames:
            lid.scale = (0.048, 0.002, 0.015)
            lid.keyframe_insert(data_path="scale", frame=f)

            lid.scale = (0.048, 0.055, 0.015)
            lid.keyframe_insert(data_path="scale", frame=f + 2)

            lid.scale = (0.048, 0.002, 0.015)
            lid.keyframe_insert(data_path="scale", frame=f + 4)
            f += blink_interval


def apply_head_micro_idle(arm_obj, total_frames: int, fps: int = 24):
    """Add subtle head micro-sway on frames where head bone has no keyframes."""
    pb_head = arm_obj.pose.bones.get("head")
    if pb_head is None:
        return

    existing_frames = set()
    if arm_obj.animation_data and arm_obj.animation_data.action:
        for fc in arm_obj.animation_data.action.fcurves:
            if 'pose.bones["head"].rotation_euler' in fc.data_path:
                for kp in fc.keyframe_points:
                    existing_frames.add(int(round(kp.co.x)))

    step = max(6, fps // 2)
    for f in range(1, total_frames + 1, step):
        if any(abs(f - ef) <= 4 for ef in existing_frames):
            continue
        t = f / max(1, fps)
        pb_head.rotation_euler = (
            math.radians(math.sin(t * 1.7) * 2.2),
            0.0,
            math.radians(math.cos(t * 1.1) * 2.8),
        )
        pb_head.keyframe_insert(data_path="rotation_euler", frame=f)
