# SPDX-License-Identifier: GPL-3.0-or-later
"""Owned, per-weld metal materials with Blender 2.82 and later socket support.

The original PRO WELD STUDIO shader was supplied by the user under GPL-3.0-or-later.
This module replaces shared preset materials with independently editable materials.
"""

import bpy


MATERIAL_TAG = "pws_material"


def _socket(node, *names):
    for name in names:
        socket = node.inputs.get(name)
        if socket is not None:
            return socket
    return None


def _set(node, value, *names):
    socket = _socket(node, *names)
    if socket is not None:
        socket.default_value = value
    return socket


def _node(tree, kind, name, location, parent=None):
    node = tree.nodes.new(kind)
    node.name = name
    node.label = name
    if parent is not None:
        node.parent = parent
    node.location = location
    return node


def _frame(tree, name, location, color):
    node = _node(tree, "NodeFrame", name, location)
    node.use_custom_color = True
    node.color = color
    node.label_size = 22
    return node


def build_weld_material(props, material=None, name="ProWeld_Material"):
    """Build a material, copying an owned material if another object uses it.

    A material without our ownership tag is never edited, even when supplied by
    a caller. The return value must be assigned to the destination weld by the
    caller; that is also how shared materials become independent safely.
    """
    if material is None or not material.get(MATERIAL_TAG, False):
        mat = bpy.data.materials.new(name=name)
    elif material.users > 1:
        mat = material.copy()
        mat.name = name
    else:
        mat = material

    mat[MATERIAL_TAG] = True
    mat["pws_material_version"] = 2
    mat["pws_material_preset"] = getattr(props, "material_preset", "STAINLESS_STEEL")
    mat.use_nodes = True
    base_color = tuple(props.weld_color)
    mat.diffuse_color = base_color
    mat.metallic = float(props.metallic)
    mat.roughness = float(props.roughness)

    tree = mat.node_tree
    tree.nodes.clear()

    coordinates = _frame(tree, "01  Coordinates", (-1300, 300), (0.20, 0.25, 0.29))
    tex = _node(tree, "ShaderNodeTexCoord", "Weld coordinates", (0, 0), coordinates)
    heat_uv = _node(tree, "ShaderNodeUVMap", "Lateral heat coordinates", (0, -270), coordinates)
    heat_uv.uv_map = "PWS_Heat"
    separate = _node(tree, "ShaderNodeSeparateXYZ", "Across the seam", (210, -200), coordinates)
    tree.links.new(heat_uv.outputs["UV"], separate.inputs["Vector"])

    heat_frame = _frame(tree, "02  Heat tint", (-750, 400), (0.31, 0.24, 0.18))
    ramp = _node(tree, "ShaderNodeValToRGB", "Steel / gold / violet / blue", (0, 0), heat_frame)
    ramp.width = 260
    ramp.color_ramp.interpolation = "EASE"
    # V measures lateral position across the weld: neutral metal at the crown,
    # straw and violet shoulders, blue at the outer edges.
    stops = (
        (0.00, (0.12, 0.20, 0.35, 1.0)),
        (0.16, (0.30, 0.17, 0.34, 1.0)),
        (0.32, (0.58, 0.40, 0.19, 1.0)),
        (0.50, (0.64, 0.66, 0.68, 1.0)),
        (0.68, (0.58, 0.40, 0.19, 1.0)),
        (0.84, (0.30, 0.17, 0.34, 1.0)),
        (1.00, (0.12, 0.20, 0.35, 1.0)),
    )
    elements = ramp.color_ramp.elements
    elements[0].position, elements[0].color = stops[0]
    elements[1].position, elements[1].color = stops[-1]
    for position, color in stops[1:-1]:
        element = elements.new(position)
        element.color = color
    mix = _node(tree, "ShaderNodeMixRGB", "Heat amount", (320, 0), heat_frame)
    mix.blend_type = "MIX"
    mix.inputs["Fac"].default_value = float(props.heat_tint)
    mix.inputs["Color1"].default_value = base_color
    tree.links.new(separate.outputs["Y"], ramp.inputs["Fac"])
    tree.links.new(ramp.outputs["Color"], mix.inputs["Color2"])

    finish_frame = _frame(tree, "03  Fine metal finish", (-900, -220), (0.23, 0.28, 0.22))
    noise = _node(tree, "ShaderNodeTexNoise", "Fine grain", (0, 0), finish_frame)
    width = max(0.00001, float(getattr(props, "width", 0.012)))
    thickness = max(0.00001, float(getattr(props, "thickness", 0.004)))
    # Keep grain proportional to the weld instead of using a fixed world scale.
    _set(noise, min(100000.0, 7.5 / width), "Scale")
    _set(noise, 2.5, "Detail")
    _set(noise, 0.62, "Roughness")
    _set(noise, 0.10, "Distortion")
    tree.links.new(tex.outputs["Object"], noise.inputs["Vector"])

    rough = _node(tree, "ShaderNodeMapRange", "Subtle roughness variation", (220, 80), finish_frame)
    rough.clamp = True
    rough.inputs["From Min"].default_value = 0.18
    rough.inputs["From Max"].default_value = 0.82
    rough.inputs["To Min"].default_value = max(0.02, float(props.roughness) - 0.055)
    rough.inputs["To Max"].default_value = min(1.0, float(props.roughness) + 0.065)
    tree.links.new(noise.outputs["Fac"], rough.inputs["Value"])

    bump = _node(tree, "ShaderNodeBump", "Microscopic surface relief", (440, -140), finish_frame)
    bump.inputs["Strength"].default_value = float(getattr(props, "bump_strength", 0.18))
    bump.inputs["Distance"].default_value = min(width, thickness) * 0.035
    tree.links.new(noise.outputs["Fac"], bump.inputs["Height"])

    bsdf = _node(tree, "ShaderNodeBsdfPrincipled", "Weld metal", (80, 300))
    bsdf.width = 250
    _set(bsdf, float(props.metallic), "Metallic")
    _set(bsdf, float(props.roughness), "Roughness")
    _set(bsdf, 1.0, "Alpha")
    _set(bsdf, 0.42, "Specular IOR Level", "Specular")
    tree.links.new(mix.outputs["Color"], bsdf.inputs["Base Color"])
    tree.links.new(rough.outputs["Result"], bsdf.inputs["Roughness"])
    tree.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    # Blender 4.0 renamed Emission; 2.82 has the color but no strength input.
    emission_color = _socket(bsdf, "Emission Color", "Emission")
    emission_strength = _socket(bsdf, "Emission Strength")
    enabled = bool(getattr(props, "use_emission", False))
    glow_color = tuple(getattr(props, "emission_color", (1.0, 0.22, 0.03, 1.0)))
    strength = max(0.0, float(getattr(props, "emission_strength", 1.5))) if enabled else 0.0
    surface_output = bsdf.outputs["BSDF"]
    if emission_strength is not None:
        if emission_color is not None:
            emission_color.default_value = glow_color
        emission_strength.default_value = strength
    else:
        # An explicit emission node keeps Glow off truly black and preserves
        # strength > 1 on old Principled versions. Merely assigning the color
        # socket would leave an orange emission even when the checkbox is off.
        if emission_color is not None:
            emission_color.default_value = (0.0, 0.0, 0.0, 1.0)
        glow = _node(tree, "ShaderNodeEmission", "Hot metal glow", (80, -160))
        glow.inputs["Color"].default_value = glow_color
        glow.inputs["Strength"].default_value = strength
        add = _node(tree, "ShaderNodeAddShader", "Metal and glow", (440, 180))
        tree.links.new(bsdf.outputs["BSDF"], add.inputs[0])
        tree.links.new(glow.outputs["Emission"], add.inputs[1])
        surface_output = add.outputs[0]

    output = _node(tree, "ShaderNodeOutputMaterial", "Weld surface", (700, 300))
    tree.links.new(surface_output, output.inputs["Surface"])
    tree.nodes.active = bsdf
    return mat
