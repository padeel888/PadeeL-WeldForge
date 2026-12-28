# SPDX-License-Identifier: GPL-3.0-or-later
"""Surface-projected, feathered heat-color companions for editable welds.

The companion is an owned mesh ribbon, not a modification of the source's
material, topology, or UVs. Its points and shading normals are projected onto
the evaluated source surfaces. It follows the weld's transform and is rebuilt
with the weld. Blender 2.82 and later use the same geometry and shader graph.
"""

import json
import math
import uuid
from types import SimpleNamespace

import bpy
from mathutils import Vector

from .pathing import WeldPath, path_length, resample_path
from .surface import SurfaceCache


DEFAULTS = {
    "heat_zone_enabled": False,
    "heat_zone_width": 0.025,
    "heat_zone_strength": 0.75,
    "heat_zone_softness": 0.65,
    "heat_zone_variation": 0.15,
    "heat_zone_palette": "TITANIUM",
}
PALETTES = {
    "TITANIUM": (
        (0.00, (0.45, 0.27, 0.055, 1.0)),
        (0.18, (0.55, 0.36, 0.065, 1.0)),
        (0.35, (0.30, 0.035, 0.22, 1.0)),
        (0.52, (0.025, 0.075, 0.39, 1.0)),
        (0.70, (0.025, 0.29, 0.46, 1.0)),
        (0.88, (0.52, 0.42, 0.18, 1.0)),
        (1.00, (0.58, 0.60, 0.61, 1.0)),
    ),
    "SOFT_GOLD": (
        (0.00, (0.40, 0.20, 0.055, 1.0)),
        (0.35, (0.64, 0.39, 0.11, 1.0)),
        (0.70, (0.67, 0.54, 0.28, 1.0)),
        (1.00, (0.60, 0.61, 0.62, 1.0)),
    ),
    "BLUE": (
        (0.00, (0.17, 0.045, 0.28, 1.0)),
        (0.30, (0.035, 0.07, 0.37, 1.0)),
        (0.65, (0.035, 0.28, 0.50, 1.0)),
        (1.00, (0.48, 0.58, 0.62, 1.0)),
    ),
    "PURPLE": (
        (0.00, (0.40, 0.18, 0.075, 1.0)),
        (0.35, (0.35, 0.045, 0.25, 1.0)),
        (0.68, (0.16, 0.075, 0.39, 1.0)),
        (1.00, (0.57, 0.52, 0.62, 1.0)),
    ),
}
_MAX_VERTICES = 60000
_CROSS_SEGMENTS = 16


def _clamp(value, low, high):
    return min(high, max(low, value))


def _smoothstep(value):
    value = _clamp(value, 0.0, 1.0)
    return value * value * (3.0 - 2.0 * value)


def _settings(settings):
    values = dict(DEFAULTS)
    values.update(settings)
    for key in ("heat_zone_width", "heat_zone_strength", "heat_zone_softness", "heat_zone_variation"):
        value = float(values[key])
        if not math.isfinite(value):
            raise ValueError("Heat Zone requires finite settings.")
        values[key] = value
    values["heat_zone_width"] = max(0.00001, values["heat_zone_width"])
    values["heat_zone_strength"] = _clamp(values["heat_zone_strength"], 0.0, 1.0)
    values["heat_zone_softness"] = _clamp(values["heat_zone_softness"], 0.05, 1.0)
    values["heat_zone_variation"] = _clamp(values["heat_zone_variation"], 0.0, 1.0)
    if values["heat_zone_palette"] not in PALETTES:
        raise ValueError("Unknown Heat Zone palette.")
    return values


def _valid_object(obj):
    try:
        return obj is not None and bpy.data.objects.get(obj.name) == obj
    except ReferenceError:
        return False


