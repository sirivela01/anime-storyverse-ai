import argparse
import json
import math
import os
import sys
from pathlib import Path

import bpy
from mathutils import Vector

SCRIPTS_ROOT = Path(__file__).resolve().parent.parent
if str(SCRIPTS_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_ROOT))

from materials import (
    add_anime_outline,
    hex_to_rgba,
    make_emission_material,
    make_outline_material,
    make_toon_material,
)

SUPPORTED_ACTIONS = [
    "idle",
    "walk",
    "run",
    "jump",
    "turn",
    "draw_sword",
    "sword_slash",
    "defend",
    "hit_react",
]

SUPPORTED_EXPRESSIONS = [
    "neutral",
    "happy",
    "angry",
    "determined",
    "surprised",
]

DEFAULT_CHARACTER_CONFIG = {
    "character_id": "warrior_v1",
    "name": "Kaito (Azure Blade)",
    "height_scale": 1.0,
    "hair_color": "#242e6b",
    "eye_color": "#26bff2",
    "jacket_color": "#1a1f2e",
    "accent_color": "#d12438",
}


def create_limb_mesh(name, length, r_start, r_end, material, outline_mat=None, segments=14):
    """Create a smooth tapered limb aligned along +Z from -0.025 to length+0.025."""
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=segments,
        radius=1.0,
        depth=1.0,
        location=(0, 0, 0),
    )
    obj = bpy.context.active_object
    obj.name = name

    mesh = obj.data
    for v in mesh.vertices:
        t = v.co.z + 0.5
        r = r_start * (1.0 - t) + r_end * t
        v.co.x *= r
        v.co.y *= r
        v.co.z = -0.025 + t * (length + 0.05)

    bpy.ops.object.shade_smooth()
    obj.data.materials.append(material)
    if outline_mat:
        add_anime_outline(obj, outline_mat, thickness=0.006)
    return obj


def bind_to_bone(obj, armature, bone_name):
    """Parent object to a specific bone in the armature."""
    obj.parent = armature
    obj.parent_type = "BONE"
    obj.parent_bone = bone_name
    bone = armature.data.bones[bone_name]
    obj.matrix_parent_inverse.identity()
    obj.location = (0, -bone.length, 0)


