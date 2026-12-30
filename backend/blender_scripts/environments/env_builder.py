import math
import sys
from pathlib import Path

try:
    import bpy
except ImportError:
    bpy = None

SCRIPTS_ROOT = Path(__file__).resolve().parent.parent
if str(SCRIPTS_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_ROOT))

from materials import make_emission_material, make_toon_material

ENVIRONMENTS_CATALOG = [
    {
        "environment_id": "japanese_garden",
        "name": "Japanese Garden",
        "description": "Traditional Japanese shrine courtyard with red Torii gate, stone pathway, glowing lanterns, and sakura trees.",
    },
    {
        "environment_id": "palace_gate",
        "name": "Palace Gate",
        "description": "Towering ancient stone gate with wide courtyard stairs, crimson banners, pillars, and warm lanterns.",
    },
    {
        "environment_id": "mountain_temple",
        "name": "Mountain Temple",
        "description": "Elevated stone shrine platform surrounded by misty mountain silhouettes and ceremonial archways.",
    },
    {
        "environment_id": "night_battlefield",
        "name": "Night Battlefield",
        "description": "Dark rocky terrain with ruined stone pillars, glowing campfire embers, and low ground mist.",
    },
]


def _add_lantern(x: float, y: float, z: float, mat_stone, mat_glow):
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.16, depth=1.1, location=(x, y, z + 0.55))
    post = bpy.context.active_object
    post.data.materials.append(mat_stone)

    bpy.ops.mesh.primitive_cube_add(size=0.32, location=(x, y, z + 1.25))
    box = bpy.context.active_object
    box.data.materials.append(mat_glow)

    bpy.ops.mesh.primitive_cone_add(vertices=4, radius1=0.36, radius2=0.05, depth=0.28, location=(x, y, z + 1.55))
    cap = bpy.context.active_object
    cap.rotation_euler = (0, 0, math.pi / 4)
    cap.data.materials.append(mat_stone)


def build_japanese_garden():
    """Build the stylized 3D anime Japanese shrine/garden courtyard environment."""
    mat_ground = make_toon_material("Ground", (0.16, 0.22, 0.16, 1), (0.08, 0.11, 0.09, 1), 0.05)
    mat_stone = make_toon_material("Stone", (0.42, 0.43, 0.46, 1), (0.22, 0.23, 0.26, 1), 0.08)
    mat_torii = make_toon_material("ToriiRed", (0.78, 0.12, 0.10, 1), (0.40, 0.05, 0.05, 1), 0.15)
    mat_wood = make_toon_material("DarkWood", (0.18, 0.11, 0.08, 1), (0.09, 0.05, 0.04, 1), 0.05)
    mat_sakura = make_toon_material("Sakura", (0.98, 0.62, 0.76, 1), (0.75, 0.35, 0.52, 1), 0.25)
    mat_lantern = make_emission_material("LanternGlow", (1.0, 0.72, 0.28, 1), 4.5)
    mat_target = make_toon_material("TargetWood", (0.52, 0.34, 0.18, 1), (0.28, 0.16, 0.08, 1), 0.1)

    bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, 0))
    bpy.context.active_object.data.materials.append(mat_ground)

    for i in range(-8, 15):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, i * 1.1, 0.02))
        tile = bpy.context.active_object
        tile.scale = (2.4, 0.95, 0.04)
        tile.data.materials.append(mat_stone)

    for sx in (-1.7, 1.7):
        bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.16, depth=4.2, location=(sx, -2.0, 2.1))
        bpy.context.active_object.data.materials.append(mat_torii)
        bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.22, depth=0.45, location=(sx, -2.0, 0.22))
        bpy.context.active_object.data.materials.append(mat_stone)

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, -2.0, 4.2))
    tb = bpy.context.active_object
    tb.scale = (4.8, 0.42, 0.28)
    tb.data.materials.append(mat_torii)

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, -2.0, 3.45))
    mb = bpy.context.active_object
    mb.scale = (4.0, 0.22, 0.20)
    mb.data.materials.append(mat_torii)

    for ly in (-4.5, 1.0, 5.5, 10.0):
        for sx in (-3.4, 3.4):
            _add_lantern(sx, ly, 0.0, mat_stone, mat_lantern)

    for idx, (tx, ty) in enumerate([(-5.4, -1.0), (5.6, 2.5), (-5.6, 6.5), (5.4, 8.5)]):
        bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.24, depth=3.2, location=(tx, ty, 1.6))
        bpy.context.active_object.data.materials.append(mat_wood)
        for cx, cy, cz, cr in [(0, 0, 3.6, 1.7), (-0.8, 0.4, 3.2, 1.2), (0.9, -0.3, 3.3, 1.3)]:
            bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=cr, location=(tx + cx, ty + cy, cz))
            bpy.context.active_object.data.materials.append(mat_sakura)

    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.20, depth=1.55, location=(-0.65, 8.6, 0.775))
    bpy.context.active_object.data.materials.append(mat_target)