def heat_zone_objects(weld):
    """Return only this object's companions, including after linked duplicates.

    Actual parenting is the primary identity. A copied weld may initially share
    its UUID with its original, so matching a UUID alone is not sufficient.
    """
    if not _valid_object(weld):
        return []
    return [obj for obj in bpy.data.objects if obj.get("pws_is_heat_zone") and obj.parent == weld]


def _remove_helper(obj):
    mesh = obj.data if obj.type == "MESH" else None
    materials = list(mesh.materials) if mesh is not None else []
    bpy.data.objects.remove(obj, do_unlink=True)
    if mesh is not None and mesh.users == 0:
        bpy.data.meshes.remove(mesh)
    for material in materials:
        if material is not None and material.users == 0 and material.get("pws_heat_material"):
            bpy.data.materials.remove(material)


def remove_heat_zone(weld):
    for obj in heat_zone_objects(weld):
        _remove_helper(obj)
    if _valid_object(weld):
        weld["pws_heat_status"] = "Heat Zone off"


def freeze_heat_zone(weld):
    """Retain the visible halo when applying the parent as a static mesh.

    The helper marker stays available to selection filters and game baking.
    Editable ownership is cleared, while ordinary parenting preserves motion.
    """
    companions = heat_zone_objects(weld)
    for obj in companions:
        obj["pws_heat_frozen"] = True
        if "pws_heat_owner" in obj:
            del obj["pws_heat_owner"]
        obj.name = weld.name + " • Heat Zone (Static)"
    return companions


def cleanup_orphans():
    """Remove detached owned helpers after a native Delete of their parent.

    Kept separate from unregister: disabling the add-on must retain the visible
    result in a saved scene. A static parent also deliberately retains its halo.
    """
    removed = 0
    for obj in list(bpy.data.objects):
        if obj.get("pws_is_heat_zone") and obj.parent is None:
            _remove_helper(obj)
            removed += 1
    return removed


def _node(tree, node_type, name, x, y):
    result = tree.nodes.new(node_type)
    result.name = name
    result.label = name
    result.location = (x, y)
    return result


def _math(tree, name, operation, x, y, second=None):
    node = _node(tree, "ShaderNodeMath", name, x, y)
    node.operation = operation
    if second is not None:
        node.inputs[1].default_value = second
    return node


