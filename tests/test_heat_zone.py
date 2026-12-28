# SPDX-License-Identifier: GPL-3.0-or-later
"""Native Blender integration checks for projected Heat Zone companions."""

import json
import math
from pathlib import Path
import sys
from types import SimpleNamespace

import bpy
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import padeel_weldforge as addon
from padeel_weldforge import heat_zone, runtime
from padeel_weldforge.pathing import WeldPath

RESULTS = []


def props():
    result = bpy.context.scene.pws_props
    with runtime.suspend_updates():
        result.live_update = False
        result.auto_load = False
        result.auto_adjust = False
        for key in result.bl_rna.properties.keys():
            if key not in {"rna_type", "live_update", "auto_load", "auto_adjust"}:
                try:
                    result.property_unset(key)
                except (TypeError, RuntimeError):
                    pass
        result.resolution = "DRAFT"
        result.width = 0.012
        result.thickness = 0.004
        result.pattern_count = 12
    return result


def plane(name="Heat surface"):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], [], [(0, 1, 2, 3)])
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    material = bpy.data.materials.new(name + " material")
    material.use_nodes = True
    material.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.21, 0.29, 0.37, 1)
    mesh.materials.append(material)
    return obj


def straight(source, length=0.7):
    path = WeldPath([Vector((-length * 0.5, 0, 0)), Vector((length * 0.5, 0, 0))],
                    [Vector((0, 0, 1)), Vector((0, 0, 1))], False, "Heat test seam")
    return runtime.create_weld(bpy.context, path, props(), [source], "DRAW")


def settings(weld, **overrides):
    values = runtime.read_settings(weld)
    values.update(heat_zone.DEFAULTS)
    values.update({"heat_zone_enabled": True, "heat_zone_width": 0.06})
    values.update(overrides)
    return values


def check(name, function):
    function()
    RESULTS.append(name)
    print("HEAT_ZONE_PASS", name, flush=True)


def test_projection_material_preservation_and_uv():
    source = plane()
    other = source.copy()
    bpy.context.collection.objects.link(other)
    source_mesh = source.data
    source_material = source.data.materials[0]
    old_color = tuple(source_material.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value)
    old_vertices = [tuple(v.co) for v in source.data.vertices]
    weld = straight(source)
    values = settings(weld)
    helper, = heat_zone.sync_heat_zone(weld, values)
    assert source.data == source_mesh == other.data
    assert source.data.materials[0] == source_material == other.data.materials[0]
    assert old_vertices == [tuple(v.co) for v in source.data.vertices]
    assert old_color == tuple(source_material.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value)
    assert helper.parent == weld and helper.hide_select
    assert helper["pws_heat_owner"] == weld["pws_uid"]
    positions = [helper.matrix_world @ v.co for v in helper.data.vertices]
    bpy.context.view_layer.update()
    positions = [helper.matrix_world @ v.co for v in helper.data.vertices]
    assert all(0 < p.z < values["heat_zone_width"] * 0.003 for p in positions)
    assert math.isclose(max(p.y for p in positions) - min(p.y for p in positions), 0.06, rel_tol=1e-4)
    masks = [uv.uv.x for uv in helper.data.uv_layers["PWS_HeatMask"].data]
    assert min(masks) == 0 and max(masks) == 1
    assert len(helper.data.vertices) <= heat_zone._MAX_VERTICES
    assert helper.data.uv_layers["PWS_Heat"]
    assert helper.data.uv_layers["PWS_HeatMask"]
    assert all(polygon.normal.z > 0 for polygon in helper.data.polygons)
    heat_zone.remove_heat_zone(weld)
    assert not heat_zone.heat_zone_objects(weld)
    runtime.remove_weld(weld)


