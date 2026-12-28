# SPDX-License-Identifier: GPL-3.0-or-later
"""Transactional high-to-low Cycles baking and portable game-asset export.

Only evaluated copies are processed. The user's meshes, UVs, material graphs,
selection, render engine and bake settings are restored even after a failure.
Each successful job writes a fresh folder; existing exports are never replaced.
"""

from array import array
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import tempfile
import zlib

import bpy
from bpy.props import StringProperty
from bpy.types import Operator
from mathutils import Matrix, Vector

from . import runtime
from .compat import mesh_corner_normal
from .constants import VERSION

_BUSY = False
MAPS = (("COLOR", "BaseColor"), ("NORMAL", "Normal"), ("ROUGHNESS", "Roughness"), ("METALNESS", "Metalness"))


def is_active():
    return _BUSY


def _safe_name(name):
    name = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(name)).strip("._-")[:80]
    return name or "WeldForge_Asset"


def _select(context, objects, active):
    for obj in context.view_layer.objects:
        if obj.select_get():
            obj.select_set(False)
    for obj in objects:
        obj.hide_set(False)
        obj.hide_viewport = False
        obj.hide_render = False
        obj.select_set(True)
    context.view_layer.objects.active = active


def collect_bake_sources(context, target=None):
    """Selected welds plus their mesh sources/heat zones, or selected source meshes."""
    from .heat_zone import heat_zone_objects
    result = []
    seen = set()

    def add(obj):
        if not runtime.object_exists(obj) or obj == target or obj.type != "MESH":
            return
        if obj.get("pws_bake_target") or obj.get("pws_baked_asset"):
            return
        key = obj.as_pointer()
        if key not in seen:
            seen.add(key)
            result.append(obj)

    selected = list(context.selected_objects)
    for obj in selected:
        add(obj)
        if obj.get("pws_is_weld"):
            add(obj.pws_source_a)
            add(obj.pws_source_b)
        for helper in heat_zone_objects(obj):
            add(helper)
    source_set = {obj.as_pointer() for obj in result if not obj.get("pws_is_weld") and not obj.get("pws_is_heat_zone")}
    for obj in context.scene.objects:
        if not obj.get("pws_is_weld"):
            continue
        if any(source is not None and source.as_pointer() in source_set for source in (obj.pws_source_a, obj.pws_source_b)):
            add(obj)
            for helper in heat_zone_objects(obj):
                add(helper)
    if not result:
        raise ValueError("Select the detailed welds or their source meshes before baking.")
    return result


def _evaluated_copy(context, source, name, collection):
    depsgraph = context.evaluated_depsgraph_get()
    evaluated = source.evaluated_get(depsgraph)
    mesh = bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=True, depsgraph=depsgraph)
    if mesh is None or not mesh.polygons:
        if mesh is not None:
            bpy.data.meshes.remove(mesh)
        raise ValueError("Mesh has no faces: " + source.name)
    # Evaluated modifiers can create material slots; preserve their indices.
    for index, slot in enumerate(source.material_slots):
        if slot.link == "OBJECT" and index < len(mesh.materials):
            mesh.materials[index] = slot.material
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    obj.matrix_world = source.matrix_world.copy()
    obj.color = source.color
    obj.pass_index = source.pass_index
    return obj


def _delete_object(obj):
    if not runtime.object_exists(obj):
        return
    mesh = obj.data
    bpy.data.objects.remove(obj, do_unlink=True)
    if mesh is not None and mesh.users == 0:
        bpy.data.meshes.remove(mesh)


def _rna_snapshot(value):
    values = {}
    for prop in value.bl_rna.properties:
        if prop.identifier == "rna_type" or prop.is_readonly or prop.type == "COLLECTION":
            continue
        try:
            current = getattr(value, prop.identifier)
            values[prop.identifier] = tuple(current) if getattr(prop, "is_array", False) else current
        except (AttributeError, TypeError, RuntimeError):
            pass
    return values


def _rna_restore(value, saved):
    for key, item in saved.items():
        try:
            setattr(value, key, item)
        except (AttributeError, TypeError, ValueError, RuntimeError):
            pass