def build_heat_material(settings, name="WeldForge Heat Zone"):
    """Create an independent feathered metallic material; no shared mutation."""
    values = _settings(settings)
    material = bpy.data.materials.new(name)
    try:
        material.use_nodes = True
        material["pws_heat_material"] = True
        material["pws_heat_palette"] = values["heat_zone_palette"]
        material.diffuse_color = (0.18, 0.22, 0.40, values["heat_zone_strength"])
        material.use_backface_culling = True
        if hasattr(material, "surface_render_method"):
            material.surface_render_method = "DITHERED"
        elif hasattr(material, "blend_method"):
            material.blend_method = "HASHED"
        if hasattr(material, "shadow_method"):
            material.shadow_method = "NONE"
        if hasattr(material, "use_transparent_shadow"):
            material.use_transparent_shadow = True
        tree = material.node_tree
        tree.nodes.clear()
        uv = _node(tree, "ShaderNodeUVMap", "Heat Zone UV", -1400, 320)
        uv.uv_map = "PWS_Heat"
        separate = _node(tree, "ShaderNodeSeparateXYZ", "Heat Zone axes", -1200, 320)
        tree.links.new(uv.outputs["UV"], separate.inputs["Vector"])
        center = _math(tree, "Across center", "SUBTRACT", -1000, 320, 0.5)
        tree.links.new(separate.outputs["Y"], center.inputs[0])
        absolute = _math(tree, "Both sides", "ABSOLUTE", -820, 320)
        tree.links.new(center.outputs[0], absolute.inputs[0])
        distance = _math(tree, "Normalized heat distance", "MULTIPLY", -640, 320, 2.0)
        tree.links.new(absolute.outputs[0], distance.inputs[0])

        # A circular embedding of U makes the noise exactly periodic at loops.
        phase = _math(tree, "Periodic heat phase", "MULTIPLY", -1000, -120, math.tau)
        tree.links.new(separate.outputs["X"], phase.inputs[0])
        sine = _math(tree, "Periodic heat sine", "SINE", -820, -120)
        cosine = _math(tree, "Periodic heat cosine", "COSINE", -820, -300)
        tree.links.new(phase.outputs[0], sine.inputs[0])
        tree.links.new(phase.outputs[0], cosine.inputs[0])
        vector = _node(tree, "ShaderNodeCombineXYZ", "Seamless heat coordinates", -630, -120)
        tree.links.new(sine.outputs[0], vector.inputs["X"])
        tree.links.new(cosine.outputs[0], vector.inputs["Y"])
        tree.links.new(separate.outputs["Y"], vector.inputs["Z"])
        noise = _node(tree, "ShaderNodeTexNoise", "Heat irregularity", -440, -120)
        noise.inputs["Scale"].default_value = 3.0
        noise.inputs["Detail"].default_value = 2.0
        tree.links.new(vector.outputs["Vector"], noise.inputs["Vector"])
        noise_center = _math(tree, "Centered heat irregularity", "SUBTRACT", -220, -120, 0.5)
        tree.links.new(noise.outputs["Fac"], noise_center.inputs[0])
        noise_scale = _math(tree, "Heat variation", "MULTIPLY", -40, -120, values["heat_zone_variation"] * 0.20)
        tree.links.new(noise_center.outputs[0], noise_scale.inputs[0])
        heat_position = _math(tree, "Heat color position", "ADD", 160, 320)
        heat_position.use_clamp = True
        tree.links.new(distance.outputs[0], heat_position.inputs[0])
        tree.links.new(noise_scale.outputs[0], heat_position.inputs[1])
        colors = _node(tree, "ShaderNodeValToRGB", "Heat Zone palette", 360, 320)
        colors.width = 260
        colors.color_ramp.interpolation = "EASE"
        stops = PALETTES[values["heat_zone_palette"]]
        colors.color_ramp.elements[0].position, colors.color_ramp.elements[0].color = stops[0]
        colors.color_ramp.elements[1].position, colors.color_ramp.elements[1].color = stops[-1]
        for position, color in stops[1:-1]:
            colors.color_ramp.elements.new(position).color = color
        tree.links.new(heat_position.outputs[0], colors.inputs["Fac"])

        feather = _node(tree, "ShaderNodeMapRange", "Heat edge feather", -200, -470)
        feather.clamp = True
        feather.inputs["From Min"].default_value = 1.0 - values["heat_zone_softness"]
        feather.inputs["From Max"].default_value = 1.0
        feather.inputs["To Min"].default_value = 1.0
        feather.inputs["To Max"].default_value = 0.0
        tree.links.new(distance.outputs[0], feather.inputs["Value"])
        # Smoothstep is built from Math nodes to remain identical in Blender2.82.
        square = _math(tree, "Feather squared", "MULTIPLY", 20, -470)
        tree.links.new(feather.outputs["Result"], square.inputs[0])
        tree.links.new(feather.outputs["Result"], square.inputs[1])
        double = _math(tree, "Twice feather", "MULTIPLY", 20, -650, 2.0)
        tree.links.new(feather.outputs["Result"], double.inputs[0])
        smooth_tail = _math(tree, "Smooth feather tail", "SUBTRACT", 210, -650)
        smooth_tail.inputs[0].default_value = 3.0
        tree.links.new(double.outputs[0], smooth_tail.inputs[1])
        smooth = _math(tree, "Smooth heat edge", "MULTIPLY", 410, -470)
        tree.links.new(square.outputs[0], smooth.inputs[0])
        tree.links.new(smooth_tail.outputs[0], smooth.inputs[1])
        mask_uv = _node(tree, "ShaderNodeUVMap", "Heat endpoint UV", 210, -900)
        mask_uv.uv_map = "PWS_HeatMask"
        mask = _node(tree, "ShaderNodeSeparateXYZ", "Heat endpoint fade", 410, -900)
        tree.links.new(mask_uv.outputs["UV"], mask.inputs["Vector"])
        ends = _math(tree, "Feather open ends", "MULTIPLY", 610, -470)
        tree.links.new(smooth.outputs[0], ends.inputs[0])
        tree.links.new(mask.outputs["X"], ends.inputs[1])
        strength = _math(tree, "Heat Zone strength", "MULTIPLY", 810, -470, values["heat_zone_strength"])
        tree.links.new(ends.outputs[0], strength.inputs[0])

        metal = _node(tree, "ShaderNodeBsdfPrincipled", "Heat Zone metal", 700, 320)
        metal.inputs["Metallic"].default_value = _clamp(float(values.get("metallic", 1.0)), 0.0, 1.0)
        metal.inputs["Roughness"].default_value = _clamp(float(values.get("roughness", 0.23)), 0.02, 1.0)
        tree.links.new(colors.outputs["Color"], metal.inputs["Base Color"])
        transparent = _node(tree, "ShaderNodeBsdfTransparent", "Source visible at edges", 800, -180)
        mixed = _node(tree, "ShaderNodeMixShader", "Feathered heat layer", 1100, 250)
        tree.links.new(strength.outputs[0], mixed.inputs[0])
        tree.links.new(transparent.outputs[0], mixed.inputs[1])
        tree.links.new(metal.outputs[0], mixed.inputs[2])
        output = _node(tree, "ShaderNodeOutputMaterial", "Heat Zone output", 1330, 250)
        tree.links.new(mixed.outputs[0], output.inputs["Surface"])
        return material
    except Exception:
        bpy.data.materials.remove(material)
        raise


