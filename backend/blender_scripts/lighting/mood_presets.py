import math
try:
    import bpy
except ImportError:
    bpy = None

LIGHTING_MOODS = [
    {
        "mood_id": "day_bright",
        "name": "Day Bright",
        "description": "Clear sky, warm sun, crisp cel shadows",
    },
    {
        "mood_id": "sunset_golden",
        "name": "Sunset Golden",
        "description": "Low amber sun, orange-indigo sky gradient, long dramatic shadows",
    },
    {
        "mood_id": "night_dramatic",
        "name": "Night Dramatic",
        "description": "Cool moonlight key, deep blue shadows, glowing lantern/ember practicals",
    },
    {
        "mood_id": "battle_storm",
        "name": "Battle Storm",
        "description": "Moody overcast sky, high-contrast rim light, lightning flash accents",
    },
]


def apply_lighting_mood(mood_id: str = "sunset_golden", total_frames: int = 288):
    """Configure World sky gradient and key/rim sun lights for the requested lighting mood."""
    mood = (mood_id or "sunset_golden").lower()

    # Remove any existing sun/point lights from env_builder so mood controls lighting cleanly
    for obj in list(bpy.data.objects):
        if obj.type == "LIGHT":
            bpy.data.objects.remove(obj, do_unlink=True)

    if mood == "day_bright":
        horizon_col = (0.72, 0.88, 1.0, 1.0)
        zenith_col = (0.18, 0.48, 0.92, 1.0)
        bg_strength = 0.65
        sun_energy = 3.2
        sun_col = (1.0, 0.97, 0.90)
        sun_rot = (math.radians(42), math.radians(15), math.radians(30))
        rim_energy = 1.1
        rim_col = (0.65, 0.85, 1.0)
    elif mood == "night_dramatic":
        horizon_col = (0.04, 0.08, 0.20, 1.0)
        zenith_col = (0.01, 0.02, 0.07, 1.0)
        bg_strength = 0.35
        sun_energy = 1.35
        sun_col = (0.52, 0.70, 1.0)
        sun_rot = (math.radians(48), math.radians(-18), math.radians(40))
        rim_energy = 1.9
        rim_col = (0.32, 0.80, 1.0)
    elif mood == "battle_storm":
        horizon_col = (0.14, 0.16, 0.24, 1.0)
        zenith_col = (0.04, 0.05, 0.10, 1.0)
        bg_strength = 0.40
        sun_energy = 1.65
        sun_col = (0.75, 0.82, 0.95)
        sun_rot = (math.radians(55), math.radians(20), math.radians(25))
        rim_energy = 2.1
        rim_col = (0.40, 0.75, 1.0)
    else:  # sunset_golden
        horizon_col = (0.95, 0.42, 0.28, 1.0)
        zenith_col = (0.12, 0.16, 0.38, 1.0)
        bg_strength = 0.45
        sun_energy = 2.6
        sun_col = (1.0, 0.92, 0.80)
        sun_rot = (math.radians(56), math.radians(15), math.radians(35))
        rim_energy = 1.15
        rim_col = (0.45, 0.72, 1.0)

    world = bpy.data.worlds.get("AnimeWorld") or bpy.data.worlds.new("AnimeWorld")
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
    ramp.color_ramp.elements[0].color = horizon_col
    ramp.color_ramp.elements[1].position = 0.45
    ramp.color_ramp.elements[1].color = zenith_col

    wlinks.new(tex_coord.outputs["Generated"], sep.inputs["Vector"])
    wlinks.new(sep.outputs["Z"], ramp.inputs["Fac"])
    wlinks.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = bg_strength
    wlinks.new(bg.outputs["Background"], wout.inputs["Surface"])

    bpy.ops.object.light_add(type="SUN", location=(5, -5, 10))
    sun = bpy.context.active_object
    sun.name = "Key_Sun"
    sun.data.energy = sun_energy
    sun.data.color = sun_col
    sun.rotation_euler = sun_rot

    bpy.ops.object.light_add(type="SUN", location=(-6, 8, 6))
    rim = bpy.context.active_object
    rim.name = "Rim_Sun"
    rim.data.energy = rim_energy
    rim.data.color = rim_col
    rim.rotation_euler = (math.radians(115), 0, math.radians(-30))

    if mood == "battle_storm" and total_frames > 30:
        # Subtle lightning flash keyframes
        for flash_f in (32, 88, 132):
            if flash_f + 3 <= total_frames:
                sun.data.energy = sun_energy
                sun.data.keyframe_insert(data_path="energy", frame=flash_f - 1)
                sun.data.energy = sun_energy * 3.2
                sun.data.keyframe_insert(data_path="energy", frame=flash_f)
                sun.data.energy = sun_energy
                sun.data.keyframe_insert(data_path="energy", frame=flash_f + 3)

    if mood == "night_dramatic":
        # Add subtle warm practical fill light in center courtyard
        bpy.ops.object.light_add(type="POINT", location=(0.0, 0.0, 2.2))
        fill = bpy.context.active_object
        fill.name = "Night_Practical_Fill"
        fill.data.energy = 80.0
        fill.data.color = (1.0, 0.68, 0.35)