def build_anime_character(config: dict):
    """Build a stylized 3D anime swordsman with full humanoid Armature rig & facial expression controls."""
    hair_rgba = hex_to_rgba(config.get("hair_color", "#242e6b"))
    eye_rgba = hex_to_rgba(config.get("eye_color", "#26bff2"))
    jacket_rgba = hex_to_rgba(config.get("jacket_color", "#1a1f2e"))
    accent_rgba = hex_to_rgba(config.get("accent_color", "#d12438"))
    height_scale = float(config.get("height_scale", 1.0))

    mat_skin = make_toon_material("Skin", (0.99, 0.84, 0.76, 1), (0.86, 0.64, 0.56, 1), 0.12)
    mat_hair = make_toon_material("Hair", hair_rgba, None, 0.25)
    mat_jacket = make_toon_material("Jacket", jacket_rgba, None, 0.20)
    mat_accent = make_toon_material("Accent", accent_rgba, None, 0.22)
    mat_pants = make_toon_material("Pants", (0.12, 0.13, 0.16, 1), (0.05, 0.05, 0.08, 1), 0.10)
    mat_boots = make_toon_material("Boots", (0.08, 0.07, 0.09, 1), (0.02, 0.02, 0.03, 1), 0.18)
    mat_eye_white = make_emission_material("EyeWhite", (0.98, 0.98, 1.0, 1), 1.1)
    mat_eye_iris = make_emission_material("EyeIris", eye_rgba, 1.6)
    mat_eye_pupil = make_emission_material("EyePupil", (0.02, 0.03, 0.08, 1), 1.0)
    mat_mouth = make_emission_material("MouthInk", (0.28, 0.06, 0.08, 1), 0.9)
    mat_blade = make_emission_material("EnergyBlade", (0.35, 0.88, 1.0, 1), 3.2)
    mat_hilt = make_toon_material("Hilt", (0.85, 0.68, 0.25, 1), (0.45, 0.32, 0.10, 1), 0.3)
    mat_outline = make_outline_material()

    # 1. Create Armature
    bpy.ops.object.armature_add(enter_editmode=True, location=(0, 0, 0))
    arm_obj = bpy.context.active_object
    arm_obj.name = "AnimeHeroRig"
    arm = arm_obj.data
    arm.name = "AnimeHeroArmature"

    for b in list(arm.edit_bones):
        arm.edit_bones.remove(b)

    def add_bone(name, head, tail, parent=None, connect=False):
        b = arm.edit_bones.new(name)
        b.head = Vector(head)
        b.tail = Vector(tail)
        if parent:
            b.parent = arm.edit_bones[parent]
            b.use_connect = connect
        return b

    add_bone("root", (0, 0, 0), (0, 0.35, 0))
    add_bone("hips", (0, 0, 0.92), (0, 0, 1.05), "root")
    add_bone("spine", (0, 0, 1.05), (0, 0, 1.24), "hips", connect=True)
    add_bone("chest", (0, 0, 1.24), (0, 0, 1.44), "spine", connect=True)
    add_bone("neck", (0, 0, 1.44), (0, 0, 1.52), "chest", connect=True)
    add_bone("head", (0, 0, 1.52), (0, 0, 1.74), "neck", connect=True)

    add_bone("shoulder.L", (-0.04, 0, 1.40), (-0.17, 0, 1.40), "chest")
    add_bone("upper_arm.L", (-0.17, 0, 1.40), (-0.23, 0, 1.14), "shoulder.L", connect=True)
    add_bone("forearm.L", (-0.23, 0, 1.14), (-0.26, 0.03, 0.89), "upper_arm.L", connect=True)
    add_bone("hand.L", (-0.26, 0.03, 0.89), (-0.27, 0.05, 0.78), "forearm.L", connect=True)

    add_bone("shoulder.R", (0.04, 0, 1.40), (0.17, 0, 1.40), "chest")
    add_bone("upper_arm.R", (0.17, 0, 1.40), (0.23, 0, 1.14), "shoulder.R", connect=True)
    add_bone("forearm.R", (0.23, 0, 1.14), (0.26, 0.03, 0.89), "upper_arm.R", connect=True)
    add_bone("hand.R", (0.26, 0.03, 0.89), (0.27, 0.05, 0.78), "forearm.R", connect=True)

    add_bone("thigh.L", (-0.10, 0, 0.92), (-0.11, 0, 0.50), "hips")
    add_bone("shin.L", (-0.11, 0, 0.50), (-0.11, -0.02, 0.08), "thigh.L", connect=True)
    add_bone("foot.L", (-0.11, -0.02, 0.08), (-0.11, 0.14, 0.02), "shin.L", connect=True)

    add_bone("thigh.R", (0.10, 0, 0.92), (0.11, 0, 0.50), "hips")
    add_bone("shin.R", (0.11, 0, 0.50), (0.11, -0.02, 0.08), "thigh.R", connect=True)
    add_bone("foot.R", (0.11, -0.02, 0.08), (0.11, 0.14, 0.02), "shin.R", connect=True)

    bpy.ops.object.mode_set(mode="OBJECT")
    for pb in arm_obj.pose.bones:
        pb.rotation_mode = "XYZ"

    bone_names = [b.name for b in arm.bones]

    def orient_and_bind(obj, bone_name, offset=(0, 0, 0), rot_euler=(0, 0, 0), bake_origin=True):
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        if bake_origin:
            bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        obj.rotation_euler = (-math.pi / 2 + rot_euler[0], rot_euler[1], rot_euler[2])
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
        bind_to_bone(obj, arm_obj, bone_name)
        obj.location = (
            obj.location[0] + offset[0],
            obj.location[1] + offset[1],
            obj.location[2] + offset[2],
        )

    # Torso & Head
    hips_mesh = create_limb_mesh("Char_Hips", 0.15, 0.145, 0.13, mat_accent, mat_outline, 14)
    hips_mesh.scale = (1.15, 0.85, 1.0)
    orient_and_bind(hips_mesh, "hips")

    spine_mesh = create_limb_mesh("Char_Spine", 0.21, 0.125, 0.135, mat_jacket, mat_outline, 14)
    spine_mesh.scale = (1.1, 0.82, 1.0)
    orient_and_bind(spine_mesh, "spine")

    chest_mesh = create_limb_mesh("Char_Chest", 0.23, 0.135, 0.165, mat_jacket, mat_outline, 14)
    chest_mesh.scale = (1.25, 0.85, 1.0)
    orient_and_bind(chest_mesh, "chest")

    bpy.ops.mesh.primitive_torus_add(major_radius=0.11, minor_radius=0.035, location=(0, 0, 0))
    scarf = bpy.context.active_object
    scarf.name = "Char_Scarf"
    scarf.data.materials.append(mat_accent)
    add_anime_outline(scarf, mat_outline, 0.005)
    bind_to_bone(scarf, arm_obj, "neck")
    scarf.rotation_euler = (math.pi / 2, 0, 0)

    neck_mesh = create_limb_mesh("Char_Neck", 0.10, 0.048, 0.044, mat_skin, mat_outline, 10)
    orient_and_bind(neck_mesh, "neck")

    bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=14, radius=0.115, location=(0, 0, 0.11))
    head_mesh = bpy.context.active_object
    head_mesh.name = "Char_Head"
    for v in head_mesh.data.vertices:
        if v.co.z < 0.09:
            factor = max(0.55, 1.0 - (0.09 - v.co.z) * 3.2)
            v.co.x *= factor
            v.co.y *= factor * 0.92
    bpy.ops.object.shade_smooth()
    head_mesh.data.materials.append(mat_skin)
    add_anime_outline(head_mesh, mat_outline, 0.005)
    orient_and_bind(head_mesh, "head")

    # Eyes (placed on front of head; keeping local origin at bone base for clean expression scaling)
    for side, sx in [("L", -0.044), ("R", 0.044)]:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.024, location=(sx, 0.098, 0.115))
        eye = bpy.context.active_object
        eye.name = f"Char_Eye_{side}"
        eye.scale = (1.0, 0.35, 1.25)
        eye.data.materials.append(mat_eye_white)
        orient_and_bind(eye, "head")

        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.015, location=(sx, 0.106, 0.113))
        iris = bpy.context.active_object
        iris.name = f"Char_Iris_{side}"
        iris.scale = (1.0, 0.3, 1.2)
        iris.data.materials.append(mat_eye_iris)
        orient_and_bind(iris, "head")

        bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=6, radius=0.008, location=(sx, 0.110, 0.113))
        pupil = bpy.context.active_object
        pupil.name = f"Char_Pupil_{side}"
        pupil.scale = (1.0, 0.25, 1.15)
        pupil.data.materials.append(mat_eye_pupil)
        orient_and_bind(pupil, "head")

        # Eyebrows (with pivot at brow center so rotation tilts expression cleanly!)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0))
        brow = bpy.context.active_object
        brow.name = f"Char_Brow_{side}"
        brow.scale = (0.042, 0.012, 0.009)
        brow.data.materials.append(mat_hair)
        orient_and_bind(brow, "head", bake_origin=False)
        # In head bone space: +X is right/left, +Y is UP along head, -Z is FRONT (+Y world)
        # bone.length = 0.22, so y = -0.22 + 0.148 = -0.072 is brow height
        brow.location = (sx, -0.22 + 0.148, -0.108)

    # Mouth (pivot at mouth center so expression scaling/rotation works cleanly)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0))
    mouth = bpy.context.active_object
    mouth.name = "Char_Mouth"
    mouth.scale = (0.032, 0.010, 0.007)
    mouth.data.materials.append(mat_mouth)
    orient_and_bind(mouth, "head", bake_origin=False)
    mouth.location = (0.0, -0.22 + 0.056, -0.103)

    # Spiky Anime Hair
    hair_spikes = [
        ((0.0, -0.03, 0.21), (0.08, 0.08, 0.15), (-0.4, 0, 0)),
        ((-0.07, -0.02, 0.19), (0.07, 0.07, 0.14), (-0.3, 0.4, 0.2)),
        ((0.07, -0.02, 0.19), (0.07, 0.07, 0.14), (-0.3, -0.4, -0.2)),
        ((0.0, -0.08, 0.15), (0.09, 0.08, 0.16), (-1.1, 0, 0)),
        ((-0.08, -0.06, 0.13), (0.07, 0.07, 0.15), (-0.9, 0.5, 0)),
        ((0.08, -0.06, 0.13), (0.07, 0.07, 0.15), (-0.9, -0.5, 0)),
        ((-0.08, 0.05, 0.16), (0.045, 0.045, 0.12), (0.9, 0.5, 0)),
        ((0.08, 0.05, 0.16), (0.045, 0.045, 0.12), (0.9, -0.5, 0)),
        ((-0.03, 0.08, 0.19), (0.04, 0.04, 0.11), (1.4, 0.25, 0)),
        ((0.03, 0.08, 0.19), (0.04, 0.04, 0.11), (1.4, -0.25, 0)),
        ((0.0, 0.09, 0.20), (0.042, 0.042, 0.11), (1.5, 0, 0)),
    ]
    for idx, (loc, scl, rot) in enumerate(hair_spikes):
        bpy.ops.mesh.primitive_cone_add(vertices=8, radius1=1.0, radius2=0.05, depth=1.0, location=loc)
        sp = bpy.context.active_object
        sp.name = f"Char_HairSpike_{idx}"
        sp.scale = scl
        sp.rotation_euler = rot
        bpy.ops.object.select_all(action="DESELECT")
        sp.select_set(True)
        bpy.context.view_layer.objects.active = sp
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
        bpy.ops.object.shade_smooth()
        sp.data.materials.append(mat_hair)
        add_anime_outline(sp, mat_outline, 0.004)
        orient_and_bind(sp, "head")

    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, radius=0.118, location=(0, -0.032, 0.145))
    hair_cap = bpy.context.active_object
    hair_cap.name = "Char_HairCap"
    hair_cap.data.materials.append(mat_hair)
    add_anime_outline(hair_cap, mat_outline, 0.005)
    orient_and_bind(hair_cap, "head")

    # Arms
    for side in ("L", "R"):
        uarm = create_limb_mesh(f"Char_UpperArm_{side}", 0.27, 0.062, 0.052, mat_jacket, mat_outline)
        orient_and_bind(uarm, f"upper_arm.{side}")

        farm = create_limb_mesh(f"Char_Forearm_{side}", 0.25, 0.052, 0.040, mat_accent, mat_outline)
        orient_and_bind(farm, f"forearm.{side}")

        hand = create_limb_mesh(f"Char_Hand_{side}", 0.11, 0.036, 0.028, mat_skin, mat_outline)
        orient_and_bind(hand, f"hand.{side}")

    # Legs
    for side in ("L", "R"):
        thigh = create_limb_mesh(f"Char_Thigh_{side}", 0.42, 0.092, 0.070, mat_pants, mat_outline)
        orient_and_bind(thigh, f"thigh.{side}")

        shin = create_limb_mesh(f"Char_Shin_{side}", 0.42, 0.066, 0.048, mat_boots, mat_outline)
        orient_and_bind(shin, f"shin.{side}")

        foot = create_limb_mesh(f"Char_Foot_{side}", 0.18, 0.048, 0.036, mat_boots, mat_outline)
        orient_and_bind(foot, f"foot.{side}")

    # Katana Sword
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.015, depth=0.24, location=(0, 0, 0))
    hilt = bpy.context.active_object
    hilt.name = "Katana_Hilt"
    hilt.data.materials.append(mat_hilt)
    bind_to_bone(hilt, arm_obj, "hand.R")
    hilt.location = (0, -0.04, 0.02)

    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.048, depth=0.016, location=(0, 0, 0))
    guard = bpy.context.active_object
    guard.name = "Katana_Guard"
    guard.data.materials.append(mat_hilt)
    bind_to_bone(guard, arm_obj, "hand.R")
    guard.location = (0, -0.04, 0.14)

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0))
    blade = bpy.context.active_object
    blade.name = "Katana_Blade"
    blade.scale = (0.010, 0.032, 0.94)
    blade.data.materials.append(mat_blade)
    add_anime_outline(blade, mat_outline, 0.003)
    bind_to_bone(blade, arm_obj, "hand.R")
    blade.location = (0, -0.04, 0.62)

    # Crescent Energy Slash Arc
    bpy.ops.mesh.primitive_torus_add(major_radius=1.15, minor_radius=0.055, major_segments=36, minor_segments=6)
    slash_arc = bpy.context.active_object
    slash_arc.name = "Slash_Arc"
    slash_arc.scale = (1.0, 1.0, 0.08)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="DESELECT")
    bpy.ops.object.mode_set(mode="OBJECT")
    for v in slash_arc.data.vertices:
        ang = math.atan2(v.co.x, v.co.y)
        if abs(ang) > math.radians(70):
            v.select = True
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.delete(type="VERT")
    bpy.ops.object.mode_set(mode="OBJECT")
    slash_arc.data.materials.append(mat_blade)
    slash_arc.hide_render = True
    slash_arc.hide_viewport = True

    arm_obj.scale = (height_scale, height_scale, height_scale)
    return arm_obj, slash_arc, bone_names


