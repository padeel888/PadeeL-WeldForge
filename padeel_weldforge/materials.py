# SPDX-License-Identifier: GPL-3.0-or-later
"""Owned, per-weld metal materials with Blender 2.82 and later socket support.

The original PRO WELD STUDIO shader was supplied by the user under GPL-3.0-or-later.
This module replaces shared preset materials with independently editable materials.
"""

import math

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


def _math(tree, name, operation, location, parent=None, second=None):
    node = _node(tree, "ShaderNodeMath", name, location, parent)
    node.operation = operation
    if second is not None:
        node.inputs[1].default_value = second
    return node


def _build_titanium_nodes(props, mat):
    """An oxide-inspired artistic finish, using the weld's own lateral UVs.

    This deliberately avoids a global Object-coordinate rainbow: bands follow
    a curved seam and remain stable when the weld or its source is moved. The
    heat colors are metallic base color, not emission or a temperature model.
    """
    tree = mat.node_tree
    mat["pws_material_version"] = 3
    base_color = tuple(props.weld_color)
    width = max(0.00001, float(getattr(props, "width", 0.012)))
    thickness = max(0.00001, float(getattr(props, "thickness", 0.004)))
    band_width = min(2.0, max(0.35, float(getattr(props, "titanium_band_width", 1.0))))
    variation = min(1.0, max(0.0, float(getattr(props, "titanium_variation", 0.12))))

    coordinates = _frame(tree, "01  Titanium seam coordinates", (-1450, 450), (0.18, 0.24, 0.30))
    uv = _node(tree, "ShaderNodeUVMap", "Titanium lateral UV", (0, 0), coordinates)
    uv.uv_map = "PWS_Heat"
    separate = _node(tree, "ShaderNodeSeparateXYZ", "Across titanium seam", (200, 0), coordinates)
    tree.links.new(uv.outputs["UV"], separate.inputs["Vector"])
    phase = _math(tree, "Periodic seam phase", "MULTIPLY", (200, -250), coordinates, math.tau)
    tree.links.new(separate.outputs["X"], phase.inputs[0])
    sine = _math(tree, "Periodic seam sine", "SINE", (390, -250), coordinates)
    cosine = _math(tree, "Periodic seam cosine", "COSINE", (390, -430), coordinates)
    tree.links.new(phase.outputs[0], sine.inputs[0])
    tree.links.new(phase.outputs[0], cosine.inputs[0])
    periodic = _node(tree, "ShaderNodeCombineXYZ", "Seamless titanium coordinates", (580, -250), coordinates)
    tree.links.new(cosine.outputs[0], periodic.inputs["X"])
    tree.links.new(sine.outputs[0], periodic.inputs["Y"])
    tree.links.new(separate.outputs["Y"], periodic.inputs["Z"])
    centered = _math(tree, "Distance from crown", "SUBTRACT", (390, 0), coordinates, 0.5)
    tree.links.new(separate.outputs["Y"], centered.inputs[0])
    absolute = _math(tree, "Both weld shoulders", "ABSOLUTE", (580, 0), coordinates)
    tree.links.new(centered.outputs[0], absolute.inputs[0])
    lateral = _math(tree, "Normalized shoulder distance", "MULTIPLY", (770, 0), coordinates, 2.0)
    tree.links.new(absolute.outputs[0], lateral.inputs[0])
    spread = _math(tree, "Titanium band width", "DIVIDE", (960, 0), coordinates, band_width)
    tree.links.new(lateral.outputs[0], spread.inputs[0])

    heat_frame = _frame(tree, "02  Titanium oxide colors", (-1150, -50), (0.23, 0.20, 0.34))
    scaled = _node(tree, "ShaderNodeVectorMath", "Slow variation along seam", (0, -210), heat_frame)
    scaled.operation = "MULTIPLY"
    scaled.inputs[1].default_value = (2.5, 2.5, 2.0)
    tree.links.new(periodic.outputs["Vector"], scaled.inputs[0])
    noise = _node(tree, "ShaderNodeTexNoise", "Titanium band irregularity", (210, -210), heat_frame)
    _set(noise, 1.0, "Scale")
    _set(noise, 2.0, "Detail")
    _set(noise, 0.65, "Roughness")
    tree.links.new(scaled.outputs["Vector"], noise.inputs["Vector"])
    noise_center = _math(tree, "Centered heat variation", "SUBTRACT", (420, -210), heat_frame, 0.5)
    tree.links.new(noise.outputs["Fac"], noise_center.inputs[0])
    noise_amount = _math(tree, "Titanium variation amount", "MULTIPLY", (610, -210), heat_frame, variation * 0.18)
    tree.links.new(noise_center.outputs[0], noise_amount.inputs[0])
    band = _math(tree, "Titanium heat-band position", "ADD", (820, 0), heat_frame)
    band.use_clamp = True
    tree.links.new(spread.outputs[0], band.inputs[0])
    tree.links.new(noise_amount.outputs[0], band.inputs[1])

    ramp = _node(tree, "ShaderNodeValToRGB", "Titanium gold violet cobalt cyan", (1030, 0), heat_frame)
    ramp.width = 280
    ramp.color_ramp.interpolation = "EASE"
    # A warm, quieter crown meets a narrow violet/cobalt ring, with a cyan
    # shoulder and straw-to-neutral edge. These are artistic display colors,
    # not measured spectral values or a temperature/oxide-thickness lookup.
    stops = (
        (0.00, (0.34, 0.30, 0.22, 1.0)),
        (0.18, (0.72, 0.49, 0.13, 1.0)),
        (0.34, (0.47, 0.20, 0.055, 1.0)),
        (0.46, (0.26, 0.035, 0.30, 1.0)),
        (0.60, (0.025, 0.060, 0.48, 1.0)),
        (0.75, (0.020, 0.35, 0.62, 1.0)),
        (0.88, (0.56, 0.44, 0.18, 1.0)),
        (1.00, base_color),
    )
    elements = ramp.color_ramp.elements
    elements[0].position, elements[0].color = stops[0]
    elements[1].position, elements[1].color = stops[-1]
    for position, color in stops[1:-1]:
        element = elements.new(position)
        element.color = color
    tree.links.new(band.outputs[0], ramp.inputs["Fac"])
    mix = _node(tree, "ShaderNodeMixRGB", "Titanium heat amount", (1360, 0), heat_frame)
    mix.blend_type = "MIX"
    mix.inputs["Fac"].default_value = float(props.heat_tint)
    mix.inputs["Color1"].default_value = base_color
    tree.links.new(ramp.outputs["Color"], mix.inputs["Color2"])

    finish = _frame(tree, "03  Fine brushed titanium", (-1050, -850), (0.18, 0.28, 0.27))
    grain_scale = _node(tree, "ShaderNodeVectorMath", "Directional fine grain", (0, 0), finish)
    grain_scale.operation = "MULTIPLY"
    grain_scale.inputs[1].default_value = (190.0, 190.0, 4.0)
    tree.links.new(periodic.outputs["Vector"], grain_scale.inputs[0])
    grain = _node(tree, "ShaderNodeTexNoise", "Titanium brushed grain", (210, 0), finish)
    _set(grain, 1.0, "Scale")
    _set(grain, 2.0, "Detail")
    _set(grain, 0.60, "Roughness")
    tree.links.new(grain_scale.outputs["Vector"], grain.inputs["Vector"])
    rough = _node(tree, "ShaderNodeMapRange", "Titanium roughness variation", (420, 80), finish)
    rough.clamp = True
    rough.inputs["From Min"].default_value = 0.15
    rough.inputs["From Max"].default_value = 0.85
    rough.inputs["To Min"].default_value = max(0.02, float(props.roughness) - 0.025)
    rough.inputs["To Max"].default_value = min(1.0, float(props.roughness) + 0.035)
    tree.links.new(grain.outputs["Fac"], rough.inputs["Value"])
    bump = _node(tree, "ShaderNodeBump", "Titanium microscopic brushing", (630, -140), finish)
    bump.inputs["Strength"].default_value = float(getattr(props, "bump_strength", 0.025))
    bump.inputs["Distance"].default_value = min(width, thickness) * 0.012
    tree.links.new(grain.outputs["Fac"], bump.inputs["Height"])

    bsdf = _node(tree, "ShaderNodeBsdfPrincipled", "Titanium metal", (720, 330))
    bsdf.width = 250
    _set(bsdf, float(props.metallic), "Metallic")
    _set(bsdf, float(props.roughness), "Roughness")
    _set(bsdf, 1.0, "Alpha")
    _set(bsdf, 0.42, "Specular IOR Level", "Specular")
    _set(bsdf, 0.18, "Anisotropic IOR Level", "Anisotropic")
    tree.links.new(mix.outputs["Color"], bsdf.inputs["Base Color"])
    tree.links.new(rough.outputs["Result"], bsdf.inputs["Roughness"])
    tree.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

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
        if emission_color is not None:
            emission_color.default_value = (0.0, 0.0, 0.0, 1.0)
        glow = _node(tree, "ShaderNodeEmission", "Hot titanium glow", (720, -90))
        glow.inputs["Color"].default_value = glow_color
        glow.inputs["Strength"].default_value = strength
        add = _node(tree, "ShaderNodeAddShader", "Titanium and glow", (1030, 190))
        tree.links.new(bsdf.outputs["BSDF"], add.inputs[0])
        tree.links.new(glow.outputs["Emission"], add.inputs[1])
        surface_output = add.outputs[0]
    output = _node(tree, "ShaderNodeOutputMaterial", "Titanium surface", (1330, 330))
    tree.links.new(surface_output, output.inputs["Surface"])
    tree.nodes.active = bsdf
    return mat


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

    if getattr(props, "material_preset", "STAINLESS_STEEL") == "TITANIUM_HEAT":
        return _build_titanium_nodes(props, mat)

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