def _ensure_uv(context, obj, generate):
    uv = obj.data.uv_layers.active
    if uv is None:
        if not generate:
            raise ValueError("The low-detail target needs a UV map. Enable Generate UV if Missing or unwrap it first.")
        _select(context, [obj], obj)
        bpy.ops.object.mode_set(mode="EDIT")
        try:
            bpy.ops.mesh.select_all(action="SELECT")
            # Smart Project works in a background Object context on 2.82+.
            angle = bpy.ops.uv.smart_project.get_rna_type().properties["angle_limit"]
            radians = getattr(angle, "subtype", "") == "ANGLE" or angle.hard_max < 10.0
            bpy.ops.uv.smart_project(angle_limit=math.radians(66.0) if radians else 66.0, island_margin=0.02)
        finally:
            bpy.ops.object.mode_set(mode="OBJECT")
        uv = obj.data.uv_layers.active
    if uv is None or len(uv.data) != len(obj.data.loops):
        raise ValueError("Unable to create a complete UV map on the output mesh.")
    coords = [tuple(item.uv) for item in uv.data]
    if not coords or any(not math.isfinite(v) for pair in coords for v in pair):
        raise ValueError("The target UV map contains invalid coordinates.")
    if any(v < -1e-6 or v > 1.000001 for pair in coords for v in pair):
        raise ValueError("Use a UV map inside the 0–1 tile for this game-texture bake.")
    area = 0.0
    obj.data.calc_loop_triangles()
    for tri in obj.data.loop_triangles:
        a, b, c = [Vector(coords[i]) for i in tri.loops]
        area += abs((b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x)) * 0.5
    if area < 1e-8:
        raise ValueError("The target UV map has no usable area; unwrap the target first.")
    # Roblox expects one UV set. Keep the active layout on the output copy.
    chosen_name = uv.name
    for layer in list(obj.data.uv_layers):
        if layer.name != chosen_name:
            obj.data.uv_layers.remove(layer)
    obj.data.uv_layers.active_index = 0
    obj.data.uv_layers[0].name = "UVMap"


def _socket_value(socket):
    value = socket.default_value
    try:
        return tuple(value)
    except TypeError:
        return (float(value), float(value), float(value), 1.0)


def _channel_tree(tree, channel, groups, seen=None):
    """Replace BSDF leaves; preserve shader mixing and transparent feather masks."""
    seen = set() if seen is None else seen
    if tree.as_pointer() in seen:
        return
    seen.add(tree.as_pointer())
    replacements = []
    for node in list(tree.nodes):
        if node.type == "GROUP" and node.node_tree is not None:
            original = node.node_tree
            copied = original.copy()
            copied.name = "WF_Bake_" + original.name
            groups.append(copied)
            node.node_tree = copied
            _channel_tree(copied, channel, groups, seen)
        elif node.type in {"BSDF_PRINCIPLED", "BSDF_DIFFUSE", "BSDF_GLOSSY", "BSDF_ANISOTROPIC"}:
            if channel == "COLOR":
                source = node.inputs.get("Base Color") or node.inputs.get("Color")
                constant = (0.8, 0.8, 0.8, 1.0)
            elif channel == "ROUGHNESS":
                source = node.inputs.get("Roughness")
                constant = (0.5, 0.5, 0.5, 1.0)
            else:
                source = node.inputs.get("Metallic")
                level = 1.0 if node.type in {"BSDF_GLOSSY", "BSDF_ANISOTROPIC"} else 0.0
                constant = (level, level, level, 1.0)
            emission = tree.nodes.new("ShaderNodeEmission")
            emission.name = "WF Bake " + channel + " " + node.name
            emission.inputs["Strength"].default_value = 1.0
            if source is not None and source.is_linked:
                tree.links.new(source.links[0].from_socket, emission.inputs["Color"])
            else:
                emission.inputs["Color"].default_value = _socket_value(source) if source is not None else constant
            for link in list(node.outputs[0].links):
                tree.links.new(emission.outputs[0], link.to_socket)
            replacements.append(node)
        elif node.type == "EMISSION":
            # These four maps intentionally exclude hot-metal self illumination.
            for socket in (node.inputs.get("Color"), node.inputs.get("Strength")):
                if socket is not None:
                    for link in list(socket.links):
                        tree.links.remove(link)
            node.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
            node.inputs["Strength"].default_value = 0.0
        elif node.type.startswith("BSDF_") and node.type not in {"BSDF_TRANSPARENT"}:
            if any(output.is_linked for output in node.outputs):
                raise ValueError("Game baking supports Principled, Diffuse and Glossy surface materials; unsupported node: " + node.name)
    for node in replacements:
        tree.nodes.remove(node)


def _material_for_channel(original, channel, owned_materials, owned_groups):
    if original is None:
        material = bpy.data.materials.new("WF_Bake_Default")
        material.use_nodes = True
    else:
        material = original.copy()
        material.name = "WF_Bake_" + original.name
        if not material.use_nodes:
            material.use_nodes = True
            bsdf = material.node_tree.nodes.get("Principled BSDF")
            if bsdf:
                bsdf.inputs["Base Color"].default_value = tuple(original.diffuse_color)
                bsdf.inputs["Metallic"].default_value = original.metallic
                bsdf.inputs["Roughness"].default_value = original.roughness
    owned_materials.append(material)
    if channel != "NORMAL":
        _channel_tree(material.node_tree, channel, owned_groups)
    return material