def apply_expression(expression: str, prefix: str = ""):
    """Apply facial expression to brow & mouth objects attached to head bone."""
    brow_l = bpy.data.objects.get(f"{prefix}Char_Brow_L")
    brow_r = bpy.data.objects.get(f"{prefix}Char_Brow_R")
    mouth = bpy.data.objects.get(f"{prefix}Char_Mouth")
    if not (brow_l and brow_r and mouth):
        return

    expr = (expression or "neutral").lower()
    # Default neutral positions in head bone space
    brow_y_base = -0.22 + 0.148
    mouth_y_base = -0.22 + 0.056

    if expr == "happy":
        brow_l.location.y = brow_y_base + 0.012
        brow_r.location.y = brow_y_base + 0.012
        brow_l.rotation_euler = (0, 0, math.radians(10))
        brow_r.rotation_euler = (0, 0, math.radians(-10))
        mouth.location.y = mouth_y_base + 0.002
        mouth.scale = (0.044, 0.016, 0.008)
    elif expr == "angry":
        brow_l.location.y = brow_y_base - 0.008
        brow_r.location.y = brow_y_base - 0.008
        brow_l.rotation_euler = (0, 0, math.radians(-24))
        brow_r.rotation_euler = (0, 0, math.radians(24))
        mouth.location.y = mouth_y_base - 0.002
        mouth.scale = (0.036, 0.012, 0.008)
    elif expr == "determined":
        brow_l.location.y = brow_y_base - 0.005
        brow_r.location.y = brow_y_base - 0.005
        brow_l.rotation_euler = (0, 0, math.radians(-16))
        brow_r.rotation_euler = (0, 0, math.radians(16))
        mouth.location.y = mouth_y_base
        mouth.scale = (0.030, 0.007, 0.007)
    elif expr == "surprised":
        brow_l.location.y = brow_y_base + 0.018
        brow_r.location.y = brow_y_base + 0.018
        brow_l.rotation_euler = (0, 0, math.radians(6))
        brow_r.rotation_euler = (0, 0, math.radians(-6))
        mouth.location.y = mouth_y_base - 0.004
        mouth.scale = (0.024, 0.026, 0.009)
    else:  # neutral
        brow_l.location.y = brow_y_base
        brow_r.location.y = brow_y_base
        brow_l.rotation_euler = (0, 0, 0)
        brow_r.rotation_euler = (0, 0, 0)
        mouth.location.y = mouth_y_base
        mouth.scale = (0.032, 0.010, 0.007)


