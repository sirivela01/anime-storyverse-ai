import argparse
import json
import math
import os
import sys
from pathlib import Path

import bpy
from mathutils import Vector

SCRIPTS_ROOT = Path(__file__).resolve().parent
if str(SCRIPTS_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_ROOT))

from animations.action_library import apply_action_sequence
from animations.facial_anim import (
    apply_auto_blink,
    apply_head_micro_idle,
    apply_lipsync_animation,
)
from characters.character_builder import apply_expression, load_character_asset
from environments.env_builder import build_environment
from lighting.mood_presets import apply_lighting_mood
from shaders.anime_shader import apply_anime_style_pass
from vfx.anime_vfx import add_atmospheric_particles, add_impact_spark_vfx


def _interpolate_pos(track_points: list, frame: int) -> Vector:
    if not track_points:
        return Vector((0.0, 0.0, 0.0))
    if frame <= track_points[0][0]:
        return track_points[0][1].copy()
    if frame >= track_points[-1][0]:
        return track_points[-1][1].copy()
    for i in range(len(track_points) - 1):
        f0, p0 = track_points[i]
        f1, p1 = track_points[i + 1]
        if f0 <= frame <= f1:
            t = (frame - f0) / max(1, f1 - f0)
            return p0.lerp(p1, t)
    return track_points[-1][1].copy()


def _camera_offset_for_mode(mode: str, u: float) -> Vector:
    m = (mode or "follow_dynamic").lower()
    if m == "hero_front":
        return Vector((2.2, 3.4, 1.35))
    if m == "side_tracking":
        return Vector((4.2, 0.2, 1.50))
    if m == "dramatic_low":
        return Vector((2.6, 2.8, 0.72))
    if m == "wide_battle":
        return Vector((0.2, -5.8, 1.85))
    if m == "over_shoulder_hero":
        return Vector((-3.2, -1.6, 1.45))
    if m == "closeup_clash":
        return Vector((0.8, -3.2, 1.25))
    # follow_dynamic
    return Vector((2.6 + u * 0.6, 3.0 - u * 0.3, 1.45 - 0.2 * math.sin(u * math.pi)))