def _heat_field_material(original, channel, owned_materials):
    """Bake an opaque heat field; transparent EMIT bake cannot see the source.

    The mask and unpremultiplied value are baked separately and composited with
    the source in linear space. This keeps the source visible through feathered
    edges and partial strength instead of introducing a black rectangle.
    """
    if original is None or not original.use_nodes:
        raise ValueError("A Heat Zone material is missing. Refresh its weld before baking.")
    material = original.copy()
    material.name = "WF_Bake_Heat_" + channel
    owned_materials.append(material)
    tree = material.node_tree
    if channel == "MASK":
        mask = tree.nodes.get("Heat Zone strength")
        if mask is None:
            raise ValueError("Heat Zone mask is missing. Refresh its weld before baking.")
        source, constant = mask.outputs[0], None
    else:
        metal = tree.nodes.get("Heat Zone metal")
        if metal is None:
            raise ValueError("Heat Zone surface is missing. Refresh its weld before baking.")
        socket = metal.inputs[{"COLOR": "Base Color", "ROUGHNESS": "Roughness", "METALNESS": "Metallic"}[channel]]
        source = socket.links[0].from_socket if socket.is_linked else None
        constant = _socket_value(socket)
    emission = tree.nodes.new("ShaderNodeEmission")
    emission.name = "WF Opaque Heat Field"
    emission.inputs["Strength"].default_value = 1.0
    if source is not None:
        tree.links.new(source, emission.inputs["Color"])
    else:
        emission.inputs["Color"].default_value = constant
    outputs = [node for node in tree.nodes if node.type == "OUTPUT_MATERIAL"]
    if not outputs:
        outputs = [tree.nodes.new("ShaderNodeOutputMaterial")]
    for output in outputs:
        tree.links.new(emission.outputs[0], output.inputs["Surface"])
    return material


def _black_bake_material(owned_materials):
    material = bpy.data.materials.new("WF_Bake_Heat_Occluder")
    owned_materials.append(material)
    material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()
    output = tree.nodes.new("ShaderNodeOutputMaterial")
    emission = tree.nodes.new("ShaderNodeEmission")
    emission.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
    emission.inputs["Strength"].default_value = 1.0
    tree.links.new(emission.outputs[0], output.inputs["Surface"])
    return material


def _pixel_buffer(image):
    """Read RNA once into packed float32 storage, including legacy API fallback."""
    pixels = image.pixels
    getter = getattr(pixels, "foreach_get", None)
    if getter is None:
        return array("f", pixels[:])
    result = array("f", [0.0]) * (image.size[0] * image.size[1] * 4)
    getter(result)
    return result


def _composite_heat(base, heat, mask):
    """Composite linear float32 buffers with one RNA read/write per image.

    Image.pixels scanline access can copy a complete image for each slice.
    Packed buffers keep this operation linear in pixel count at 1K through 4K.
    """
    width, height = base.size
    if tuple(heat.size) != (width, height) or tuple(mask.size) != (width, height):
        raise ValueError("Heat bake image dimensions do not match.")
    values, overlay, alpha = (_pixel_buffer(image) for image in (base, heat, mask))
    for index in range(0, len(values), 4):
        strength = max(0.0, min(1.0, alpha[index]))
        if strength != 0.0:
            for component in range(3):
                offset = index + component
                values[offset] = values[offset] * (1.0 - strength) + overlay[offset] * strength
        values[index + 3] = 1.0
    setter = getattr(base.pixels, "foreach_set", None)
    if setter is None:
        base.pixels[:] = values
    else:
        setter(values)
    base.update()


def _build_result_material(name, images):
    material = bpy.data.materials.new(name + " • Baked PBR")
    material.use_nodes = True
    material["pws_baked_material"] = True
    tree = material.node_tree
    tree.nodes.clear()
    output = tree.nodes.new("ShaderNodeOutputMaterial")
    output.location = (650, 100)
    bsdf = tree.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (330, 100)
    tree.links.new(bsdf.outputs[0], output.inputs["Surface"])
    sockets = {"COLOR": "Base Color", "ROUGHNESS": "Roughness", "METALNESS": "Metallic"}
    for i, (channel, label) in enumerate(MAPS):
        texture = tree.nodes.new("ShaderNodeTexImage")
        texture.name = label
        texture.label = label
        texture.image = images[channel]
        texture.location = (-400, 400 - i * 240)
        if channel == "NORMAL":
            normal = tree.nodes.new("ShaderNodeNormalMap")
            normal.space = "TANGENT"
            normal.uv_map = "UVMap"
            normal.location = (40, 0)
            tree.links.new(texture.outputs["Color"], normal.inputs["Color"])
            tree.links.new(normal.outputs["Normal"], bsdf.inputs["Normal"])
        else:
            tree.links.new(texture.outputs["Color"], bsdf.inputs[sockets[channel]])
    return material


