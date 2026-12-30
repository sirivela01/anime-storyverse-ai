import argparse
import math
import os
import random
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Vector


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    parser = argparse.ArgumentParser(description="Render 3D Anime Character PoC in Blender")
    parser.add_argument("--output-dir", required=True, help="Directory for rendered PNG frames")
    parser.add_argument("--fps", type=int, default=24)
    parser.add_argument("--frames", type=int, default=288)
    parser.add_argument("--width", type=int, default=960)
    parser.add_argument("--height", type=int, default=540)
    parser.add_argument("--engine", default="BLENDER_EEVEE_NEXT")
    parser.add_argument("--preview-frames", default="", help="Comma-separated frames to render instead of full animation")
    return parser.parse_args(argv)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_toon_material(name, base_color, shadow_color, rim_strength=0.15):
    """Create a 2-tone anime cel-shaded material using ShaderToRGB + Constant ColorRamp."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new("ShaderNodeOutputMaterial")
    out.location = (600, 0)

    diffuse = nodes.new("ShaderNodeBsdfDiffuse")
    diffuse.location = (-200, 0)
    diffuse.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)

    s2rgb = nodes.new("ShaderNodeShaderToRGB")
    s2rgb.location = (0, 0)

    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.location = (200, 0)
    ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = shadow_color
    ramp.color_ramp.elements[1].position = 0.38
    ramp.color_ramp.elements[1].color = base_color

    links.new(diffuse.outputs["BSDF"], s2rgb.inputs["Shader"])
    links.new(s2rgb.outputs["Color"], ramp.inputs["Fac"])

    if rim_strength > 0:
        fresnel = nodes.new("ShaderNodeLayerWeight")
        fresnel.location = (0, -220)
        fresnel.inputs["Blend"].default_value = 0.25

        rim_ramp = nodes.new("ShaderNodeValToRGB")
        rim_ramp.location = (200, -220)
        rim_ramp.color_ramp.interpolation = "CONSTANT"
        rim_ramp.color_ramp.elements[0].position = 0.0
        rim_ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
        rim_ramp.color_ramp.elements[1].position = 0.78
        rim_ramp.color_ramp.elements[1].color = (rim_strength, rim_strength, rim_strength, 1)

        add_rgb = nodes.new("ShaderNodeMix")
        add_rgb.data_type = "RGBA"
        add_rgb.blend_type = "ADD"
        add_rgb.location = (420, 0)
        add_rgb.inputs["Factor"].default_value = 1.0

        links.new(fresnel.outputs["Facing"], rim_ramp.inputs["Fac"])
        links.new(ramp.outputs["Color"], add_rgb.inputs[6])
        links.new(rim_ramp.outputs["Color"], add_rgb.inputs[7])
        links.new(add_rgb.outputs[2], out.inputs["Surface"])
    else:
        links.new(ramp.outputs["Color"], out.inputs["Surface"])

    return mat


def make_emission_material(name, color, strength=4.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    em = nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = color
    em.inputs["Strength"].default_value = strength
    links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def make_outline_material():
    mat = bpy.data.materials.new(name="AnimeOutline")
    mat.use_nodes = True
    mat.use_backface_culling = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    em = nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (0.04, 0.03, 0.06, 1.0)
    em.inputs["Strength"].default_value = 1.0
    links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def add_anime_outline(obj, outline_mat, thickness=0.008):
    obj.data.materials.append(outline_mat)
    mod = obj.modifiers.new(name="AnimeOutline", type="SOLIDIFY")
    mod.thickness = thickness
    mod.offset = 1.0
    mod.use_flip_normals = True
    mod.use_rim = False
    mod.material_offset = len(obj.data.materials) - 1


def create_limb_mesh(name, length, r_start, r_end, material, outline_mat=None, segments=14):
    """Create a smooth tapered capsule-like limb aligned along +Z from -0.02 to length+0.02."""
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
        t = v.co.z + 0.5  # 0 at bottom, 1 at top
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
    """Parent object to a specific bone in the armature for crisp skeletal animation."""
    obj.parent = armature
    obj.parent_type = "BONE"
    obj.parent_bone = bone_name
    # Reset local offset relative to bone tail? Blender BONE parenting puts origin at bone tail.
    # Offset by -bone.length along local Y (bone local axis) so origin is at bone head.
    bone = armature.data.bones[bone_name]
    obj.matrix_parent_inverse.identity()
    obj.location = (0, -bone.length, 0)


def build_anime_character():
    """Build a stylized 3D anime swordsman with full humanoid Armature rig."""
    mat_skin = make_toon_material("Skin", (0.99, 0.84, 0.76, 1), (0.86, 0.64, 0.56, 1), 0.12)
    mat_hair = make_toon_material("Hair", (0.14, 0.18, 0.42, 1), (0.06, 0.08, 0.22, 1), 0.25)
    mat_jacket = make_toon_material("Jacket", (0.10, 0.12, 0.18, 1), (0.04, 0.05, 0.09, 1), 0.20)
    mat_accent = make_toon_material("CrimsonAccent", (0.82, 0.14, 0.22, 1), (0.45, 0.06, 0.12, 1), 0.22)
    mat_pants = make_toon_material("Pants", (0.12, 0.13, 0.16, 1), (0.05, 0.05, 0.08, 1), 0.10)
    mat_boots = make_toon_material("Boots", (0.08, 0.07, 0.09, 1), (0.02, 0.02, 0.03, 1), 0.18)
    mat_eye_white = make_emission_material("EyeWhite", (0.98, 0.98, 1.0, 1), 1.1)
    mat_eye_iris = make_emission_material("EyeIris", (0.15, 0.75, 0.95, 1), 1.6)
    mat_eye_pupil = make_emission_material("EyePupil", (0.02, 0.03, 0.08, 1), 1.0)
    mat_blade = make_emission_material("EnergyBlade", (0.35, 0.88, 1.0, 1), 3.2)
    mat_hilt = make_toon_material("Hilt", (0.85, 0.68, 0.25, 1), (0.45, 0.32, 0.10, 1), 0.3)
    mat_outline = make_outline_material()

    # 1. Create Armature
    bpy.ops.object.armature_add(enter_editmode=True, location=(0, 0, 0))
    arm_obj = bpy.context.active_object
    arm_obj.name = "AnimeHeroRig"
    arm = arm_obj.data
    arm.name = "AnimeHeroArmature"

    # Remove default bone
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

    # Humanoid skeleton (~1.72m tall, facing +Y)
    add_bone("root", (0, 0, 0), (0, 0.35, 0))
    add_bone("hips", (0, 0, 0.92), (0, 0, 1.05), "root")
    add_bone("spine", (0, 0, 1.05), (0, 0, 1.24), "hips", connect=True)
    add_bone("chest", (0, 0, 1.24), (0, 0, 1.44), "spine", connect=True)
    add_bone("neck", (0, 0, 1.44), (0, 0, 1.52), "chest", connect=True)
    add_bone("head", (0, 0, 1.52), (0, 0, 1.74), "neck", connect=True)

    # Left Arm (+X is Left in Blender when facing +Y? Wait: +Y forward -> -X is Right, +X is Left?
    # Standard Blender: +Y is back, -Y is forward; OR if character faces +Y, +X is character's RIGHT and -X is character's LEFT.
    # Let's keep character facing +Y: +X = Right, -X = Left.
    add_bone("shoulder.L", (-0.04, 0, 1.40), (-0.17, 0, 1.40), "chest")
    add_bone("upper_arm.L", (-0.17, 0, 1.40), (-0.23, 0, 1.14), "shoulder.L", connect=True)
    add_bone("forearm.L", (-0.23, 0, 1.14), (-0.26, 0.03, 0.89), "upper_arm.L", connect=True)
    add_bone("hand.L", (-0.26, 0.03, 0.89), (-0.27, 0.05, 0.78), "forearm.L", connect=True)

    add_bone("shoulder.R", (0.04, 0, 1.40), (0.17, 0, 1.40), "chest")
    add_bone("upper_arm.R", (0.17, 0, 1.40), (0.23, 0, 1.14), "shoulder.R", connect=True)
    add_bone("forearm.R", (0.23, 0, 1.14), (0.26, 0.03, 0.89), "upper_arm.R", connect=True)
    add_bone("hand.R", (0.26, 0.03, 0.89), (0.27, 0.05, 0.78), "forearm.R", connect=True)

    # Legs
    add_bone("thigh.L", (-0.10, 0, 0.92), (-0.11, 0, 0.50), "hips")
    add_bone("shin.L", (-0.11, 0, 0.50), (-0.11, -0.02, 0.08), "thigh.L", connect=True)
    add_bone("foot.L", (-0.11, -0.02, 0.08), (-0.11, 0.14, 0.02), "shin.L", connect=True)

    add_bone("thigh.R", (0.10, 0, 0.92), (0.11, 0, 0.50), "hips")
    add_bone("shin.R", (0.11, 0, 0.50), (0.11, -0.02, 0.08), "thigh.R", connect=True)
    add_bone("foot.R", (0.11, -0.02, 0.08), (0.11, 0.14, 0.02), "shin.R", connect=True)

    bpy.ops.object.mode_set(mode="OBJECT")
    for pb in arm_obj.pose.bones:
        pb.rotation_mode = "XYZ"

    # 2. Build Stylized Body Parts & Bind to Bones
    # Note: In bone local space, +Y points from head to tail!
    # So we build meshes aligned with +Z, rotate -90 deg on X (so +Z becomes +Y), apply transform, and bind.
    def orient_and_bind(obj, bone_name, offset=(0, 0, 0), rot_euler=(0, 0, 0)):
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        # First bake object's world-space creation offset into mesh vertices around (0,0,0)
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        # Rotate -90 deg around X so +Z (up) becomes +Y (bone length axis)
        obj.rotation_euler = (-math.pi / 2 + rot_euler[0], rot_euler[1], rot_euler[2])
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
        bind_to_bone(obj, arm_obj, bone_name)
        obj.location = (
            obj.location[0] + offset[0],
            obj.location[1] + offset[1],
            obj.location[2] + offset[2],
        )

    # Hips / Obi sash
    hips_mesh = create_limb_mesh("Char_Hips", 0.15, 0.145, 0.13, mat_accent, mat_outline, 14)
    hips_mesh.scale = (1.15, 0.85, 1.0)
    orient_and_bind(hips_mesh, "hips")

    # Spine / Waist
    spine_mesh = create_limb_mesh("Char_Spine", 0.21, 0.125, 0.135, mat_jacket, mat_outline, 14)
    spine_mesh.scale = (1.1, 0.82, 1.0)
    orient_and_bind(spine_mesh, "spine")

    # Chest / Jacket torso
    chest_mesh = create_limb_mesh("Char_Chest", 0.23, 0.135, 0.165, mat_jacket, mat_outline, 14)
    chest_mesh.scale = (1.25, 0.85, 1.0)
    orient_and_bind(chest_mesh, "chest")

    # Crimson scarf / collar
    bpy.ops.mesh.primitive_torus_add(major_radius=0.11, minor_radius=0.035, location=(0, 0, 0))
    scarf = bpy.context.active_object
    scarf.name = "Char_Scarf"
    scarf.data.materials.append(mat_accent)
    add_anime_outline(scarf, mat_outline, 0.005)
    bind_to_bone(scarf, arm_obj, "neck")
    scarf.rotation_euler = (math.pi / 2, 0, 0)

    # Neck
    neck_mesh = create_limb_mesh("Char_Neck", 0.10, 0.048, 0.044, mat_skin, mat_outline, 10)
    orient_and_bind(neck_mesh, "neck")

    # Head (stylized anime face)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=14, radius=0.115, location=(0, 0, 0.11))
    head_mesh = bpy.context.active_object
    head_mesh.name = "Char_Head"
    # Taper chin slightly for anime jawline
    for v in head_mesh.data.vertices:
        if v.co.z < 0.09:
            factor = max(0.55, 1.0 - (0.09 - v.co.z) * 3.2)
            v.co.x *= factor
            v.co.y *= factor * 0.92
    bpy.ops.object.shade_smooth()
    head_mesh.data.materials.append(mat_skin)
    add_anime_outline(head_mesh, mat_outline, 0.005)
    orient_and_bind(head_mesh, "head")

    # Anime Eyes (on front of head, +Z in world before orient -> +Y after orient)
    for side, sx in [("L", -0.044), ("R", 0.044)]:
        # Sclera
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.024, location=(sx, 0.098, 0.115))
        eye = bpy.context.active_object
        eye.name = f"Char_Eye_{side}"
        eye.scale = (1.0, 0.35, 1.25)
        eye.data.materials.append(mat_eye_white)
        orient_and_bind(eye, "head")

        # Iris
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.015, location=(sx, 0.106, 0.113))
        iris = bpy.context.active_object
        iris.name = f"Char_Iris_{side}"
        iris.scale = (1.0, 0.3, 1.2)
        iris.data.materials.append(mat_eye_iris)
        orient_and_bind(iris, "head")

        # Pupil
        bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=6, radius=0.008, location=(sx, 0.110, 0.113))
        pupil = bpy.context.active_object
        pupil.name = f"Char_Pupil_{side}"
        pupil.scale = (1.0, 0.25, 1.15)
        pupil.data.materials.append(mat_eye_pupil)
        orient_and_bind(pupil, "head")

    # Spiky Anime Hair
    hair_spikes = [
        # Crown & back spikes
        ((0.0, -0.03, 0.21), (0.08, 0.08, 0.15), (-0.4, 0, 0)),
        ((-0.07, -0.02, 0.19), (0.07, 0.07, 0.14), (-0.3, 0.4, 0.2)),
        ((0.07, -0.02, 0.19), (0.07, 0.07, 0.14), (-0.3, -0.4, -0.2)),
        ((0.0, -0.08, 0.15), (0.09, 0.08, 0.16), (-1.1, 0, 0)),
        ((-0.08, -0.06, 0.13), (0.07, 0.07, 0.15), (-0.9, 0.5, 0)),
        ((0.08, -0.06, 0.13), (0.07, 0.07, 0.15), (-0.9, -0.5, 0)),
        # Side & front anime bangs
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

    # Hair cap (shifted slightly back so anime face skin shows clearly)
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

    # Katana Sword (attached to hand.R, extending along hand's forward/grip axis +Z in bone space)
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.015, depth=0.24, location=(0, 0, 0))
    hilt = bpy.context.active_object
    hilt.name = "Katana_Hilt"
    hilt.data.materials.append(mat_hilt)
    bind_to_bone(hilt, arm_obj, "hand.R")
    hilt.location = (0, -0.04, 0.02)
    hilt.rotation_euler = (0, 0, 0)

    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.048, depth=0.016, location=(0, 0, 0))
    guard = bpy.context.active_object
    guard.name = "Katana_Guard"
    guard.data.materials.append(mat_hilt)
    bind_to_bone(guard, arm_obj, "hand.R")
    guard.location = (0, -0.04, 0.14)
    guard.rotation_euler = (0, 0, 0)

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0))
    blade = bpy.context.active_object
    blade.name = "Katana_Blade"
    blade.scale = (0.010, 0.032, 0.94)
    blade.data.materials.append(mat_blade)
    add_anime_outline(blade, mat_outline, 0.003)
    bind_to_bone(blade, arm_obj, "hand.R")
    blade.location = (0, -0.04, 0.62)
    blade.rotation_euler = (0, 0, 0)

    # Crescent Energy Slash Arc (visible only during sword strike)
    bpy.ops.mesh.primitive_torus_add(major_radius=1.15, minor_radius=0.055, major_segments=36, minor_segments=6)
    slash_arc = bpy.context.active_object
    slash_arc.name = "Slash_Arc"
    slash_arc.scale = (1.0, 1.0, 0.08)
    # Keep only front crescent (-65 deg to +65 deg around +Y)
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

    return arm_obj, slash_arc


def build_environment():
    """Build a 3D stylized anime shrine courtyard environment."""
    mat_ground = make_toon_material("Ground", (0.16, 0.22, 0.16, 1), (0.08, 0.11, 0.09, 1), 0.05)
    mat_stone = make_toon_material("Stone", (0.42, 0.43, 0.46, 1), (0.22, 0.23, 0.26, 1), 0.08)
    mat_torii = make_toon_material("ToriiRed", (0.78, 0.12, 0.10, 1), (0.40, 0.05, 0.05, 1), 0.15)
    mat_wood = make_toon_material("DarkWood", (0.18, 0.11, 0.08, 1), (0.09, 0.05, 0.04, 1), 0.05)
    mat_sakura = make_toon_material("Sakura", (0.98, 0.62, 0.76, 1), (0.75, 0.35, 0.52, 1), 0.25)
    mat_lantern = make_emission_material("LanternGlow", (1.0, 0.72, 0.28, 1), 4.5)
    mat_target = make_toon_material("TargetWood", (0.52, 0.34, 0.18, 1), (0.28, 0.16, 0.08, 1), 0.1)

    # Ground plane
    bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, 0))
    ground = bpy.context.active_object
    ground.name = "Env_Ground"
    ground.data.materials.append(mat_ground)

    # Stone pathway tiles along Y (-8 to +12)
    for i in range(-8, 13):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, i * 1.1, 0.02))
        tile = bpy.context.active_object
        tile.name = f"Env_Tile_{i}"
        tile.scale = (2.4, 0.95, 0.04)
        tile.data.materials.append(mat_stone)

    # Red Torii Gate at Y = -2.0
    for sx in (-1.7, 1.7):
        bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.16, depth=4.2, location=(sx, -2.0, 2.1))
        pillar = bpy.context.active_object
        pillar.name = f"Torii_Pillar_{sx}"
        pillar.data.materials.append(mat_torii)

        bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.22, depth=0.45, location=(sx, -2.0, 0.22))
        base = bpy.context.active_object
        base.name = f"Torii_Base_{sx}"
        base.data.materials.append(mat_stone)

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, -2.0, 4.2))
    top_beam = bpy.context.active_object
    top_beam.name = "Torii_Kasagi"
    top_beam.scale = (4.8, 0.42, 0.28)
    top_beam.data.materials.append(mat_torii)

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, -2.0, 3.45))
    mid_beam = bpy.context.active_object
    mid_beam.name = "Torii_Nuki"
    mid_beam.scale = (4.0, 0.22, 0.20)
    mid_beam.data.materials.append(mat_torii)

    # Stone Lanterns lining the path (wide at x = +-3.4 so camera never gets blocked)
    for ly in (-4.5, 1.0, 5.5):
        for sx in (-3.4, 3.4):
            bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.16, depth=1.1, location=(sx, ly, 0.55))
            post = bpy.context.active_object
            post.data.materials.append(mat_stone)

            bpy.ops.mesh.primitive_cube_add(size=0.32, location=(sx, ly, 1.25))
            box = bpy.context.active_object
            box.data.materials.append(mat_lantern)

            bpy.ops.mesh.primitive_cone_add(vertices=4, radius1=0.36, radius2=0.05, depth=0.28, location=(sx, ly, 1.55))
            cap = bpy.context.active_object
            cap.rotation_euler = (0, 0, math.pi / 4)
            cap.data.materials.append(mat_stone)

    # Stylized Sakura Trees
    tree_positions = [(-5.4, -1.0), (5.6, 2.5), (-5.6, 6.5), (5.4, 8.5)]
    for idx, (tx, ty) in enumerate(tree_positions):
        bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.24, depth=3.2, location=(tx, ty, 1.6))
        trunk = bpy.context.active_object
        trunk.name = f"Sakura_Trunk_{idx}"
        trunk.data.materials.append(mat_wood)

        for cx, cy, cz, cr in [(0, 0, 3.6, 1.7), (-0.8, 0.4, 3.2, 1.2), (0.9, -0.3, 3.3, 1.3)]:
            bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=cr, location=(tx + cx, ty + cy, cz))
            canopy = bpy.context.active_object
            canopy.name = f"Sakura_Canopy_{idx}"
            canopy.data.materials.append(mat_sakura)

    # Training Target Pillar at (-0.65, 8.6) so it doesn't block the front-right camera
    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.20, depth=1.55, location=(-0.65, 8.6, 0.775))
    dummy = bpy.context.active_object
    dummy.name = "Training_Target"
    dummy.data.materials.append(mat_target)

    # Anime Sunset World Sky
    world = bpy.data.worlds.new("AnimeWorld")
    bpy.context.scene.world = world
    world.use_nodes = True
    wnodes = world.node_tree.nodes
    wlinks = world.node_tree.links
    wnodes.clear()

    wout = wnodes.new("ShaderNodeOutputWorld")
    bg = wnodes.new("ShaderNodeBackground")
    tex_coord = wnodes.new("ShaderNodeTexCoord")
    sep = wnodes.new("ShaderNodeSeparateXYZ")
    ramp = wnodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.95, 0.42, 0.28, 1.0)
    ramp.color_ramp.elements[1].position = 0.45
    ramp.color_ramp.elements[1].color = (0.12, 0.16, 0.38, 1.0)

    wlinks.new(tex_coord.outputs["Generated"], sep.inputs["Vector"])
    wlinks.new(sep.outputs["Z"], ramp.inputs["Fac"])
    wlinks.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 0.45
    wlinks.new(bg.outputs["Background"], wout.inputs["Surface"])

    # Key Sun Light + Rim Light
    bpy.ops.object.light_add(type="SUN", location=(5, -5, 10))
    sun = bpy.context.active_object
    sun.data.energy = 2.6
    sun.data.color = (1.0, 0.94, 0.86)
    sun.rotation_euler = (math.radians(52), math.radians(15), math.radians(35))

    bpy.ops.object.light_add(type="SUN", location=(-6, 8, 6))
    rim = bpy.context.active_object
    rim.data.energy = 1.0
    rim.data.color = (0.45, 0.72, 1.0)
    rim.rotation_euler = (math.radians(115), 0, math.radians(-30))


def key_bone(pb, frame, loc=None, rot_deg=None):
    if loc is not None:
        pb.location = Vector(loc)
        pb.keyframe_insert(data_path="location", frame=frame)
    if rot_deg is not None:
        pb.rotation_euler = Euler(tuple(math.radians(a) for a in rot_deg), "XYZ")
        pb.keyframe_insert(data_path="rotation_euler", frame=frame)


def animate_character(arm_obj, slash_arc, total_frames):
    """
    Choreograph 4 distinct skeletal animations across the timeline:
    1. Walk (0% - 25%): Steady walk through the Torii gate
    2. Run (25% - 50%): Fast forward-leaning sprint
    3. Jump (50% - 71%): Anticipation crouch -> high parabolic leap -> landing
    4. Sword Attack (71% - 100%): Combat stance -> wind-up -> diagonal slash -> heroic finish
    """
    pb = arm_obj.pose.bones
    f_walk_end = int(total_frames * 0.25)
    f_run_end = int(total_frames * 0.50)
    f_jump_end = int(total_frames * 0.71)

    def reset_upper(f):
        key_bone(pb["spine"], f, rot_deg=(0, 0, 0))
        key_bone(pb["chest"], f, rot_deg=(0, 0, 0))
        key_bone(pb["head"], f, rot_deg=(0, 0, 0))

    # --- 1. WALKING (Frames 1 .. f_walk_end) ---
    walk_step = 9
    for f in range(1, f_walk_end + 1, 3):
        t = (f - 1) / max(1, f_walk_end - 1)
        y_pos = -6.0 + t * 3.5  # -6.0 -> -2.5
        phase = (f / walk_step) * math.pi
        bob = abs(math.sin(phase)) * 0.045
        key_bone(pb["root"], f, loc=(0, y_pos, 0), rot_deg=(0, 0, 0))
        key_bone(pb["hips"], f, loc=(0, bob, 0), rot_deg=(2, 0, math.sin(phase) * 4))
        key_bone(pb["spine"], f, rot_deg=(4, 0, -math.sin(phase) * 3))
        key_bone(pb["chest"], f, rot_deg=(2, 0, -math.sin(phase) * 4))
        key_bone(pb["head"], f, rot_deg=(-4, 0, 0))

        swing = math.sin(phase) * 32
        knee_l = max(0, -math.cos(phase)) * 38
        knee_r = max(0, math.cos(phase)) * 38
        key_bone(pb["thigh.L"], f, rot_deg=(swing, 0, 0))
        key_bone(pb["shin.L"], f, rot_deg=(-knee_l, 0, 0))
        key_bone(pb["foot.L"], f, rot_deg=(knee_l * 0.4, 0, 0))

        key_bone(pb["thigh.R"], f, rot_deg=(-swing, 0, 0))
        key_bone(pb["shin.R"], f, rot_deg=(-knee_r, 0, 0))
        key_bone(pb["foot.R"], f, rot_deg=(knee_r * 0.4, 0, 0))

        key_bone(pb["upper_arm.L"], f, rot_deg=(-swing * 0.75, 0, 8))
        key_bone(pb["forearm.L"], f, rot_deg=(18, 0, 0))
        key_bone(pb["upper_arm.R"], f, rot_deg=(swing * 0.55 - 10, 0, -10))
        key_bone(pb["forearm.R"], f, rot_deg=(25, 0, 0))
        key_bone(pb["hand.R"], f, rot_deg=(0, 0, 0))

    # --- 2. RUNNING (Frames f_walk_end+1 .. f_run_end) ---
    run_step = 6
    for f in range(f_walk_end + 1, f_run_end + 1, 2):
        t = (f - f_walk_end) / max(1, f_run_end - f_walk_end)
        y_pos = -2.5 + t * 6.0  # -2.5 -> +3.5
        phase = ((f - f_walk_end) / run_step) * math.pi
        bob = abs(math.sin(phase)) * 0.08
        key_bone(pb["root"], f, loc=(0, y_pos, 0), rot_deg=(0, 0, 0))
        key_bone(pb["hips"], f, loc=(0, bob, 0), rot_deg=(8, 0, math.sin(phase) * 7))
        key_bone(pb["spine"], f, rot_deg=(14, 0, -math.sin(phase) * 6))
        key_bone(pb["chest"], f, rot_deg=(10, 0, -math.sin(phase) * 8))
        key_bone(pb["head"], f, rot_deg=(-18, 0, 0))

        swing = math.sin(phase) * 58
        knee_l = max(0, -math.cos(phase)) * 75 + 10
        knee_r = max(0, math.cos(phase)) * 75 + 10
        key_bone(pb["thigh.L"], f, rot_deg=(swing, 0, 0))
        key_bone(pb["shin.L"], f, rot_deg=(-knee_l, 0, 0))
        key_bone(pb["foot.L"], f, rot_deg=(15, 0, 0))

        key_bone(pb["thigh.R"], f, rot_deg=(-swing, 0, 0))
        key_bone(pb["shin.R"], f, rot_deg=(-knee_r, 0, 0))
        key_bone(pb["foot.R"], f, rot_deg=(15, 0, 0))

        key_bone(pb["upper_arm.L"], f, rot_deg=(-swing * 0.9, 0, 12))
        key_bone(pb["forearm.L"], f, rot_deg=(65, 0, 0))
        key_bone(pb["upper_arm.R"], f, rot_deg=(swing * 0.7 - 15, 0, -14))
        key_bone(pb["forearm.R"], f, rot_deg=(55, 0, 0))
        key_bone(pb["hand.R"], f, rot_deg=(-15, 0, 0))

    # --- 3. JUMPING (Frames f_run_end+1 .. f_jump_end) ---
    jump_dur = f_jump_end - f_run_end
    f_crouch = f_run_end + int(jump_dur * 0.18)
    f_apex = f_run_end + int(jump_dur * 0.55)
    f_land = f_run_end + int(jump_dur * 0.85)

    # Crouch anticipation
    key_bone(pb["root"], f_crouch, loc=(0, 3.8, 0))
    key_bone(pb["hips"], f_crouch, loc=(0, -0.24, 0), rot_deg=(15, 0, 0))
    key_bone(pb["spine"], f_crouch, rot_deg=(20, 0, 0))
    key_bone(pb["chest"], f_crouch, rot_deg=(10, 0, 0))
    key_bone(pb["head"], f_crouch, rot_deg=(-20, 0, 0))
    key_bone(pb["thigh.L"], f_crouch, rot_deg=(55, 0, 0))
    key_bone(pb["shin.L"], f_crouch, rot_deg=(-85, 0, 0))
    key_bone(pb["thigh.R"], f_crouch, rot_deg=(55, 0, 0))
    key_bone(pb["shin.R"], f_crouch, rot_deg=(-85, 0, 0))
    key_bone(pb["upper_arm.L"], f_crouch, rot_deg=(-45, 0, 15))
    key_bone(pb["upper_arm.R"], f_crouch, rot_deg=(-45, 0, -15))

    # Parabolic air frames
    for f in range(f_crouch + 2, f_land, 2):
        u = (f - f_crouch) / max(1, f_land - f_crouch)
        z_arc = 4.0 * 1.55 * u * (1.0 - u)  # peak 1.55m
        y_pos = 3.8 + u * 2.8  # 3.8 -> 6.6
        key_bone(pb["root"], f, loc=(0, y_pos, z_arc))
        key_bone(pb["hips"], f, loc=(0, 0, 0), rot_deg=(-10 + u * 20, 0, 0))
        key_bone(pb["spine"], f, rot_deg=(-8, 0, 0))
        key_bone(pb["chest"], f, rot_deg=(5, 0, 0))
        key_bone(pb["head"], f, rot_deg=(5, 0, 0))
        key_bone(pb["thigh.L"], f, rot_deg=(48, 0, 0))
        key_bone(pb["shin.L"], f, rot_deg=(-70, 0, 0))
        key_bone(pb["thigh.R"], f, rot_deg=(-15, 0, 0))
        key_bone(pb["shin.R"], f, rot_deg=(-35, 0, 0))
        key_bone(pb["upper_arm.L"], f, rot_deg=(115, 0, 28))
        key_bone(pb["forearm.L"], f, rot_deg=(20, 0, 0))
        key_bone(pb["upper_arm.R"], f, rot_deg=(95, 0, -28))
        key_bone(pb["forearm.R"], f, rot_deg=(25, 0, 0))

    # Landing impact
    key_bone(pb["root"], f_land, loc=(0, 6.6, 0))
    key_bone(pb["hips"], f_land, loc=(0, -0.22, 0), rot_deg=(12, 0, 0))
    key_bone(pb["thigh.L"], f_land, rot_deg=(50, 0, 0))
    key_bone(pb["shin.L"], f_land, rot_deg=(-78, 0, 0))
    key_bone(pb["thigh.R"], f_land, rot_deg=(50, 0, 0))
    key_bone(pb["shin.R"], f_land, rot_deg=(-78, 0, 0))

    # Recovery to combat stance
    key_bone(pb["root"], f_jump_end, loc=(0, 6.8, 0))
    key_bone(pb["hips"], f_jump_end, loc=(0, -0.04, 0), rot_deg=(4, 0, -22))
    key_bone(pb["spine"], f_jump_end, rot_deg=(8, 0, 12))
    key_bone(pb["chest"], f_jump_end, rot_deg=(5, 0, 15))
    key_bone(pb["head"], f_jump_end, rot_deg=(-5, 0, -8))
    key_bone(pb["thigh.L"], f_jump_end, rot_deg=(25, 0, 8))
    key_bone(pb["shin.L"], f_jump_end, rot_deg=(-30, 0, 0))
    key_bone(pb["thigh.R"], f_jump_end, rot_deg=(-22, 0, -8))
    key_bone(pb["shin.R"], f_jump_end, rot_deg=(-18, 0, 0))
    key_bone(pb["upper_arm.L"], f_jump_end, rot_deg=(35, 0, 20))
    key_bone(pb["forearm.L"], f_jump_end, rot_deg=(45, 0, 0))
    key_bone(pb["upper_arm.R"], f_jump_end, rot_deg=(40, 0, -35))
    key_bone(pb["forearm.R"], f_jump_end, rot_deg=(55, 0, 0))

    # --- 4. SWORD ATTACK (Frames f_jump_end+1 .. total_frames) ---
    atk_dur = total_frames - f_jump_end
    f_windup = f_jump_end + int(atk_dur * 0.28)
    f_strike = f_jump_end + int(atk_dur * 0.48)
    f_follow = f_jump_end + int(atk_dur * 0.68)

    # Wind-up: coil torso back, raise Katana high behind right shoulder
    key_bone(pb["root"], f_windup, loc=(0, 6.8, 0))
    key_bone(pb["hips"], f_windup, loc=(0, -0.06, 0), rot_deg=(6, 0, -38))
    key_bone(pb["spine"], f_windup, rot_deg=(5, 0, -18))
    key_bone(pb["chest"], f_windup, rot_deg=(-5, 0, -24))
    key_bone(pb["head"], f_windup, rot_deg=(0, 0, 35))
    key_bone(pb["upper_arm.R"], f_windup, rot_deg=(135, -35, -45))
    key_bone(pb["forearm.R"], f_windup, rot_deg=(60, 0, 0))
    key_bone(pb["hand.R"], f_windup, rot_deg=(15, 0, 0))
    key_bone(pb["upper_arm.L"], f_windup, rot_deg=(55, 0, 25))
    key_bone(pb["forearm.L"], f_windup, rot_deg=(50, 0, 0))

    # Lunge & Diagonal Slash!
    key_bone(pb["root"], f_strike, loc=(0, 7.65, 0))
    key_bone(pb["hips"], f_strike, loc=(0, -0.14, 0), rot_deg=(14, 0, 32))
    key_bone(pb["spine"], f_strike, rot_deg=(16, 0, 22))
    key_bone(pb["chest"], f_strike, rot_deg=(14, 0, 28))
    key_bone(pb["head"], f_strike, rot_deg=(-12, 0, -28))
    key_bone(pb["thigh.L"], f_strike, rot_deg=(52, 0, 10))
    key_bone(pb["shin.L"], f_strike, rot_deg=(-65, 0, 0))
    key_bone(pb["thigh.R"], f_strike, rot_deg=(-38, 0, -10))
    key_bone(pb["shin.R"], f_strike, rot_deg=(-15, 0, 0))
    key_bone(pb["upper_arm.R"], f_strike, rot_deg=(62, 45, 55))
    key_bone(pb["forearm.R"], f_strike, rot_deg=(12, 0, 0))
    key_bone(pb["hand.R"], f_strike, rot_deg=(-25, 0, 0))
    key_bone(pb["upper_arm.L"], f_strike, rot_deg=(-25, 0, 35))
    key_bone(pb["forearm.L"], f_strike, rot_deg=(30, 0, 0))

    # Follow-through & Heroic Finish Pose
    key_bone(pb["root"], f_follow, loc=(0, 7.72, 0))
    key_bone(pb["hips"], f_follow, loc=(0, -0.10, 0), rot_deg=(10, 0, 26))
    key_bone(pb["chest"], f_follow, rot_deg=(8, 0, 20))
    key_bone(pb["upper_arm.R"], f_follow, rot_deg=(45, 25, 42))
    key_bone(pb["forearm.R"], f_follow, rot_deg=(18, 0, 0))

    # Hold heroic pose with subtle breathing until end
    key_bone(pb["root"], total_frames, loc=(0, 7.72, 0))
    key_bone(pb["hips"], total_frames, loc=(0, -0.09, 0), rot_deg=(8, 0, 24))
    key_bone(pb["chest"], total_frames, rot_deg=(6, 0, 18))
    key_bone(pb["upper_arm.R"], total_frames, rot_deg=(42, 22, 40))

    # Animate Slash Arc visibility & sweep during strike
    slash_arc.location = (0.15, 7.85, 1.15)
    slash_arc.rotation_euler = (math.radians(-22), math.radians(15), math.radians(-30))
    slash_arc.hide_render = True
    slash_arc.keyframe_insert(data_path="hide_render", frame=1)
    slash_arc.keyframe_insert(data_path="hide_render", frame=f_strike - 4)
    slash_arc.hide_render = False
    slash_arc.keyframe_insert(data_path="hide_render", frame=f_strike - 2)
    slash_arc.keyframe_insert(data_path="hide_render", frame=f_strike + 6)
    slash_arc.hide_render = True
    slash_arc.keyframe_insert(data_path="hide_render", frame=f_strike + 8)


def setup_cinematic_camera(arm_obj, total_frames):
    """Add a dynamic cinematic camera tracking the character."""
    bpy.ops.object.empty_add(type="PLAIN_AXES", location=(0, -6.0, 1.1))
    cam_target = bpy.context.active_object
    cam_target.name = "Camera_Target"

    # Follow character's root Y/Z motion smoothly
    f_walk_end = int(total_frames * 0.25)
    f_run_end = int(total_frames * 0.50)
    f_jump_end = int(total_frames * 0.71)

    target_keyframes = [
        (1, (0, -6.0, 1.1)),
        (f_walk_end, (0, -2.5, 1.1)),
        (f_run_end, (0, 3.5, 1.1)),
        (int((f_run_end + f_jump_end) * 0.5), (0, 5.2, 2.2)),
        (f_jump_end, (0, 6.8, 1.05)),
        (total_frames, (0.1, 7.7, 1.15)),
    ]
    for f, loc in target_keyframes:
        cam_target.location = loc
        cam_target.keyframe_insert(data_path="location", frame=f)

    bpy.ops.object.camera_add(location=(2.8, -2.5, 1.5))
    cam = bpy.context.active_object
    cam.name = "Cinematic_Camera"
    cam.data.lens = 32.0
    bpy.context.scene.camera = cam

    track = cam.constraints.new(type="TRACK_TO")
    track.target = cam_target
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"

    cam_keyframes = [
        (1, (2.6, -2.0, 1.45)),         # Front-right hero angle showing face & Torii gate during walk
        (f_walk_end, (3.0, 0.8, 1.5)),  # Front-3/4 tracking as he passes Torii gate
        (f_run_end, (3.4, 5.5, 1.4)),   # Dynamic front-side dolly during run
        (int((f_run_end + f_jump_end) * 0.5), (3.5, 7.8, 1.15)), # Wide low angle capturing full jump!
        (f_jump_end, (3.1, 10.2, 1.45)), # Front-3/4 action angle for sword attack
        (total_frames, (2.6, 11.0, 1.55)), # Dramatic hero finish
    ]
    for f, loc in cam_keyframes:
        cam.location = loc
        cam.keyframe_insert(data_path="location", frame=f)

    return cam


def configure_render(output_dir, fps, total_frames, width, height, engine):
    scene = bpy.context.scene
    scene.render.engine = engine
    scene.render.fps = fps
    scene.frame_start = 1
    scene.frame_end = total_frames
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = os.path.join(output_dir, "frame_")
    scene.view_settings.view_transform = "Standard"

    if engine == "BLENDER_EEVEE_NEXT":
        scene.eevee.taa_render_samples = 8
    elif engine == "BLENDER_EEVEE":
        scene.eevee.taa_render_samples = 8


def main():
    args = parse_args()
    output_dir = os.path.abspath(args.output_dir)
    os.makedirs(output_dir, exist_ok=True)
    clear_scene()
    arm_obj, slash_arc = build_anime_character()
    build_environment()
    animate_character(arm_obj, slash_arc, args.frames)
    setup_cinematic_camera(arm_obj, args.frames)
    configure_render(output_dir, args.fps, args.frames, args.width, args.height, args.engine)

    if args.preview_frames:
        for f_str in args.preview_frames.split(","):
            f_num = int(f_str.strip())
            bpy.context.scene.frame_set(f_num)
            bpy.context.scene.render.filepath = os.path.join(output_dir, f"preview_{f_num:04d}.png")
            bpy.ops.render.render(write_still=True)
    else:
        bpy.ops.render.render(animation=True)


if __name__ == "__main__":
    main()