def load_character_asset(blend_path: str, prefix: str = ""):
    """Load a saved character .blend asset (procedural or imported) into the current scene."""
    with bpy.data.libraries.load(blend_path, link=False) as (data_from, data_to):
        data_to.objects = list(data_from.objects)

    arm_obj = None
    slash_arc = None
    loaded_roots = []
    for obj in data_to.objects:
        if obj is not None:
            orig_name = obj.name
            if prefix:
                obj.name = f"{prefix}{orig_name}"
            bpy.context.collection.objects.link(obj)
            if obj.parent is None:
                loaded_roots.append(obj)
            if orig_name == "AnimeHeroRig" or (arm_obj is None and obj.type == "ARMATURE"):
                arm_obj = obj
            elif orig_name == "Slash_Arc":
                slash_arc = obj

    if arm_obj is not None:
        for pb in arm_obj.pose.bones:
            pb.rotation_mode = "XYZ"
        return arm_obj, slash_arc

    # Imported static/prop-only mesh without an armature: wrap roots under an Empty
    bpy.ops.object.empty_add(type="PLAIN_AXES", location=(0, 0, 0))
    root_empty = bpy.context.active_object
    root_empty.name = f"{prefix}StaticCharRoot"
    for r in loaded_roots:
        r.parent = root_empty
    return root_empty, None


