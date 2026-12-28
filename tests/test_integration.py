"""End-to-end Blender 2.82+ regression checks for PadeeL-WeldForge.

Run in an isolated process:
    blender --background --factory-startup --python-exit-code 1 --python test_integration.py

These tests intentionally exercise operators, Blender datablocks and .blend
persistence. They do not claim to simulate manual viewport interaction.
"""

import ast
import json
import math
import sys
import tempfile
from pathlib import Path

import bpy
import bmesh
from mathutils import Vector


WORK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORK))
import padeel_weldforge as addon
from padeel_weldforge import runtime
from padeel_weldforge import previews, ui
from padeel_weldforge.pathing import path_length


PASSED = []


def passed(name):
    PASSED.append(name)
    print("PASS:", name, flush=True)


def close(a, b, tol=1e-5):
    assert abs(a - b) <= tol, (a, b)


def activate(*objects):
    if bpy.context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    for obj in bpy.context.selected_objects:
        obj.select_set(False)
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0] if objects else None
    bpy.context.view_layer.update()


def curve(name, length=0.12, y=0.0, closed=False):
    data = bpy.data.curves.new(name, "CURVE")
    data.dimensions = "3D"
    data.bevel_depth = 0.001
    data.bevel_resolution = 2
    spline = data.splines.new("POLY")
    coordinates = [(0, y, 0), (length, y, 0)]
    if closed:
        coordinates = [(0, y, 0), (length, y, 0), (length, y + length, 0), (0, y + length, 0)]
    spline.points.add(len(coordinates) - 1)
    for point, coordinate in zip(spline.points, coordinates):
        point.co = (*coordinate, 1)
    spline.use_cyclic_u = closed
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def source_snapshot(obj):
    return (
        tuple(tuple(p.co) for s in obj.data.splines for p in s.points),
        tuple(tuple(p.co) for s in obj.data.splines for p in s.bezier_points),
        tuple((s.type, s.use_cyclic_u) for s in obj.data.splines),
        obj.data.bevel_depth,
        obj.data.bevel_resolution,
        tuple(tuple(row) for row in obj.matrix_world),
        tuple(m.name if m else None for m in obj.data.materials),
        tuple(mod.name for mod in obj.modifiers),
    )


def make_weld(source, **settings):
    activate(source)
    props = bpy.context.scene.pws_props
    bpy.ops.pws.reset_settings()
    with runtime.suspend_updates():
        props.source_mode = "CURVE"
        props.weld_style = "TIG"
        props.pattern_count = 14
        props.seam_samples = 48
        props.radial_segments = 12
        props.resolution = "DRAFT"
        for key, value in settings.items():
            setattr(props, key, value)
    result = bpy.ops.pws.generate_weld()
    assert result == {"FINISHED"}, props.status_text
    obj = bpy.context.active_object
    assert obj.get("pws_is_weld")
    assert obj.pws_source_a == source
    assert obj.data.uv_layers.get("UVMap") is not None
    assert obj.data.uv_layers.get("PWS_Heat") is not None
    return obj


def mesh_coordinates(obj):
    return tuple(tuple(v.co) for v in obj.data.vertices)


def literal_string(node):
    """Read both Python 3.7 ast.Str and newer ast.Constant string nodes."""
    try:
        value = ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError):
        return None
    return value if isinstance(value, str) else None


def test_ui_api_contract():
    """Check every declared control against native RNA, without faking a UI."""
    tree = ast.parse(Path(ui.__file__).read_text())
    props = bpy.context.scene.pws_props
    icons = bpy.types.UILayout.bl_rna.functions["label"].parameters["icon"].enum_items
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        property_name = literal_string(node.args[1]) if len(node.args) >= 2 else None
        if node.func.attr in {"prop", "template_icon_view"} and property_name is not None:
            assert hasattr(props, property_name), "Missing UI property: " + property_name
        operator_name = literal_string(node.args[0]) if node.args else None
        if node.func.attr == "operator" and operator_name is not None:
            namespace, name = operator_name.split(".", 1)
            getattr(getattr(bpy.ops, namespace), name).get_rna_type()
        for keyword in node.keywords:
            icon_name = literal_string(keyword.value)
            if keyword.arg == "icon" and icon_name is not None:
                assert icon_name in icons, "Unknown UI icon: " + icon_name
    for item in previews.style_items():
        if isinstance(item[3], str):
            assert item[3] in icons, "Unknown preview fallback icon: " + item[3]
    assert "scale_popup" in bpy.types.UILayout.bl_rna.functions["template_icon_view"].parameters
    passed("Every declared UI property, operator and icon resolves in native Blender RNA")