def test_closed_pipe_surface_and_periodic_shader():
    bpy.ops.mesh.primitive_cylinder_add(vertices=128, radius=0.12, depth=0.5)
    source = bpy.context.active_object
    for face in source.data.polygons:
        face.use_smooth = len(face.vertices) == 4
    points = [Vector((0.12 * math.cos(i * math.tau / 128), 0.12 * math.sin(i * math.tau / 128), 0.0)) for i in range(128)]
    normals = [Vector((p.x, p.y, 0)).normalized() for p in points]
    weld = runtime.create_weld(bpy.context, WeldPath(points, normals, True, "Pipe ring"), props(), [source], "DRAW")
    helper, = heat_zone.sync_heat_zone(weld, settings(weld, resolution="BALANCED"))
    bpy.context.view_layer.update()
    positions = [helper.matrix_world @ v.co for v in helper.data.vertices]
    radii = [(p.x ** 2 + p.y ** 2) ** 0.5 for p in positions]
    assert min(radii) > 0.1199 and max(radii) < 0.1203, (min(radii), max(radii))
    assert math.isclose(max(p.z for p in positions) - min(p.z for p in positions), 0.06, abs_tol=0.00015), (min(p.z for p in positions), max(p.z for p in positions))
    masks = [uv.uv.x for uv in helper.data.uv_layers["PWS_HeatMask"].data]
    assert all(value == 1.0 for value in masks)
    uv_values = [tuple(uv.uv) for uv in helper.data.uv_layers["PWS_Heat"].data]
    assert min(u for u, v in uv_values) == 0 and max(u for u, v in uv_values) == 1
    nodes = helper.data.materials[0].node_tree.nodes
    assert nodes["Periodic heat phase"].inputs[1].default_value == math.tau or math.isclose(nodes["Periodic heat phase"].inputs[1].default_value, math.tau, rel_tol=1e-6)
    assert nodes["Heat irregularity"].inputs["Vector"].links[0].from_node == nodes["Seamless heat coordinates"]
    assert not any(node.type == "TEX_IMAGE" for node in nodes)
    heat_zone.remove_heat_zone(weld)
    runtime.remove_weld(weld)


def test_shader_controls_and_cleanup():
    source = plane("Control source")
    weld = straight(source)
    mesh_before, mat_before = len(bpy.data.meshes), len(bpy.data.materials)
    for palette in heat_zone.PALETTES:
        values = settings(weld, heat_zone_palette=palette, heat_zone_strength=0.36, heat_zone_softness=0.41, heat_zone_variation=0.63)
        helper, = heat_zone.sync_heat_zone(weld, values)
        nodes = helper.data.materials[0].node_tree.nodes
        assert helper.data.materials[0]["pws_heat_palette"] == palette
        assert math.isclose(nodes["Heat Zone strength"].inputs[1].default_value, 0.36, rel_tol=1e-6)
        assert math.isclose(nodes["Heat edge feather"].inputs["From Min"].default_value, 0.59, rel_tol=1e-6)
        assert math.isclose(nodes["Heat variation"].inputs[1].default_value, 0.126, rel_tol=1e-6)
        assert len(bpy.data.meshes) == mesh_before + 1
        assert len(bpy.data.materials) == mat_before + 1
    previous = helper
    try:
        heat_zone.sync_heat_zone(weld, settings(weld, heat_zone_palette="INVALID"))
    except ValueError:
        pass
    else:
        raise AssertionError("Invalid palette accepted")
    assert heat_zone.heat_zone_objects(weld) == [previous]
    assert heat_zone.sync_heat_zone(weld, settings(weld, heat_zone_enabled=False)) == []
    assert len(bpy.data.meshes) == mesh_before and len(bpy.data.materials) == mat_before
    runtime.remove_weld(weld)