def build_palace_gate():
    """Towering ancient stone gate, wide courtyard stairs, banners/pillars, warm lanterns."""
    mat_floor = make_toon_material("PalaceFloor", (0.28, 0.27, 0.30, 1), (0.14, 0.13, 0.16, 1), 0.06)
    mat_stone = make_toon_material("PalaceStone", (0.45, 0.42, 0.40, 1), (0.22, 0.20, 0.22, 1), 0.10)
    mat_banner = make_toon_material("PalaceBanner", (0.76, 0.10, 0.16, 1), (0.38, 0.04, 0.08, 1), 0.20)
    mat_gold = make_toon_material("PalaceGold", (0.90, 0.72, 0.24, 1), (0.48, 0.36, 0.10, 1), 0.25)
    mat_glow = make_emission_material("PalaceLantern", (1.0, 0.68, 0.25, 1), 5.0)

    bpy.ops.mesh.primitive_plane_add(size=90, location=(0, 0, 0))
    bpy.context.active_object.data.materials.append(mat_floor)

    # Wide Courtyard Stairs in background (+Y)
    for step in range(5):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 5.5 + step * 1.1, 0.18 * (step + 1)))
        st = bpy.context.active_object
        st.scale = (10.0, 1.15, 0.36)
        st.data.materials.append(mat_stone)

    # Towering Gate Columns & Arch
    for sx in (-3.2, 3.2):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, 4.5, 3.2))
        col = bpy.context.active_object
        col.scale = (1.1, 1.1, 6.4)
        col.data.materials.append(mat_stone)

        # Crimson Banner hanging on gate pillar
        bpy.ops.mesh.primitive_plane_add(size=1.0, location=(sx, 3.88, 3.4))
        ban = bpy.context.active_object
        ban.rotation_euler = (math.radians(90), 0, 0)
        ban.scale = (0.75, 2.8, 1.0)
        ban.data.materials.append(mat_banner)

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 4.5, 6.4))
    lintel = bpy.context.active_object
    lintel.scale = (9.5, 1.4, 0.85)
    lintel.data.materials.append(mat_stone)

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 4.5, 7.1))
    crest = bpy.context.active_object
    crest.scale = (2.4, 0.8, 0.6)
    crest.data.materials.append(mat_gold)

    # Flanking Courtyard Pillars + Lanterns
    for py in (-4.0, -0.5, 3.0):
        for sx in (-4.5, 4.5):
            bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.35, depth=3.8, location=(sx, py, 1.9))
            bpy.context.active_object.data.materials.append(mat_stone)
            _add_lantern(sx * 0.72, py, 0.0, mat_stone, mat_glow)


