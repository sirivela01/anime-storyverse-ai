import math
import random
import sys
from pathlib import Path

import bpy

SCRIPTS_ROOT = Path(__file__).resolve().parent.parent
if str(SCRIPTS_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_ROOT))

from materials import make_emission_material


def add_impact_spark_vfx(char_entries: list, fps: int, total_frames: int):
    """Spawn glowing impact burst rings and sparks at sword_slash / hit_react clash moments."""
    mat_spark = make_emission_material("ImpactSpark", (1.0, 0.82, 0.28, 1.0), 8.0)

    clash_frames = []
    for ch in char_entries:
        for act in ch.get("actions", []):
            atype = (act.get("type") or "").lower()
            if atype in ("sword_slash", "hit_react"):
                f0 = max(1, int(round(float(act.get("start", 0.0)) * fps)))
                f1 = min(total_frames, int(round(float(act.get("end", 2.0)) * fps)))
                f_peak = f0 + max(2, int((f1 - f0) * (0.45 if atype == "sword_slash" else 0.20)))
                clash_frames.append(f_peak)

    if not clash_frames:
        return

    # Deduplicate nearby clash frames (within 10 frames)
    clash_frames.sort()
    filtered = []
    for cf in clash_frames:
        if not filtered or cf - filtered[-1] > 10:
            filtered.append(cf)

    for idx, f_peak in enumerate(filtered):
        bpy.ops.mesh.primitive_torus_add(
            major_radius=0.55,
            minor_radius=0.04,
            major_segments=24,
            minor_segments=6,
            location=(0.0, 0.0, 1.15),
        )
        ring = bpy.context.active_object
        ring.name = f"VFX_ImpactRing_{idx}"
        ring.rotation_euler = (math.radians(75), 0, math.radians(20))
        ring.data.materials.append(mat_spark)

        ring.hide_render = True
        ring.keyframe_insert(data_path="hide_render", frame=1)
        ring.keyframe_insert(data_path="hide_render", frame=max(1, f_peak - 2))
        ring.hide_render = False
        ring.scale = (0.2, 0.2, 0.2)
        ring.keyframe_insert(data_path="hide_render", frame=f_peak)
        ring.keyframe_insert(data_path="scale", frame=f_peak)

        ring.scale = (2.1, 2.1, 2.1)
        ring.keyframe_insert(data_path="scale", frame=min(total_frames, f_peak + 6))
        ring.hide_render = True
        ring.keyframe_insert(data_path="hide_render", frame=min(total_frames, f_peak + 7))


def add_atmospheric_particles(environment_id: str, total_frames: int, fps: int):
    """Add lightweight drifting sakura petals, embers, or mist motes depending on environment."""
    eid = (environment_id or "japanese_garden").lower()
    if eid == "japanese_garden":
        mat = make_emission_material("VFX_SakuraPetal", (1.0, 0.68, 0.82, 1.0), 1.4)
        count = 18
        mode = "fall"
    elif eid == "night_battlefield":
        mat = make_emission_material("VFX_Ember", (1.0, 0.45, 0.10, 1.0), 6.0)
        count = 20
        mode = "rise"
    elif eid == "mountain_temple":
        mat = make_emission_material("VFX_MistMote", (0.72, 0.90, 1.0, 1.0), 1.8)
        count = 16
        mode = "drift"
    else:
        mat = make_emission_material("VFX_DustMote", (1.0, 0.88, 0.58, 1.0), 2.2)
        count = 14
        mode = "drift"

    rng = random.Random(42)
    for i in range(count):
        x0 = rng.uniform(-4.5, 4.5)
        y0 = rng.uniform(-4.0, 6.0)
        z0 = rng.uniform(0.3, 3.6)
        size = rng.uniform(0.025, 0.055)

        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=size, location=(x0, y0, z0))
        p = bpy.context.active_object
        p.name = f"VFX_Particle_{i}"
        p.data.materials.append(mat)

        p.keyframe_insert(data_path="location", frame=1)
        if mode == "fall":
            p.location = (x0 + rng.uniform(-0.8, 0.8), y0 + rng.uniform(-0.5, 0.5), max(0.05, z0 - 2.2))
        elif mode == "rise":
            p.location = (x0 + rng.uniform(-0.6, 0.6), y0 + rng.uniform(-0.5, 0.5), z0 + 2.4)
        else:
            p.location = (x0 + rng.uniform(-1.5, 1.5), y0 + rng.uniform(-0.8, 0.8), z0 + rng.uniform(-0.4, 0.4))
        p.keyframe_insert(data_path="location", frame=total_frames)