def _save_png(image, filepath, color=False):
    """Stream linear Cycles buffers to explicit 8-bit RGB PNG with stdlib only.

    Only color gets the sRGB transfer. Data maps remain linear, including on
    legacy Blender versions whose Image.save applies a different conversion.
    """
    width, height = image.size
    buffer = _pixel_buffer(image)

    def chunk(handle, kind, payload):
        handle.write(struct.pack(">I", len(payload)))
        handle.write(kind)
        handle.write(payload)
        handle.write(struct.pack(">I", zlib.crc32(kind + payload) & 0xffffffff))

    with open(str(filepath), "xb") as handle:
        handle.write(b"\x89PNG\r\n\x1a\n")
        chunk(handle, b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        if color:
            chunk(handle, b"sRGB", b"\x00")
        compressor = zlib.compressobj(6)
        for row in range(height - 1, -1, -1):
            pixels = buffer[row * width * 4:(row + 1) * width * 4]
            output = bytearray(1 + width * 3)
            destination = 1
            for index in range(0, len(pixels), 4):
                for component in pixels[index:index + 3]:
                    if not math.isfinite(component):
                        raise ValueError("Cycles produced a non-finite texture value.")
                    value = max(0.0, min(1.0, component))
                    if color:
                        value = value * 12.92 if value <= 0.0031308 else 1.055 * value ** (1.0 / 2.4) - 0.055
                    output[destination] = max(0, min(255, int(value * 255.0 + 0.5)))
                    destination += 1
            compressed = compressor.compress(bytes(output))
            if compressed:
                chunk(handle, b"IDAT", compressed)
        chunk(handle, b"IDAT", compressor.flush())
        chunk(handle, b"IEND", b"")
    image.filepath_raw = str(filepath)
    image.source = "FILE"
    image.colorspace_settings.name = "sRGB" if color else "Non-Color"
    image.reload()


def _export_obj(obj, directory, name):
    """OBJ with per-corner UV/normals and fixed triangulation, without an exporter add-on."""
    mesh = obj.data
    mesh.calc_loop_triangles()
    if hasattr(mesh, "calc_normals_split"):
        mesh.calc_normals_split()
    # Apply orientation/scale, center at the target's origin; Blender Z-up -> Y-up.
    matrix = Matrix.Rotation(-math.pi / 2.0, 4, "X") @ obj.matrix_world.copy()
    matrix.translation = Vector((0.0, 0.0, 0.0))
    normal_matrix = matrix.to_3x3().inverted_safe().transposed()
    reverse = matrix.to_3x3().determinant() < 0.0
    uv = mesh.uv_layers.active
    target = directory / (name + ".obj")
    with target.open("w", encoding="utf8", newline="\n") as handle:
        handle.write("# PadeeL-WeldForge baked mesh; Y up; four PBR maps alongside this file\n")
        handle.write("mtllib " + name + ".mtl\no " + name + "\n")
        for vertex in mesh.vertices:
            point = matrix @ vertex.co
            handle.write("v %.9g %.9g %.9g\n" % tuple(point))
        for loop in mesh.loops:
            handle.write("vt %.9g %.9g\n" % tuple(uv.data[loop.index].uv))
        for loop in mesh.loops:
            normal = (normal_matrix @ mesh_corner_normal(mesh, loop.index, loop.vertex_index)).normalized()
            handle.write("vn %.9g %.9g %.9g\n" % tuple(normal))
        handle.write("usemtl " + name + "\ns 1\n")
        for tri in mesh.loop_triangles:
            loops = list(tri.loops)
            if reverse:
                loops.reverse()
            handle.write("f " + " ".join("{0}/{1}/{1}".format(mesh.loops[i].vertex_index + 1, i + 1) for i in loops) + "\n")
    (directory / (name + ".mtl")).write_text(
        "newmtl " + name + "\nKd 1 1 1\nmap_Kd " + name + "_BaseColor.png\n"
        "norm " + name + "_Normal.png\nmap_Pr " + name + "_Roughness.png\nmap_Pm " + name + "_Metalness.png\n",
        encoding="utf8")
    return len(mesh.loop_triangles)


def prepare_target(context, source, ratio=1.0):
    """Create a separate target from an evaluated source mesh, optionally decimated."""
    if source is None or source.type != "MESH" or source.get("pws_is_heat_zone"):
        raise ValueError("Select a source mesh or a weld with a mesh source.")
    if source.get("pws_is_weld"):
        source = next((item for item in (source.pws_source_a, source.pws_source_b) if runtime.object_exists(item) and item.type == "MESH"), None)
        if source is None:
            raise ValueError("This weld has no mesh source. Choose a low-detail mesh in the Target field.")
    collection = runtime.get_collection(context.scene)
    result = _evaluated_copy(context, source, source.name + "_BakeTarget", collection)
    try:
        if ratio < 0.9999 and len(result.data.polygons) >= 4:
            modifier = result.modifiers.new("WF_Target_Reduction", "DECIMATE")
            modifier.ratio = float(ratio)
            context.view_layer.update()
            depsgraph = context.evaluated_depsgraph_get()
            evaluated = result.evaluated_get(depsgraph)
            reduced = bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=True, depsgraph=depsgraph)
            if not reduced.polygons:
                bpy.data.meshes.remove(reduced)
                raise ValueError("Reduction removed every face. Increase Target Geometry Ratio.")
            old = result.data
            result.data = reduced
            result.modifiers.clear()
            if old.users == 0:
                bpy.data.meshes.remove(old)
        result["pws_bake_target"] = True
        result["pws_bake_source_name"] = source.name
        result.hide_render = True
        result.hide_set(True)
        context.scene.pws_props.bake_target = result
        return result
    except Exception:
        _delete_object(result)
        raise