def setup_camera(
    role_tracks: dict,
    camera_mode: str,
    camera_cuts: list,
    fps: int,
    total_frames: int,
):
    """Configure cinematic camera with single-mode tracking or multi-cut choreography."""
    all_tracks = list(role_tracks.values())
    init_pos = _interpolate_pos(all_tracks[0], 1) if all_tracks else Vector((0, 0, 0))

    bpy.ops.object.empty_add(type="PLAIN_AXES", location=(init_pos.x, init_pos.y, init_pos.z + 1.15))
    cam_target = bpy.context.active_object
    cam_target.name = "Camera_Target"

    bpy.ops.object.camera_add(location=(init_pos.x + 2.8, init_pos.y + 3.0, 1.5))
    cam = bpy.context.active_object
    cam.name = "Cinematic_Camera"
    cam.data.lens = 32.0
    bpy.context.scene.camera = cam

    track = cam.constraints.new(type="TRACK_TO")
    track.target = cam_target
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"

    def target_pos_at(frame: int, target_role: str = "all") -> Vector:
        if target_role != "all" and target_role in role_tracks:
            return _interpolate_pos(role_tracks[target_role], frame)
        if not all_tracks:
            return Vector((0.0, 0.0, 0.0))
        acc = Vector((0.0, 0.0, 0.0))
        for tr in all_tracks:
            acc += _interpolate_pos(tr, frame)
        return acc / len(all_tracks)

    if camera_cuts:
        # Step through explicit cinematic camera cuts with crisp transitions
        for cut in camera_cuts:
            f0 = max(1, int(round(float(cut.get("start", 0.0)) * fps)) + 1)
            f1 = min(total_frames, max(f0 + 1, int(round(float(cut.get("end", 2.0)) * fps))))
            mode = cut.get("mode", camera_mode)
            t_role = cut.get("target_role", "all")

            for f in (f0, (f0 + f1) // 2, f1):
                tp = target_pos_at(f, t_role)
                u = f / max(1, total_frames)
                cam_target.location = (tp.x, tp.y, tp.z + 1.15)
                cam_target.keyframe_insert(data_path="location", frame=f)
                cam.location = tp + _camera_offset_for_mode(mode, u)
                cam.keyframe_insert(data_path="location", frame=f)

        # Make cut-in boundaries snappy (CONSTANT on first frame of each cut after cut 0)
        cut_starts = {
            max(1, int(round(float(c.get("start", 0.0)) * fps)) + 1) for c in camera_cuts[1:]
        }
        for obj in (cam, cam_target):
            if obj.animation_data and obj.animation_data.action:
                for fc in obj.animation_data.action.fcurves:
                    for kp in fc.keyframe_points:
                        if int(round(kp.co.x)) - 1 in cut_starts:
                            kp.interpolation = "CONSTANT"
    else:
        default_mode = camera_mode
        if len(all_tracks) > 1 and (not camera_mode or camera_mode == "follow_dynamic"):
            default_mode = "wide_battle"

        step = max(4, fps // 3)
        sample_frames = list(range(1, total_frames + 1, step))
        if sample_frames[-1] != total_frames:
            sample_frames.append(total_frames)

        for f in sample_frames:
            tp = target_pos_at(f, "all")
            u = f / max(1, total_frames)
            cam_target.location = (tp.x, tp.y, tp.z + 1.15)
            cam_target.keyframe_insert(data_path="location", frame=f)
            cam.location = tp + _camera_offset_for_mode(default_mode, u)
            cam.keyframe_insert(data_path="location", frame=f)


def main():
    argv = sys.argv
    if "--" not in argv:
        raise RuntimeError("Expected -- --config <path> --output-dir <dir>")
    argv = argv[argv.index("--") + 1 :]
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args(argv)

    with open(args.config, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    output_dir = os.path.abspath(args.output_dir)
    os.makedirs(output_dir, exist_ok=True)

    duration_seconds = int(cfg.get("duration_seconds", 12))
    fps = int(cfg.get("fps", 24))
    total_frames = duration_seconds * fps
    width = int(cfg.get("width", 960))
    height = int(cfg.get("height", 540))
    engine = cfg.get("engine", "BLENDER_EEVEE_NEXT")

    bpy.ops.wm.read_factory_settings(use_empty=True)
    env_id = cfg.get("environment_id", "japanese_garden")
    build_environment(env_id)
    apply_lighting_mood(cfg.get("lighting_mood", "sunset_golden"), total_frames=total_frames)

    # Support both new multi-character `characters` array and legacy single character
    char_entries = cfg.get("characters")
    if not char_entries:
        char_entries = [
            {
                "character_id": cfg.get("character_id", "warrior_v1"),
                "character_blend_path": cfg["character_blend_path"],
                "role": "hero",
                "position": cfg.get("position", [0.0, -5.0, 0.0]),
                "rotation_z": cfg.get("rotation_z", 0.0),
                "actions": cfg.get("actions", []),
                "expression": cfg.get("expression", "neutral"),
                "lipsync_file": cfg.get("lipsync_file"),
                "dialogue_start_frame": cfg.get("dialogue_start_frame", 1),
            }
        ]

    role_tracks = {}
    multi = len(char_entries) > 1
    for idx, ch in enumerate(char_entries):
        prefix = f"c{idx}_" if multi else ""
        arm_obj, slash_arc = load_character_asset(ch["character_blend_path"], prefix=prefix)
        init_pos = ch.get("position", [0.0, -5.0, 0.0])
        init_yaw = float(ch.get("rotation_z", 0.0))

        if arm_obj.type == "ARMATURE" and "root" in arm_obj.pose.bones:
            apply_expression(ch.get("expression", "neutral"), prefix=prefix)
            tracks = apply_action_sequence(
                arm_obj,
                slash_arc,
                ch.get("actions", []),
                fps=fps,
                total_frames=total_frames,
                initial_pos=init_pos,
                initial_yaw=init_yaw,
            )
            apply_auto_blink(arm_obj, total_frames=total_frames, fps=fps, prefix=prefix)
            apply_head_micro_idle(arm_obj, total_frames=total_frames, fps=fps)

            ls_file = ch.get("lipsync_file")
            if ls_file and os.path.isfile(ls_file):
                with open(ls_file, "r", encoding="utf-8") as lf:
                    ls_data = json.load(lf)
                d_start = int(ch.get("dialogue_start_frame", 1))
                apply_lipsync_animation(
                    ls_data, start_frame=d_start, total_frames=total_frames, prefix=prefix
                )
        else:
            # Static or non-standard imported model: place at position/rotation_z
            arm_obj.location = Vector(init_pos)
            arm_obj.rotation_euler = (0.0, 0.0, math.radians(init_yaw))
            arm_obj.keyframe_insert(data_path="location", frame=1)
            arm_obj.keyframe_insert(data_path="rotation_euler", frame=1)
            tracks = [(1, Vector(init_pos)), (total_frames, Vector(init_pos))]

        role_key = ch.get("role") or f"char_{idx}"
        role_tracks[role_key] = tracks

    setup_camera(
        role_tracks=role_tracks,
        camera_mode=cfg.get("camera_mode", "follow_dynamic"),
        camera_cuts=cfg.get("camera_cuts") or [],
        fps=fps,
        total_frames=total_frames,
    )

    # Step 7: Procedural Anime VFX & Stylized Shader/Outline/Bloom Pass
    add_impact_spark_vfx(char_entries, fps=fps, total_frames=total_frames)
    add_atmospheric_particles(env_id, total_frames=total_frames, fps=fps)
    apply_anime_style_pass(anime_style=bool(cfg.get("anime_style", True)))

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

    bpy.ops.render.render(animation=True)


if __name__ == "__main__":
    main()