def build_mountain_temple():
    """Elevated stone shrine platform, surrounding misty mountain silhouettes, ceremonial archways."""
    mat_plat = make_toon_material("TempleStone", (0.38, 0.40, 0.45, 1), (0.18, 0.20, 0.26, 1), 0.10)
    mat_mtn = make_toon_material("MountainSilhouette", (0.12, 0.15, 0.24, 1), (0.05, 0.07, 0.14, 1), 0.08)
    mat_arch = make_toon_material("TempleArch", (0.68, 0.18, 0.16, 1), (0.34, 0.08, 0.08, 1), 0.18)
    mat_glow = make_emission_material("TempleOrb", (0.45, 0.85, 1.0, 1), 4.2)

    bpy.ops.mesh.primitive_plane_add(size=120, location=(0, 0, -2.5))
    bpy.context.active_object.data.materials.append(mat_mtn)

    # Elevated Shrine Platform
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=7.5, depth=0.6, location=(0, 0, -0.3))
    bpy.context.active_object.data.materials.append(mat_plat)

    # Ceremonial Archways
    for ay in (-3.2, 3.2):
        for sx in (-2.4, 2.4):
            bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.18, depth=3.8, location=(sx, ay, 1.9))
            bpy.context.active_object.data.materials.append(mat_arch)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, ay, 3.85))
        beam = bpy.context.active_object
        beam.scale = (5.8, 0.35, 0.28)
        beam.data.materials.append(mat_arch)

    # Glowing Spirit Orbs on Stone Pedestals
    for sx, sy in [(-4.2, -2.0), (4.2, -2.0), (-4.2, 2.0), (4.2, 2.0)]:
        bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.25, depth=1.0, location=(sx, sy, 0.5))
        bpy.context.active_object.data.materials.append(mat_plat)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.22, location=(sx, sy, 1.25))
        bpy.context.active_object.data.materials.append(mat_glow)

    # Distant Mountain Silhouettes
    mtns = [
        (-18, 22, 9.0, 12.0),
        (0, 28, 12.0, 15.0),
        (20, 24, 10.0, 13.0),
        (-22, -16, 8.0, 11.0),
        (24, -14, 9.0, 12.0),
    ]
    for mx, my, rad, h in mtns:
        bpy.ops.mesh.primitive_cone_add(vertices=7, radius1=rad, radius2=0.8, depth=h, location=(mx, my, h * 0.5 - 2.5))
        bpy.context.active_object.data.materials.append(mat_mtn)


def build_night_battlefield():
    """Dark rocky terrain, dramatic ruined pillars, distant campfire/ember glow."""
    mat_rock = make_toon_material("DarkRock", (0.12, 0.13, 0.16, 1), (0.04, 0.05, 0.07, 1), 0.12)
    mat_ruin = make_toon_material("RuinStone", (0.24, 0.25, 0.30, 1), (0.10, 0.11, 0.15, 1), 0.16)
    mat_ember = make_emission_material("EmberGlow", (1.0, 0.38, 0.08, 1), 6.0)

    bpy.ops.mesh.primitive_plane_add(size=100, location=(0, 0, 0))
    bpy.context.active_object.data.materials.append(mat_rock)

    # Ruined Broken Pillars framing the arena
    ruins = [
        (-4.0, 2.5, 3.2, 0.08),
        (4.2, 2.8, 2.4, -0.12),
        (-3.6, -2.8, 2.8, -0.06),
        (3.8, -3.0, 3.6, 0.05),
        (-1.2, 5.8, 1.9, 0.18),
        (1.6, 6.2, 2.6, -0.10),
    ]
    for rx, ry, rh, tilt in ruins:
        bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.38, depth=rh, location=(rx, ry, rh * 0.5))
        pil = bpy.context.active_object
        pil.rotation_euler = (tilt, tilt * 0.5, 0)
        pil.data.materials.append(mat_ruin)

    # Scattered Boulders
    for bx, by, br in [(-2.8, 0.8, 0.45), (2.9, -0.6, 0.52), (0.2, 4.8, 0.65), (-4.8, 0.0, 0.70)]:
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=br, location=(bx, by, br * 0.45))
        bpy.context.active_object.data.materials.append(mat_rock)

    # Glowing Campfire / Brazier Embers in background
    for fx, fy in [(-2.5, 4.2), (2.6, 4.5)]:
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.28, location=(fx, fy, 0.15))
        bpy.context.active_object.data.materials.append(mat_ember)
        bpy.ops.object.light_add(type="POINT", location=(fx, fy, 0.55))
        pt = bpy.context.active_object
        pt.data.energy = 60.0
        pt.data.color = (1.0, 0.42, 0.12)


def list_environments() -> list:
    return ENVIRONMENTS_CATALOG


def build_environment(environment_id: str = "japanese_garden"):
    eid = (environment_id or "japanese_garden").lower()
    if eid == "japanese_garden":
        build_japanese_garden()
    elif eid == "palace_gate":
        build_palace_gate()
    elif eid == "mountain_temple":
        build_mountain_temple()
    elif eid == "night_battlefield":
        build_night_battlefield()
    else:
        raise ValueError(f"Unknown environment_id: {environment_id}")