def bake_asset(context, target, sources, directory, name="WeldForge_Asset", resolution=1024,
               samples=16, margin=8, cage=0.015, auto_uv=True):
    global _BUSY
    if _BUSY:
        raise ValueError("A WeldForge bake is already running.")
    if context.mode != "OBJECT":
        raise ValueError("Return to Object Mode before baking.")
    if not runtime.object_exists(target) or target.type != "MESH":
        raise ValueError("Choose a low-detail target mesh or click Prepare Target.")
    if not sources or target in sources:
        raise ValueError("Detailed source meshes and low-detail target must be separate objects.")
    resolution = int(resolution)
    if resolution < 16 or resolution > 4096 or not 1 <= int(samples) <= 256:
        raise ValueError("Use a texture size of 16–4096 pixels and 1–256 samples.")
    if not math.isfinite(float(cage)) or cage <= 0.0:
        raise ValueError("Ray Start Offset must be positive.")
    directory = Path(bpy.path.abspath(str(directory))).expanduser().resolve()
    directory.mkdir(parents=True, exist_ok=True)
    name = _safe_name(name)
    final = directory / name
    index = 1
    while final.exists():
        final = directory / (name + "_" + str(index).zfill(3))
        index += 1
    stage = Path(tempfile.mkdtemp(prefix=".weldforge-bake-", dir=str(directory)))
    scene = context.scene
    selected = list(context.selected_objects)
    active = context.view_layer.objects.active
    engine = scene.render.engine
    bake_state = _rna_snapshot(scene.render.bake)
    cycles_state = {key: getattr(scene.cycles, key) for key in ("samples", "device", "transparent_max_bounces") if hasattr(scene.cycles, key)}
    temp_collection = bpy.data.collections.new("WF_Temporary_Bake")
    scene.collection.children.link(temp_collection)
    temporary_objects, materials, groups, transient_images = [], [], [], []
    images, output_obj, output_material = {}, None, None
    committed = False
    _BUSY = True
    try:
        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        scene.cycles.samples = int(samples)
        scene.cycles.transparent_max_bounces = max(8, int(scene.cycles.transparent_max_bounces))
        high = []
        material_sources = []
        heat_flags = []
        for source in sources:
            obj = _evaluated_copy(context, source, "WF_High_" + source.name, temp_collection)
            temporary_objects.append(obj)
            high.append(obj)
            material_sources.append(list(obj.data.materials) or [None])
            heat_flags.append(bool(source.get("pws_is_heat_zone")))
        opaque_high = [obj for obj, heat in zip(high, heat_flags) if not heat]
        if not opaque_high:
            raise ValueError("Select the weld or its source mesh, not only a Heat Zone helper, before baking.")
        low = _evaluated_copy(context, target, name + "_Baked", temp_collection)
        temporary_objects.append(low)
        _ensure_uv(context, low, auto_uv)
        # Tangent-space normal maps need the same triangulation in the model and export.
        triangulate = low.modifiers.new("WF_Bake_Triangulation", "TRIANGULATE")
        triangulate.quad_method = "FIXED"
        triangulate.ngon_method = "CLIP"
        context.view_layer.update()
        graph = context.evaluated_depsgraph_get()
        triangulated = bpy.data.meshes.new_from_object(low.evaluated_get(graph), preserve_all_data_layers=True, depsgraph=graph)
        old = low.data
        low.data = triangulated
        low.modifiers.clear()
        if old.users == 0:
            bpy.data.meshes.remove(old)
        bake_material = bpy.data.materials.new("WF_Bake_Target")
        materials.append(bake_material)
        bake_material.use_nodes = True
        low.data.materials.clear()
        low.data.materials.append(bake_material)
        for poly in low.data.polygons:
            poly.material_index = 0
        texture = bake_material.node_tree.nodes.new("ShaderNodeTexImage")
        bake_material.node_tree.nodes.active = texture
        for node in bake_material.node_tree.nodes:
            node.select = node == texture

        def bake_image(image, objects, normal=False):
            texture.image = image
            _select(context, objects + [low], low)
            context.view_layer.update()
            arguments = dict(type="NORMAL" if normal else "EMIT",
                             use_selected_to_active=True, use_clear=True, use_cage=False,
                             cage_extrusion=float(cage), margin=int(margin),
                             normal_space="TANGENT", normal_r="POS_X", normal_g="POS_Y", normal_b="POS_Z")
            supported = bpy.ops.object.bake.get_rna_type().properties
            if "max_ray_distance" in supported:
                arguments["max_ray_distance"] = 0.0
            if "FINISHED" not in bpy.ops.object.bake(**arguments):
                raise RuntimeError("Cycles did not finish baking " + image.name + ".")

        def new_image(label, channel, transient=False):
            image = bpy.data.images.new(name + "_" + label, width=resolution, height=resolution,
                                        alpha=False, float_buffer=True, is_data=(channel != "COLOR"))
            image.colorspace_settings.name = "sRGB" if channel == "COLOR" else "Non-Color"
            image.generated_color = (0.5, 0.5, 1.0, 1.0) if channel == "NORMAL" else (0.0, 0.0, 0.0, 1.0)
            if transient:
                transient_images.append(image)
            return image

        heat_mask = None
        black_material = None
        if any(heat_flags):
            black_material = _black_bake_material(materials)

        def assign_heat_field(channel):
            cache = {}
            for obj, originals, heat in zip(high, material_sources, heat_flags):
                obj.data.materials.clear()
                for original in originals:
                    if heat:
                        key = original.as_pointer() if original is not None else 0
                        if key not in cache:
                            cache[key] = _heat_field_material(original, channel, materials)
                        material = cache[key]
                    else:
                        material = black_material
                    # Keep each polygon's material index valid, including multi-material sources.
                    obj.data.materials.append(material)

        if black_material is not None:
            assign_heat_field("MASK")
            heat_mask = new_image("Heat_Mask_Temporary", "MASK", transient=True)
            bake_image(heat_mask, high)
        channels = {}
        for channel, label in MAPS:
            cache = {}
            for obj, originals, heat in zip(high, material_sources, heat_flags):
                if heat:
                    continue
                obj.data.materials.clear()
                for original in originals:
                    key = original.as_pointer() if original is not None else 0
                    if key not in cache:
                        cache[key] = _material_for_channel(original, channel, materials, groups)
                    obj.data.materials.append(cache[key])
            image = new_image(label, channel)
            images[channel] = image
            bake_image(image, opaque_high, normal=(channel == "NORMAL"))
            if heat_mask is not None and channel != "NORMAL":
                assign_heat_field(channel)
                heat_values = new_image("Heat_" + label + "_Temporary", channel, transient=True)
                bake_image(heat_values, high)
                _composite_heat(image, heat_values, heat_mask)
                texture.image = image
                transient_images.remove(heat_values)
                bpy.data.images.remove(heat_values)
            image.file_format = "PNG"
            image.filepath_raw = str(stage / (name + "_" + label + ".png"))
            _save_png(image, image.filepath_raw, color=(channel == "COLOR"))
            if not Path(image.filepath_raw).is_file() or Path(image.filepath_raw).stat().st_size == 0:
                raise RuntimeError("Texture export failed: " + label)
            channels[channel] = name + "_" + label + ".png"
        output_material = _build_result_material(name, images)
        low.data.materials.clear()
        low.data.materials.append(output_material)
        triangle_count = _export_obj(low, stage, name)
        manifest = {
            "generator": "PadeeL-WeldForge", "version": ".".join(map(str, VERSION)),
            "blender": bpy.app.version_string, "name": name,
            "target": target.name, "sources": [source.name for source in sources],
            "resolution": resolution, "samples": int(samples), "ray_start_offset": float(cage),
            "maps": channels, "normal_format": "OpenGL tangent space (+Y)",
            "heat_zone_compositing": "linear masked overlay" if heat_mask is not None else "none",
            "mesh": name + ".obj", "triangles": triangle_count, "up_axis": "Y",
            "uv_sets": 1, "notes": ["Assign the four maps in the destination engine.",
                "Normal maps change surface shading, not silhouette.",
                "Inspect the bake at sharp corners and intersections; adjust UVs or ray offset if needed."]}
        (stage / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
        (stage / "PANDUAN_ROBLOX.md").write_text(
            "# Hasil bake PadeeL-WeldForge\n\n"
            "Impor mesh OBJ melalui alat impor mesh di Roblox Studio. Tambahkan SurfaceAppearance pada MeshPart, "
            "lalu unggah dan pasangkan BaseColor ke ColorMap, Normal ke NormalMap, Roughness ke RoughnessMap, "
            "dan Metalness ke MetalnessMap. File MTL menyimpan referensi tambahan untuk aplikasi yang mendukungnya; "
            "pemasangan ke SurfaceAppearance tetap perlu diperiksa.\n\n"
            "Normal memakai OpenGL tangent space (+Y). Warna memakai sRGB; peta normal, roughness dan metalness "
            "berisi data linear. Mesh sudah ditriangulasi dan hanya memiliki satu UV set. Ekspor memakai sumbu Y ke atas "
            "dan posisi relatif terhadap origin target. Periksa ukuran dan orientasi saat impor.\n\n"
            "Hasil bake ada pada objek terpisah dengan material PBR di Blender, disembunyikan di viewport agar "
            "tidak bertumpuk dengan sumber. Tampilkan objek hasil dan sembunyikan sumber untuk membandingkan. "
            "Normal map tidak menambah tonjolan pada siluet. UV yang bertumpuk dan ray offset yang kurang sesuai "
            "dapat menimbulkan artefak; perbaiki UV atau sesuaikan Ray Start Offset kemudian bake lagi.\n",
            encoding="utf8")
        # Commit the complete job in one rename. A failed job never exposes a partial export.
        if final.exists():
            raise FileExistsError("An export folder with this name appeared during baking. Run again to use a new name.")
        os.rename(str(stage), str(final))
        committed = True
        for channel, image in images.items():
            image.filepath_raw = str(final / channels[channel])
        destination = bpy.data.collections.get("WeldForge_Baked_Assets")
        if destination is None:
            destination = bpy.data.collections.new("WeldForge_Baked_Assets")
        if destination.name not in scene.collection.children:
            scene.collection.children.link(destination)
        destination.objects.link(low)
        temp_collection.objects.unlink(low)
        temporary_objects.remove(low)
        low["pws_baked_asset"] = True
        low["pws_bake_folder"] = str(final)
        low["pws_bake_sources"] = json.dumps([source.name for source in sources])
        low["pws_triangle_count"] = triangle_count
        low.hide_render = True
        low.hide_set(True)
        output_obj = low
        return output_obj, str(final), manifest
    finally:
        if context.active_object is not None and context.active_object.mode != "OBJECT":
            try:
                bpy.ops.object.mode_set(mode="OBJECT")
            except RuntimeError:
                pass
        for obj in reversed(temporary_objects):
            _delete_object(obj)
        if temp_collection.name in bpy.data.collections:
            bpy.data.collections.remove(temp_collection)
        for material in materials:
            if material.users == 0:
                bpy.data.materials.remove(material)
        # Removing a copied parent releases its nested group before visiting it.
        for group in groups:
            if group.users == 0:
                bpy.data.node_groups.remove(group)
        for image in transient_images:
            bpy.data.images.remove(image)
        if output_obj is None:
            if output_material is not None and output_material.users == 0:
                bpy.data.materials.remove(output_material)
            for image in images.values():
                if image.users == 0:
                    bpy.data.images.remove(image)
        scene.render.engine = engine
        for key, value in cycles_state.items():
            setattr(scene.cycles, key, value)
        _rna_restore(scene.render.bake, bake_state)
        for obj in context.view_layer.objects:
            if obj.select_get():
                obj.select_set(False)
        for obj in selected:
            if runtime.object_exists(obj) and obj.name in context.view_layer.objects:
                obj.select_set(True)
        context.view_layer.objects.active = active if runtime.object_exists(active) else None
        if not committed and stage.exists():
            shutil.rmtree(str(stage))
        _BUSY = False


class PWS2_OT_PrepareBakeTarget(Operator):
    bl_idname = "pws.prepare_bake_target"
    bl_label = "Prepare Bake Target"
    bl_description = "Copy a source mesh as a separate low-detail target, with optional geometry reduction"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and context.active_object is not None and not _BUSY

    def execute(self, context):
        try:
            target = prepare_target(context, context.active_object, context.scene.pws_props.bake_target_ratio)
            runtime.set_status(context.scene.pws_props, "Target ready: " + target.name + " (hidden to avoid overlap)")
            return {"FINISHED"}
        except Exception as exc:
            self.report({"WARNING"}, str(exc))
            runtime.set_status(context.scene.pws_props, str(exc), True)
            return {"CANCELLED"}


class PWS2_OT_BakeGameAsset(Operator):
    bl_idname = "pws.bake_game_asset"
    bl_label = "Bake and Export Game Asset"
    bl_description = "Bake selected detailed meshes to a target and export OBJ plus four PNG maps to a new folder"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and not _BUSY and hasattr(context.scene, "pws_props")

    def execute(self, context):
        from . import adaptive_preview, draw_operator, edit_path, interaction
        props = context.scene.pws_props
        if draw_operator.is_active() or edit_path.is_active() or interaction.is_active():
            self.report({"WARNING"}, "Finish the active weld edit before baking")
            return {"CANCELLED"}
        try:
            runtime.flush_updates()
            adaptive_preview.finish_all()
            sources = collect_bake_sources(context, props.bake_target)
            obj, folder, _manifest = bake_asset(context, props.bake_target, sources, props.bake_directory,
                props.bake_asset_name, int(props.bake_resolution), props.bake_samples,
                props.bake_margin, props.bake_cage, props.bake_auto_uv)
            props.bake_last_output = folder
            runtime.set_status(props, "Baked four maps + OBJ: " + folder)
            self.report({"INFO"}, "Bake complete. Output copy: " + obj.name)
            return {"FINISHED"}
        except Exception as exc:
            runtime.set_status(props, str(exc), True)
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}