def test_duplicate_ownership_and_static_freeze():
    source = plane("Duplicate source")
    original = straight(source)
    helper, = heat_zone.sync_heat_zone(original, settings(original))
    duplicate = original.copy()
    duplicate.data = original.data.copy()
    bpy.context.collection.objects.link(duplicate)
    assert duplicate["pws_uid"] == original["pws_uid"]
    assert heat_zone.heat_zone_objects(duplicate) == []
    duplicate_helper, = heat_zone.sync_heat_zone(duplicate, settings(duplicate))
    heat_zone.remove_heat_zone(original)
    assert heat_zone.heat_zone_objects(duplicate) == [duplicate_helper]
    heat_zone.freeze_heat_zone(duplicate)
    assert duplicate_helper["pws_heat_frozen"]
    assert "pws_heat_owner" not in duplicate_helper
    assert duplicate_helper.parent == duplicate
    assert heat_zone.heat_zone_objects(duplicate) == [duplicate_helper]
    heat_zone.remove_heat_zone(duplicate)
    runtime.remove_weld(original)
    runtime.remove_weld(duplicate)


def test_world_scale_and_parent_motion():
    source = plane("Scaled source")
    weld = straight(source)
    weld.scale = (1.4, 0.7, 1.2)
    bpy.context.view_layer.update()
    helper, = heat_zone.sync_heat_zone(weld, settings(weld))
    bpy.context.view_layer.update()
    coordinates = [helper.matrix_world @ v.co for v in helper.data.vertices]
    assert math.isclose(max(p.y for p in coordinates) - min(p.y for p in coordinates), 0.06, rel_tol=1e-4)
    original = coordinates[10]
    source.location = (0.8, 0.2, 0.3)
    bpy.context.view_layer.update()
    moved = helper.matrix_world @ helper.data.vertices[10].co
    assert (moved - original - source.location).length < 1e-5
    heat_zone.remove_heat_zone(weld)
    runtime.remove_weld(weld)


def test_trim_stitches_and_no_gap_halo():
    from padeel_weldforge import geometry
    assert hasattr(geometry, "stitch_paths"), "Stitch implementation not available for integration test"
    source = plane("Stitch source")
    weld = straight(source, length=1.0)
    values = settings(weld, stitch_enabled=True, stitch_length=0.1, stitch_gap=0.1, stitch_offset=0.0,
                      stitch_variation=0.0, length_scale=0.6)
    helper, = heat_zone.sync_heat_zone(weld, values)
    bpy.context.view_layer.update()
    vertices = [helper.matrix_world @ v.co for v in helper.data.vertices]
    assert min(v.x for v in vertices) >= -0.30001 and max(v.x for v in vertices) <= 0.30001
    paths = geometry.stitch_paths(runtime.effective_path(weld, values), SimpleNamespace(**values), metric_matrix=weld.matrix_world)
    intervals = []
    for path in paths:
        positions = [weld.matrix_world @ p for p in path.points]
        intervals.append((min(p.x for p in positions), max(p.x for p in positions)))
    for polygon in helper.data.polygons:
        center_x = sum(vertices[i].x for i in polygon.vertices) / len(polygon.vertices)
        assert any(low - 1e-6 <= center_x <= high + 1e-6 for low, high in intervals), center_x
    masks = [uv.uv.x for uv in helper.data.uv_layers["PWS_HeatMask"].data]
    assert min(masks) == 0 and max(masks) == 1
    heat_zone.remove_heat_zone(weld)
    runtime.remove_weld(weld)


def test_unsupported_source_and_orphan_cleanup():
    source = plane("Orphan source")
    weld = straight(source)
    helper, = heat_zone.sync_heat_zone(weld, settings(weld))
    bpy.data.objects.remove(weld, do_unlink=True)
    assert helper.parent is None
    assert heat_zone.cleanup_orphans() >= 1
    assert not any(obj.get("pws_is_heat_zone") and obj.parent is None for obj in bpy.data.objects)
    source_weld = straight(source)
    source_weld.pws_source_a = None
    source_weld.pws_source_b = None
    assert not heat_zone.sync_heat_zone(source_weld, settings(source_weld))
    assert "linked mesh surface" in source_weld["pws_heat_status"]
    runtime.remove_weld(source_weld)


