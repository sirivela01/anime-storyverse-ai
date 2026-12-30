import bpy


def enable_anime_compositor_bloom():
    """Enable Blender 4.2 compositor Fog Glow so emissive blades, sparks, and lanterns glow."""
    scene = bpy.context.scene
    scene.use_nodes = True
    tree = scene.node_tree
    nodes = tree.nodes
    links = tree.links
    nodes.clear()

    rl = nodes.new("CompositorNodeRLayers")
    rl.location = (-300, 0)

    glare = nodes.new("CompositorNodeGlare")
    glare.location = (0, 0)
    glare.glare_type = "FOG_GLOW"
    glare.quality = "MEDIUM"
    glare.threshold = 1.05
    glare.size = 7
    glare.mix = 0.0

    comp = nodes.new("CompositorNodeComposite")
    comp.location = (300, 0)

    links.new(rl.outputs["Image"], glare.inputs["Image"])
    links.new(glare.outputs["Image"], comp.inputs["Image"])


def apply_anime_style_pass(anime_style: bool = True):
    """Toggle ink outlines and boost anime rim lighting on toon materials."""
    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        for mod in obj.modifiers:
            if mod.type == "SOLIDIFY" and "Outline" in mod.name:
                mod.show_render = bool(anime_style)
                mod.show_viewport = bool(anime_style)

    if anime_style:
        # Ensure strong Fresnel rim light on character materials
        for mat in bpy.data.materials:
            if not mat.use_nodes:
                continue
            for node in mat.node_tree.nodes:
                if node.type == "VALTORGB" and node.location.y < -100:
                    # Boost rim highlight element for dramatic separation
                    elems = node.color_ramp.elements
                    if len(elems) >= 2:
                        c = elems[1].color
                        elems[1].color = (min(0.45, c[0] * 1.4), min(0.45, c[1] * 1.4), min(0.45, c[2] * 1.4), 1.0)
        enable_anime_compositor_bloom()