def _nearest(cache, point, sources, limit, normal_hint=None):
    best = None
    for source in sources:
        hit = cache.project(point, source, limit, normal_hint)
        if hit is not None and (best is None or hit.distance < best.distance):
            best = hit
    return best


def _path_parts(weld, values):
    from . import runtime
    from . import geometry
    path = runtime.effective_path(weld, values)
    if hasattr(geometry, "stitch_paths"):
        return geometry.stitch_paths(path, SimpleNamespace(**values), metric_matrix=weld.matrix_world)
    return [path]


def _build_mesh(weld, values, cache):
    from . import runtime
    from .geometry import _tangents
    paths = [runtime.transform_path(path, weld.matrix_world) for path in _path_parts(weld, values)]
    if not paths:
        return None
    width = values["heat_zone_width"]
    half_width = width * 0.5
    inverse = weld.matrix_world.inverted_safe()
    normal_to_local = weld.matrix_world.to_3x3().transposed()
    max_scale = max(weld.matrix_world.to_scale())
    source_limit = max(width, abs(float(values.get("width", 0.012))) * max_scale * 2.0,
                       abs(float(values.get("normal_offset", 0.0))) * max_scale * 2.0,
                       abs(float(values.get("joint_threshold", 0.01))) * 2.0)
    quality = values.get("resolution", "BALANCED")
    quality_factor = {"DRAFT": 0.50, "BALANCED": 1.0, "HIGH": 1.5}.get(quality, 1.0)
    cross_segments = 8 if quality == "DRAFT" else _CROSS_SEGMENTS
    per_path_budget = max(3, _MAX_VERTICES // ((cross_segments + 1) * len(paths)))
    vertices, normals, faces, face_uvs, face_masks = [], [], [], [], []
    source_names = set()
    sources_by_pointer = {source.as_pointer(): source for source in cache.sources}
    for path in paths:
        length = path_length(path)
        # Three rows preserve a visible middle even when a stitch is shorter
        # than the halo width; two faded endpoint rows would be fully clear.
        count = max(3, len(path.points), int(math.ceil(length / max(width / 8.0, 1.0e-6) * quality_factor)) + 1)
        count = min(count, per_path_budget, 2048)
        path = resample_path(path, count)
        tangents = _tangents(path.points, path.closed)
        grid = []
        for index, (point, tangent) in enumerate(zip(path.points, tangents)):
            hint = path.normals[index] if path.normals else None
            center = _nearest(cache, point, cache.sources, source_limit, hint)
            if center is None:
                grid.append([None] * (cross_segments + 1))
                continue
            normal = hint if hint is not None and hint.length_squared > 1.0e-12 else center.normal
            side = tangent.cross(normal)
            if side.length_squared < 1.0e-12:
                side = tangent.cross(center.normal)
            if side.length_squared < 1.0e-12:
                grid.append([None] * (cross_segments + 1))
                continue
            side.normalize()
            row = []
            fraction = index / (len(path.points) if path.closed else max(1, len(path.points) - 1))
            edge_distance = min(fraction, 1.0 - fraction) * length
            end_fade = 1.0 if path.closed else _smoothstep(edge_distance / max(min(width * 0.35, length * 0.20), 1.0e-8))
            for cross_index in range(cross_segments + 1):
                lateral = cross_index / cross_segments
                proposed = point + side * ((lateral - 0.5) * width)
                hit = _nearest(cache, proposed, cache.sources, source_limit, normal)
                if hit is None:
                    row.append(None)
                    continue
                # A local curvature projection is appropriate; jumping far
                # across a missing piece or around a pipe is not.
                if hit.distance > max(width * 0.60, center.distance + width * 0.20):
                    row.append(None)
                    continue
                # Quad chords can cut very slightly into a convex source
                # between projected vertices. A 0.25% width bias is visually
                # thin, but large enough to avoid striped z-fighting there.
                epsilon = max(1.0e-6, width * 0.0025)
                position = hit.location + hit.normal * epsilon
                local_normal = normal_to_local @ hit.normal
                local_normal.normalize()
                vertex_index = len(vertices)
                vertices.append(tuple(inverse @ position))
                normals.append(tuple(local_normal))
                source_names.add(hit.source.name)
                row.append((vertex_index, hit.source.as_pointer(), (fraction, lateral), (end_fade, lateral)))
            grid.append(row)
        span_count = len(grid) if path.closed else len(grid) - 1
        for index in range(span_count):
            next_index = (index + 1) % len(grid)
            for cross_index in range(cross_segments):
                items = (grid[index][cross_index], grid[next_index][cross_index],
                         grid[next_index][cross_index + 1], grid[index][cross_index + 1])
                if any(item is None for item in items):
                    continue
                if len({item[1] for item in items}) > 1:
                    continue
                indices = [item[0] for item in items]
                coords = [Vector(vertices[i]) for i in indices]
                face_normal = (coords[1] - coords[0]).cross(coords[2] - coords[0])
                if face_normal.length_squared < 1.0e-22:
                    continue
                # Vertex projection alone can bridge a hole between samples.
                # Require support under the middle of every face as well.
                midpoint = weld.matrix_world @ (sum(coords, Vector()) / len(coords))
                support = cache.project(midpoint, sources_by_pointer[items[0][1]],
                                        max(width * 0.015, 0.00001))
                if support is None:
                    continue
                uv = [item[2] for item in items]
                if path.closed and next_index == 0:
                    uv[1] = (1.0, uv[1][1]); uv[2] = (1.0, uv[2][1])
                masks = [item[3] for item in items]
                if face_normal.dot(Vector(normals[indices[0]])) < 0:
                    indices.reverse(); uv.reverse(); masks.reverse()
                faces.append(tuple(indices)); face_uvs.append(uv); face_masks.append(masks)
    if not faces:
        return None
    mesh = bpy.data.meshes.new(weld.name + " • Heat Zone")
    try:
        mesh.from_pydata(vertices, [], faces)
        mesh.update(calc_edges=True)
        uv_layer = mesh.uv_layers.new(name="PWS_Heat")
        mask_layer = mesh.uv_layers.new(name="PWS_HeatMask")
        for polygon, uv, mask in zip(mesh.polygons, face_uvs, face_masks):
            polygon.use_smooth = True
            for loop_index, coordinate, fade in zip(polygon.loop_indices, uv, mask):
                uv_layer.data[loop_index].uv = coordinate
                mask_layer.data[loop_index].uv = fade
        mesh.uv_layers.active = uv_layer
        uv_layer.active_render = True
        if hasattr(mesh, "use_auto_smooth"):
            mesh.use_auto_smooth = True
        if hasattr(mesh, "normals_split_custom_set_from_vertices"):
            mesh.normals_split_custom_set_from_vertices(normals)
        mesh["pws_heat_sources"] = json.dumps(sorted(source_names))
        return mesh
    except Exception:
        bpy.data.meshes.remove(mesh)
        raise


def sync_heat_zone(weld, settings, context=None):
    """Build or refresh the halo for a weld, returning its owned companions.

    The mesh and material are staged before replacing an existing companion.
    Unsupported/missing source meshes remove stale geometry and store a clear
    ``pws_heat_status``. This lets a curve-only weld remain fully usable.
    """
    values = _settings(settings)
    if not _valid_object(weld):
        raise ValueError("The Heat Zone weld no longer exists.")
    if not values["heat_zone_enabled"] or values["heat_zone_strength"] <= 0.0:
        remove_heat_zone(weld)
        return []
    sources = []
    for key in ("pws_source_a", "pws_source_b"):
        source = getattr(weld, key, None)
        if _valid_object(source) and source.type == "MESH" and not source.get("pws_is_weld") and source not in sources:
            sources.append(source)
    if not sources:
        remove_heat_zone(weld)
        weld["pws_heat_status"] = "Heat Zone needs a linked mesh surface; curve-only welds have no surface to tint."
        return []
    context = context or bpy.context
    context.view_layer.update()
    cache = SurfaceCache(sources, context.evaluated_depsgraph_get())
    if not cache.sources:
        remove_heat_zone(weld)
        weld["pws_heat_status"] = "Heat Zone source has no usable surface. " + "; ".join(cache.errors)
        return []
    mesh = _build_mesh(weld, values, cache)
    if mesh is None:
        remove_heat_zone(weld)
        weld["pws_heat_status"] = "Heat Zone path is too far from its source surface, or has no visible stitch segments."
        return []
    material = helper = None
    previous = heat_zone_objects(weld)
    try:
        material = build_heat_material(values, weld.name + " • Heat Color")
        mesh.materials.append(material)
        helper = bpy.data.objects.new(weld.name + " • Heat Zone", mesh)
        collection = weld.users_collection[0] if weld.users_collection else context.scene.collection
        collection.objects.link(helper)
        helper.parent = weld
        helper.matrix_parent_inverse.identity()
        helper.matrix_basis.identity()
        helper["pws_is_heat_zone"] = True
        owner = weld.get("pws_uid")
        if not owner:
            owner = uuid.uuid4().hex
            weld["pws_uid"] = owner
        helper["pws_heat_owner"] = owner
        helper["pws_heat_source_names"] = mesh["pws_heat_sources"]
        helper.hide_select = True
        helper.color = material.diffuse_color
        helper["pws_heat_width_world"] = values["heat_zone_width"]
        for old in previous:
            _remove_helper(old)
        weld["pws_heat_status"] = "Heat Zone on: {} vertices projected to {} source surface(s).".format(len(mesh.vertices), len(cache.sources))
        return [helper]
    except Exception:
        if helper is not None and _valid_object(helper):
            _remove_helper(helper)
        else:
            if mesh.users == 0:
                bpy.data.meshes.remove(mesh)
            if material is not None and material.users == 0:
                bpy.data.materials.remove(material)
        raise