def save_character_asset(config: dict, output_dir: str):
    """Build character, save .blend and .json profile to output_dir."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    arm_obj, slash_arc, bone_names = build_anime_character(config)

    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    char_id = config["character_id"]
    blend_file = out_path / f"{char_id}.blend"
    json_file = out_path / f"{char_id}.json"

    bpy.ops.wm.save_as_mainfile(filepath=str(blend_file))

    profile = {
        "character_id": char_id,
        "name": config.get("name", char_id),
        "height_scale": float(config.get("height_scale", 1.0)),
        "hair_color": config.get("hair_color", "#242e6b"),
        "eye_color": config.get("eye_color", "#26bff2"),
        "jacket_color": config.get("jacket_color", "#1a1f2e"),
        "accent_color": config.get("accent_color", "#d12438"),
        "rig_name": arm_obj.name,
        "bones": bone_names,
        "supported_actions": SUPPORTED_ACTIONS,
        "supported_expressions": SUPPORTED_EXPRESSIONS,
        "blend_file": blend_file.name,
    }
    with open(json_file, "w", encoding="utf-8") as f:
        json.dump(profile, f, indent=2)

    print(f"SAVED_CHARACTER:{char_id}:{blend_file}", flush=True)


def _cli():
    argv = sys.argv
    if "--" not in argv:
        return
    argv = argv[argv.index("--") + 1 :]
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args(argv)
    with open(args.config, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    save_character_asset(cfg, args.output_dir)


if __name__ == "__main__":
    _cli()