def test_full_baseline_and_refresh():
    source = curve("Integration source")
    source.location = (0.3, -0.2, 0.1)
    source.rotation_euler.z = 0.4
    source.scale = (1.2, 1.0, 1.0)
    original_material = bpy.data.materials.new("User source finish")
    source.data.materials.append(original_material)
    bpy.context.view_layer.update()
    before = source_snapshot(source)
    weld = make_weld(source, length_scale=0.5)
    props = bpy.context.scene.pws_props
    baseline = weld["pws_path"]
    full_length = path_length(runtime.read_path(weld))
    close(full_length, 0.144)
    close(path_length(runtime.effective_path(weld, runtime.read_settings(weld))), full_length * 0.5)
    assert weld.parent == source
    assert source_snapshot(source) == before

    props.live_update = False
    for index, scale in enumerate((0.5, 0.25, 0.8, 1.0, 0.5)):
        props.length_scale = scale
        props.width = 0.010 + index * 0.001
        assert bpy.ops.pws.update_weld() == {"FINISHED"}
        close(path_length(runtime.effective_path(weld, runtime.read_settings(weld))), full_length * scale)
        assert weld["pws_path"] == baseline
    assert source_snapshot(source) == before
    passed("Generate and repeated length edits preserve the complete baseline and source")

    source.data.splines[0].points[-1].co.x *= 2.0
    bpy.context.view_layer.update()
    edited_source = source_snapshot(source)
    assert bpy.ops.pws.refresh_source() == {"FINISHED"}, props.status_text
    close(path_length(runtime.read_path(weld)), full_length * 2.0)
    close(path_length(runtime.effective_path(weld, runtime.read_settings(weld))), full_length)
    assert source_snapshot(source) == edited_source
    assert weld.pws_source_a == source
    passed("Refresh Source follows intentional source edits without altering the source")
    props.live_update = True
    return source, weld


def test_material_isolation(source, original):
    second_source = curve("Second integration source", y=0.07)
    second = make_weld(second_source, width=0.008)
    original_material = original.data.materials[0]
    second_material = second.data.materials[0]
    assert original_material != second_material
    second_color = tuple(second_material.diffuse_color)
    second_mesh = mesh_coordinates(second)
    activate(original)
    runtime.load_settings(original, bpy.context.scene.pws_props)
    props = bpy.context.scene.pws_props
    props.weld_color = (0.4, 0.08, 0.04, 1)
    runtime.flush_updates()
    assert tuple(second_material.diffuse_color) == second_color
    assert mesh_coordinates(second) == second_mesh
    passed("Material edits are independent for welds using the same finish preset")

    # Alt-D shares one mesh datablock: material.users can be one although two
    # objects actually depend on that material. A full shape rebuild must split it.
    linked = original.copy()
    linked.data = original.data
    bpy.context.scene.collection.objects.link(linked)
    assert linked.data == original.data and original.data.users == 2
    original_mesh = mesh_coordinates(original)
    material_before = original.data.materials[0]
    color_before = tuple(material_before.diffuse_color)
    activate(linked)
    runtime.load_settings(linked, props)
    props.width *= 1.3
    props.weld_color = (0.06, 0.18, 0.46, 1)
    runtime.flush_updates()
    assert linked.data != original.data
    assert linked.data.materials[0] != original.data.materials[0]
    assert tuple(original.data.materials[0].diffuse_color) == color_before
    assert mesh_coordinates(original) == original_mesh
    passed("Shape plus material update safely separates Alt-D linked duplicates")

    material_linked = original.copy()
    material_linked.data = original.data
    bpy.context.scene.collection.objects.link(material_linked)
    roughness_before = original.data.materials[0].roughness
    activate(material_linked)
    runtime.load_settings(material_linked, props)
    props.roughness = 0.84
    runtime.flush_updates()
    assert material_linked.data != original.data
    assert material_linked.data.materials[0] != original.data.materials[0]
    close(original.data.materials[0].roughness, roughness_before)
    passed("Material-only update safely separates Alt-D linked duplicates")
    return second_source, second, linked, material_linked


def test_selection_and_pending(original, second):
    props = bpy.context.scene.pws_props
    activate(original)
    runtime.load_settings(original, props)
    props.width = 0.017
    assert runtime.token_for(original) in runtime._pending
    activate(second)
    runtime._tick()
    activate(original)
    runtime._tick()
    close(props.width, 0.017)
    runtime.flush_updates()
    close(runtime.read_settings(original)["width"], 0.017)
    passed("Selection changes preserve pending debounced edits")

    before = runtime.read_settings(original)["width"]
    activate(second)
    runtime.load_settings(second, props)
    assert abs(props.width - before) > 1e-5
    activate(original)
    # A direct action immediately after selection must respect auto-load, even
    # before the periodic UI selection-sync callback has run.
    assert bpy.ops.pws.update_weld() == {"FINISHED"}
    close(runtime.read_settings(original)["width"], before)
    passed("Immediate Update after selection uses that weld's own settings")


def test_apply_and_remove(source, weld, linked, material_linked):
    source_before = source_snapshot(source)
    activate(linked)
    props = bpy.context.scene.pws_props
    runtime.load_settings(linked, props)
    props.width = 0.021
    props.subdivisions = 1
    assert runtime.token_for(linked) in runtime._pending
    assert bpy.ops.pws.apply_weld() == {"FINISHED"}
    assert not linked.get("pws_is_weld", False)
    assert len(linked.modifiers) == 0
    assert len(linked.data.vertices) > 0
    assert linked.pws_source_a is None and linked.pws_source_b is None
    assert linked.data.materials
    assert source_snapshot(source) == source_before
    passed("Apply bakes pending edits and modifiers into a static mesh")

    name = material_linked.name
    activate(material_linked)
    assert bpy.ops.pws.remove_weld() == {"FINISHED"}
    assert bpy.data.objects.get(name) is None
    assert bpy.data.objects.get(source.name) == source
    assert source_snapshot(source) == source_before
    assert bpy.data.objects.get(weld.name) == weld
    passed("Remove deletes only the selected procedural weld and preserves its source")