def test_two_sources_holes_and_short_segment():
    mesh_a = bpy.data.meshes.new("Horizontal joint side")
    mesh_a.from_pydata([(0,-1,0),(1,-1,0),(1,1,0),(0,1,0)], [], [(0,1,2,3)])
    mesh_b = bpy.data.meshes.new("Vertical joint side")
    mesh_b.from_pydata([(0,-1,0),(0,1,0),(0,1,1),(0,-1,1)], [], [(0,1,2,3)])
    sources = []
    for mesh in (mesh_a, mesh_b):
        mesh.update()
        obj = bpy.data.objects.new(mesh.name, mesh)
        bpy.context.collection.objects.link(obj)
        sources.append(obj)
    normal = Vector((1,0,1)).normalized()
    path = WeldPath([Vector((0,-0.3,0)), Vector((0,0.3,0))], [normal,normal], False, "Two source joint")
    weld = runtime.create_weld(bpy.context, path, props(), sources, "TWO_OBJECTS")
    helper, = heat_zone.sync_heat_zone(weld, settings(weld))
    used = json.loads(helper["pws_heat_source_names"])
    assert set(used) == {source.name for source in sources}
    bpy.context.view_layer.update()
    points = [helper.matrix_world @ vertex.co for vertex in helper.data.vertices]
    assert any(point.x > 0.01 and abs(point.z) < 0.0002 for point in points)
    assert any(point.z > 0.01 and abs(point.x) < 0.0002 for point in points)
    heat_zone.remove_heat_zone(weld)
    runtime.remove_weld(weld)

    source = plane("Tiny stroke source")
    weld = straight(source, length=0.002)
    helper, = heat_zone.sync_heat_zone(weld, settings(weld, heat_zone_width=0.08))
    masks = [uv.uv.x for uv in helper.data.uv_layers["PWS_HeatMask"].data]
    assert min(masks) == 0 and max(masks) == 1
    heat_zone.remove_heat_zone(weld)
    runtime.remove_weld(weld)

    mesh = bpy.data.meshes.new("Surface with a gap")
    mesh.from_pydata([(-1,-1,0),(-0.015,-1,0),(-0.015,1,0),(-1,1,0),
                      (0.015,-1,0),(1,-1,0),(1,1,0),(0.015,1,0)], [], [(0,1,2,3),(4,5,6,7)])
    mesh.update()
    source = bpy.data.objects.new("Surface with a gap", mesh)
    bpy.context.collection.objects.link(source)
    weld = straight(source)
    helper, = heat_zone.sync_heat_zone(weld, settings(weld))
    bpy.context.view_layer.update()
    points = [helper.matrix_world @ vertex.co for vertex in helper.data.vertices]
    for polygon in helper.data.polygons:
        x = sum(points[i].x for i in polygon.vertices) / len(polygon.vertices)
        assert abs(x) >= 0.014, x
    heat_zone.remove_heat_zone(weld)
    runtime.remove_weld(weld)


