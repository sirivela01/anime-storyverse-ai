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

from materials import add_anime_outline, make_outline_material

STANDARD_HEIGHT_METERS = 1.75
SUPPORTED_FORMATS = {".glb", ".gltf", ".fbx", ".obj"}
CORE_RIG_BONES = {"hips", "spine", "chest", "head", "thigh.L", "thigh.R", "upper_arm.L", "upper_arm.R"}


def _import_model(filepath: str):
    ext = Path(filepath).suffix.lower()
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=filepath)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=filepath)
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=filepath)
    else:
        raise ValueError(f"Unsupported 3D format: {ext}")


def _compute_world_bounds(objs):
    mins = Vector((float("inf"), float("inf"), float("inf")))
    maxs = Vector((float("-inf"), float("-inf"), float("-inf")))
    has_verts = False
    for obj in objs:
        if obj.type == "MESH":
            for corner in obj.bound_box:
                wc = obj.matrix_world @ Vector(corner)
                mins.x = min(mins.x, wc.x)
                mins.y = min(mins.y, wc.y)
                mins.z = min(mins.z, wc.z)
                maxs.x = max(maxs.x, wc.x)
                maxs.y = max(maxs.y, wc.y)
                maxs.z = max(maxs.z, wc.z)
                has_verts = True
    if not has_verts:
        return Vector((0, 0, 0)), Vector((0, 0, 1.75))
    return mins, maxs


def _apply_anime_shader_to_imported(objs):
    """Apply toon/cel shading (preserving image textures if present) and ink outline."""
    outline_mat = make_outline_material()
    for obj in objs:
        if obj.type != "MESH":
            continue
        for slot in obj.material_slots:
            mat = slot.material
            if mat is None or not mat.use_nodes:
                continue
            nodes = mat.node_tree.nodes
            links = mat.node_tree.links
            out = next((n for n in nodes if n.type == "OUTPUT_MATERIAL"), None)
            if out is None:
                continue
            # Preserve any existing image texture node if present
            img_node = next((n for n in nodes if n.type == "TEX_IMAGE"), None)
            bsdf = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
            base_col = (0.75, 0.75, 0.80, 1.0)
            if bsdf and "Base Color" in bsdf.inputs:
                val = bsdf.inputs["Base Color"].default_value
                base_col = (val[0], val[1], val[2], 1.0)

            s2rgb = nodes.new("ShaderNodeShaderToRGB")
            s2rgb.location = (180, 0)
            diff = nodes.new("ShaderNodeBsdfDiffuse")
            diff.location = (-20, 0)
            diff.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)

            ramp = nodes.new("ShaderNodeValToRGB")
            ramp.location = (360, 0)
            ramp.color_ramp.interpolation = "CONSTANT"
            ramp.color_ramp.elements[0].position = 0.0
            ramp.color_ramp.elements[0].color = (0.45, 0.45, 0.52, 1.0)
            ramp.color_ramp.elements[1].position = 0.38
            ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)

            links.new(diff.outputs["BSDF"], s2rgb.inputs["Shader"])
            links.new(s2rgb.outputs["Color"], ramp.inputs["Fac"])

            mix = nodes.new("ShaderNodeMix")
            mix.data_type = "RGBA"
            mix.blend_type = "MULTIPLY"
            mix.location = (580, 0)
            mix.inputs["Factor"].default_value = 1.0
            links.new(ramp.outputs["Color"], mix.inputs[7])
            if img_node is not None:
                links.new(img_node.outputs["Color"], mix.inputs[6])
            else:
                mix.inputs[6].default_value = base_col

            links.new(mix.outputs[2], out.inputs["Surface"])

        if not any(m.type == "SOLIDIFY" and "Outline" in m.name for m in obj.modifiers):
            add_anime_outline(obj, outline_mat, thickness=0.005)


def import_and_normalize_character(
    input_file: str,
    character_id: str,
    name: str,
    role: str,
    output_dir: str,
    apply_anime_shader: bool = True,
):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _import_model(input_file)

    imported_objs = list(bpy.context.scene.objects)
    if not imported_objs:
        raise RuntimeError("No objects found in imported 3D file.")

    # Normalize scale & placement using top-level root objects
    top_roots = [o for o in imported_objs if o.parent is None]
    bpy.context.view_layer.update()
    mins, maxs = _compute_world_bounds(imported_objs)
    height = max(0.01, maxs.z - mins.z)
    scale_factor = STANDARD_HEIGHT_METERS / height

    for r in top_roots:
        r.scale = (r.scale.x * scale_factor, r.scale.y * scale_factor, r.scale.z * scale_factor)
    bpy.context.view_layer.update()

    mins, maxs = _compute_world_bounds(imported_objs)
    cx = (mins.x + maxs.x) * 0.5
    cy = (mins.y + maxs.y) * 0.5
    cz = mins.z
    for r in top_roots:
        r.location = (r.location.x - cx, r.location.y - cy, r.location.z - cz)

    if apply_anime_shader:
        _apply_anime_shader_to_imported(imported_objs)

    # Inspect armature & shape keys
    armatures = [o for o in imported_objs if o.type == "ARMATURE"]
    bone_names = []
    if armatures:
        bone_names = [b.name for b in armatures[0].data.bones]

    shape_keys = []
    for o in imported_objs:
        if o.type == "MESH" and o.data.shape_keys and o.data.shape_keys.key_blocks:
            shape_keys.extend([kb.name for kb in o.data.shape_keys.key_blocks if kb.name != "Basis"])

    has_armature = len(armatures) > 0
    has_shape_keys = len(shape_keys) > 0
    has_core_rig = CORE_RIG_BONES.issubset(set(bone_names))
    compatible_actions = (
        ["idle", "walk", "run", "jump", "turn", "draw_sword", "sword_slash", "defend", "hit_react"]
        if has_core_rig
        else (["idle", "turn"] if has_armature else ["idle"])
    )

    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    blend_file = out_path / f"{character_id}.blend"
    json_file = out_path / f"{character_id}.json"

    bpy.ops.wm.save_as_mainfile(filepath=str(blend_file))

    profile = {
        "character_id": character_id,
        "name": name,
        "role": role,
        "source": "imported",
        "original_format": Path(input_file).suffix.lower(),
        "height_scale": 1.0,
        "has_armature": has_armature,
        "has_shape_keys": has_shape_keys,
        "rig_name": armatures[0].name if armatures else None,
        "bones": bone_names,
        "shape_keys": shape_keys,
        "compatible_actions": compatible_actions,
        "supported_actions": compatible_actions,
        "supported_expressions": ["neutral"],
        "blend_file": blend_file.name,
    }
    with open(json_file, "w", encoding="utf-8") as f:
        json.dump(profile, f, indent=2)

    print(f"IMPORTED_CHARACTER:{character_id}:{blend_file}", flush=True)


def _cli():
    argv = sys.argv
    if "--" not in argv:
        return
    argv = argv[argv.index("--") + 1 :]
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-file", required=True)
    parser.add_argument("--character-id", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--role", default="hero")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--apply-anime-shader", default="true")
    args = parser.parse_args(argv)
    import_and_normalize_character(
        input_file=args.input_file,
        character_id=args.character_id,
        name=args.name,
        role=args.role,
        output_dir=args.output_dir,
        apply_anime_shader=args.apply_anime_shader.lower() in ("1", "true", "yes"),
    )


if __name__ == "__main__":
    _cli()
