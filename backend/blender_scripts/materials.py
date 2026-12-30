try:
    import bpy
except ImportError:
    bpy = None


def hex_to_rgba(hex_str: str, alpha: float = 1.0):
    """Convert '#rrggbb' hex color to linear-ish Blender RGBA tuple."""
    h = hex_str.lstrip("#")
    if len(h) != 6:
        return (0.5, 0.5, 0.5, alpha)
    r = int(h[0:2], 16) / 255.0
    g = int(h[2:4], 16) / 255.0
    b = int(h[4:6], 16) / 255.0
    # Convert sRGB to linear for Blender shader inputs
    def to_lin(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return (to_lin(r), to_lin(g), to_lin(b), alpha)


def darken_rgba(rgba, factor: float = 0.48):
    return (rgba[0] * factor, rgba[1] * factor, rgba[2] * factor, rgba[3])


def make_toon_material(name: str, base_color, shadow_color=None, rim_strength: float = 0.15):
    """Create a 2-tone anime cel-shaded material using ShaderToRGB + Constant ColorRamp."""
    if shadow_color is None:
        shadow_color = darken_rgba(base_color, 0.48)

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


def make_emission_material(name: str, color, strength: float = 4.0):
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


def add_anime_outline(obj, outline_mat, thickness: float = 0.006):
    obj.data.materials.append(outline_mat)
    mod = obj.modifiers.new(name="AnimeOutline", type="SOLIDIFY")
    mod.thickness = thickness
    mod.offset = 1.0
    mod.use_flip_normals = True
    mod.use_rim = False
    mod.material_offset = len(obj.data.materials) - 1