def test_save_reload(source, weld):
    activate(weld)
    props = bpy.context.scene.pws_props
    runtime.load_settings(weld, props)
    props.use_emission = True
    props.emission_strength = 2.4
    runtime.flush_updates()
    source_name, weld_name = source.name, weld.name
    expected_path = weld["pws_path"]
    expected_width = runtime.read_settings(weld)["width"]
    with tempfile.TemporaryDirectory(prefix="pws_integration_") as temporary:
        blend_path = str(Path(temporary) / "persistence.blend")
        bpy.ops.wm.save_as_mainfile(filepath=blend_path, check_existing=False)
        bpy.ops.wm.open_mainfile(filepath=blend_path, load_ui=False)
        restored = bpy.data.objects[weld_name]
        restored_source = bpy.data.objects[source_name]
        assert restored["pws_path"] == expected_path
        assert restored.pws_source_a == restored_source
        assert restored.parent == restored_source
        activate(restored)
        props = bpy.context.scene.pws_props
        runtime.load_settings(restored, props)
        close(props.width, expected_width)
        assert props.use_emission
        bsdf = restored.data.materials[0].node_tree.nodes["Weld metal"]
        assert bsdf.inputs.get("Emission") is not None
        close(bsdf.inputs["Emission Strength"].default_value, 2.4)
        props.width *= 1.1
        runtime.flush_updates()
        close(runtime.read_settings(restored)["width"], expected_width * 1.1)
        assert bpy.ops.pws.refresh_source() == {"FINISHED"}
    passed("Save/reopen preserves source references, editable path, settings and 3.6 emission")


def test_saved_edge_source_topology():
    data = bpy.data.meshes.new("Edge source geometry")
    data.from_pydata([(0, 0, 0), (0.06, 0, 0), (0.06, 0.06, 0), (0, 0.06, 0)], [], [(0, 1, 2, 3)])
    data.update()
    source = bpy.data.objects.new("Edge source", data)
    bpy.context.scene.collection.objects.link(source)
    activate(source)
    bpy.ops.pws.reset_settings()
    props = bpy.context.scene.pws_props
    with runtime.suspend_updates():
        props.source_mode = "SELECTED_EDGES"
        props.pattern_count = 10
        props.seam_samples = 40
        props.resolution = "DRAFT"
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    assert bpy.ops.pws.generate_weld() == {"FINISHED"}, props.status_text
    weld = bpy.context.active_object
    assert runtime.read_path(weld).closed
    assert len(json.loads(weld["pws_edge_keys"])) == 4
    data.vertices[2].co.z += 0.006
    data.update()
    bpy.context.view_layer.update()
    assert bpy.ops.pws.refresh_source() == {"FINISHED"}, props.status_text
    baseline = weld["pws_path"]
    before_mesh = mesh_coordinates(weld)

    bm = bmesh.new()
    try:
        bm.from_mesh(data)
        bm.verts.new((0.2, 0.1, 0.0))
        bm.to_mesh(data)
    finally:
        bm.free()
    data.update()
    source_geometry = tuple(tuple(v.co) for v in data.vertices)
    assert bpy.ops.pws.refresh_source() == {"CANCELLED"}
    assert props.status_error and "topology" in props.status_text.lower()
    assert weld["pws_path"] == baseline
    assert mesh_coordinates(weld) == before_mesh
    assert tuple(tuple(v.co) for v in data.vertices) == source_geometry
    passed("Saved edge loops refresh safely and reject changed source topology")


def main():
    assert bpy.app.version >= addon.bl_info["blender"], bpy.app.version_string
    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon.register()
    assert bpy.context.scene.pws_props.weld_style == "TIG"
    assert bpy.app.timers.is_registered(runtime._tick)
    passed("Complete package registers with the correct default preset")
    test_ui_api_contract()
    source, weld = test_full_baseline_and_refresh()
    _source_two, second, linked, material_linked = test_material_isolation(source, weld)
    test_selection_and_pending(weld, second)
    test_apply_and_remove(source, weld, linked, material_linked)
    test_saved_edge_source_topology()
    test_save_reload(source, weld)
    addon.unregister()
    assert not hasattr(bpy.types.Scene, "pws_props")
    assert not hasattr(bpy.types.Object, "pws_source_a")
    assert not bpy.app.timers.is_registered(runtime._tick)
    addon.register()
    addon.unregister()
    passed("Unregister and re-register cleanly remove timers, properties and panels")
    print("INTEGRATION RESULT: {} checks passed on Blender {}".format(len(PASSED), bpy.app.version_string), flush=True)


if __name__ == "__main__":
    main()