def _last_result(context):
    folder = context.scene.pws_props.bake_last_output
    return next((obj for obj in context.scene.objects if obj.get("pws_baked_asset") and obj.get("pws_bake_folder") == folder), None)


class PWS2_OT_ShowBakeResult(Operator):
    bl_idname = "pws.show_bake_result"
    bl_label = "Show Baked Result"
    bl_description = "Show the latest baked object and temporarily hide its detailed source objects"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and _last_result(context) is not None

    def execute(self, context):
        obj = _last_result(context)
        sources = [bpy.data.objects.get(name) for name in json.loads(obj.get("pws_bake_sources", "[]"))]
        sources = [item for item in sources if item is not None and item.name in context.view_layer.objects]
        if "pws_source_visibility" not in obj:
            obj["pws_source_visibility"] = json.dumps([(item.name, item.hide_get(), item.hide_render) for item in sources])
        for item in sources:
            item.hide_set(True)
            item.hide_render = True
        _select(context, [obj], obj)
        runtime.set_status(context.scene.pws_props, "Showing baked result: " + obj.name)
        return {"FINISHED"}


class PWS2_OT_ShowBakeSources(Operator):
    bl_idname = "pws.show_bake_sources"
    bl_label = "Show Detailed Sources"
    bl_description = "Restore source visibility after comparing the baked result"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and _last_result(context) is not None

    def execute(self, context):
        obj = _last_result(context)
        selected = []
        for name, hidden, hidden_render in json.loads(obj.get("pws_source_visibility", "[]")):
            source = bpy.data.objects.get(name)
            if source is not None and source.name in context.view_layer.objects:
                source.hide_set(hidden)
                source.hide_render = hidden_render
                if not hidden:
                    selected.append(source)
        if "pws_source_visibility" in obj:
            del obj["pws_source_visibility"]
        for item in context.selected_objects:
            item.select_set(False)
        obj.hide_set(True)
        obj.hide_render = True
        for source in selected:
            source.select_set(True)
        context.view_layer.objects.active = selected[0] if selected else None
        runtime.set_status(context.scene.pws_props, "Detailed source visibility restored")
        return {"FINISHED"}


CLASSES = (PWS2_OT_PrepareBakeTarget, PWS2_OT_BakeGameAsset, PWS2_OT_ShowBakeResult, PWS2_OT_ShowBakeSources)