def test_runtime_integration_lifecycle():
    source = plane("Runtime source")
    weld = straight(source)
    assert not heat_zone.heat_zone_objects(weld), "Legacy/default weld unexpectedly got a helper"
    values = settings(weld)
    runtime.rebuild_weld(weld, values)
    assert len(heat_zone.heat_zone_objects(weld)) == 1
    assert runtime.read_settings(weld)["heat_zone_enabled"]
    values["heat_zone_palette"] = "BLUE"
    runtime.rebuild_weld(weld, values, only_material=True)
    assert heat_zone.heat_zone_objects(weld)[0].data.materials[0]["pws_heat_palette"] == "BLUE"
    values["heat_zone_enabled"] = False
    runtime.rebuild_weld(weld, values)
    assert not heat_zone.heat_zone_objects(weld)
    values["heat_zone_enabled"] = True
    runtime.rebuild_weld(weld, values)
    helper_name = heat_zone.heat_zone_objects(weld)[0].name
    runtime.remove_weld(weld)
    assert helper_name not in bpy.data.objects
    props_ready = props()
    with runtime.suspend_updates():
        props_ready.heat_zone_enabled = True
    path = WeldPath([Vector((-0.2,0,0)),Vector((0.2,0,0))], [Vector((0,0,1)),Vector((0,0,1))], False)
    weld = runtime.create_weld(bpy.context, path, props_ready, [source], "DRAW")
    assert len(heat_zone.heat_zone_objects(weld)) == 1
    for obj in bpy.context.selected_objects:
        obj.select_set(False)
    weld.select_set(True)
    bpy.context.view_layer.objects.active = weld
    assert bpy.ops.pws.apply_weld() == {"FINISHED"}
    assert not weld.get("pws_is_weld")
    helper, = heat_zone.heat_zone_objects(weld)
    assert helper.get("pws_heat_frozen") and "pws_heat_owner" not in helper
    assert helper.parent == weld and helper.data.materials[0].get("pws_heat_material")
    runtime.remove_weld(weld)


def test_small_loop_keeps_source_curvature_in_draft():
    bpy.ops.mesh.primitive_cylinder_add(vertices=128, radius=0.005, depth=0.04)
    source = bpy.context.active_object
    for face in source.data.polygons:
        face.use_smooth = len(face.vertices) == 4
    settings_props = props()
    with runtime.suspend_updates():
        settings_props.width = 0.0008
        settings_props.thickness = 0.0002
    points = [Vector((0.005 * math.cos(i * math.tau / 128), 0.005 * math.sin(i * math.tau / 128), 0.0)) for i in range(128)]
    normals = [Vector((p.x, p.y, 0)).normalized() for p in points]
    weld = runtime.create_weld(bpy.context, WeldPath(points, normals, True, "Small pipe"), settings_props, [source], "DRAW")
    helper, = heat_zone.sync_heat_zone(weld, settings(weld, heat_zone_width=0.01, resolution="DRAFT"))
    assert len(helper.data.vertices) >= 128 * 9
    bpy.context.view_layer.update()
    coords = [helper.matrix_world @ vertex.co for vertex in helper.data.vertices]
    radii = [(p.x * p.x + p.y * p.y) ** 0.5 for p in coords]
    assert min(radii) > 0.00499 and max(radii) < 0.00505, (min(radii), max(radii))
    heat_zone.remove_heat_zone(weld)
    runtime.remove_weld(weld)


bpy.ops.wm.read_factory_settings(use_empty=True)
addon.register()
try:
    check("projection_preserves_source_and_shared_material", test_projection_material_preservation_and_uv)
    check("closed_pipe_geometry_and_periodic_shader", test_closed_pipe_surface_and_periodic_shader)
    check("palette_controls_transaction_cleanup", test_shader_controls_and_cleanup)
    check("duplicate_ownership_and_static_freeze", test_duplicate_ownership_and_static_freeze)
    check("world_width_and_parent_motion", test_world_scale_and_parent_motion)
    check("trim_and_stitch_gap_projection", test_trim_stitches_and_no_gap_halo)
    check("missing_sources_and_orphan_cleanup", test_unsupported_source_and_orphan_cleanup)
    check("two_surface_joint_short_segments_and_gaps", test_two_sources_holes_and_short_segment)
    check("runtime_create_rebuild_material_remove", test_runtime_integration_lifecycle)
    check("small_loop_curvature_preserved_in_draft", test_small_loop_keeps_source_curvature_in_draft)
    report = {"blender": bpy.app.version_string, "status": "passed", "checks": RESULTS}
    out = ROOT / "logs" / ("heat_zone_" + bpy.app.version_string.replace(" ", "_") + ".json")
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print("HEAT_ZONE_RESULT", bpy.app.version_string, len(RESULTS), "checks passed", flush=True)
finally:
    addon.unregister()
