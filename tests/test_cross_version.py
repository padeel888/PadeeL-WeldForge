"""Native Blender cross-version smoke checks; compatible with Python 3.7.

Run: blender --background --factory-startup --threads 2 --python-exit-code 1
     --python tests/test_cross_version.py

This tests real geometry, RNA, operators, source refresh and .blend persistence.
It does not simulate a physical mouse or assert graphics-driver compatibility.
"""

import ast
import json
import math
import sys
import tempfile
import traceback
from pathlib import Path
from types import SimpleNamespace

import bpy
import bmesh
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import padeel_weldforge as addon
from padeel_weldforge import runtime, ui, previews
from padeel_weldforge.pathing import WeldPath, path_length, extract_joint_paths
from padeel_weldforge.geometry import generate_weld_mesh
from padeel_weldforge.materials import build_weld_material
from padeel_weldforge.surface import SurfaceCache, make_draw_path, store_draw_reference


RESULTS = []


def activate(*objects):
    if bpy.context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    for obj in list(bpy.context.selected_objects):
        obj.select_set(False)
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0] if objects else None
    bpy.context.view_layer.update()


def settings(**kwargs):
    props = bpy.context.scene.pws_props
    with runtime.suspend_updates():
        for key in runtime.SETTING_KEYS:
            props.property_unset(key)
        props.resolution = "DRAFT"
        props.pattern_count = 8
        props.radial_segments = 8
        props.seam_samples = 32
        props.width = 0.035
        props.thickness = 0.011
        props.auto_adjust = False
        props.live_update = False
        for key, value in kwargs.items():
            setattr(props, key, value)
    return props


def curve(name="Curve source"):
    data = bpy.data.curves.new(name, "CURVE")
    data.dimensions = "3D"
    spline = data.splines.new("POLY")
    spline.points.add(2)
    for point, co in zip(spline.points, ((0, 0, 0, 1), (0.3, 0, 0, 1), (0.6, 0, 0, 1))):
        point.co = co
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def plane(name="Drawing source"):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], [], [(0, 1, 2, 3)])
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def test_rna():
    props = bpy.context.scene.pws_props
    assert props.weld_style == "TIG"
    assert len(previews.style_items()) == 10
    assert [item[0] for item in previews.style_items()][-2:] == ["SMOOTH_BEAD", "STACKED_DIMES"]
    assert [item[4] for item in previews.style_items()] == list(range(10))
    assert bpy.ops.pws.draw_weld.get_rna_type() is not None
    icons = bpy.types.UILayout.bl_rna.functions["label"].parameters["icon"].enum_items
    tree = ast.parse(Path(ui.__file__).read_text(encoding="utf8"))
    def literal(node):
        if isinstance(node, ast.Str):
            return node.s
        return getattr(node, "value", None)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        if node.func.attr in ("prop", "template_icon_view") and len(node.args) >= 2:
            name = literal(node.args[1])
            if isinstance(name, str):
                assert hasattr(props, name), name
        if node.func.attr == "operator" and node.args:
            identifier = literal(node.args[0])
            if isinstance(identifier, str) and "." in identifier:
                namespace, name = identifier.split(".", 1)
                getattr(getattr(bpy.ops, namespace), name).get_rna_type()
        for keyword in node.keywords:
            if keyword.arg == "icon":
                icon = literal(keyword.value)
                if isinstance(icon, str):
                    assert icon in icons, "Unknown UI icon: " + icon


def test_ten_styles_and_materials():
    props = settings()
    for style in ("MIG", "TIG", "STICK", "SPOT", "SEAM", "ROPE", "ZIGZAG", "BEAD", "SMOOTH_BEAD", "STACKED_DIMES"):
        for closed in (False, True):
            points = [Vector((0, 0, 0)), Vector((0.3, 0, 0)), Vector((0.3, 0.3, 0)), Vector((0, 0.3, 0))] if closed else [Vector((0, 0, 0)), Vector((0.6, 0, 0))]
            path = WeldPath(points, [Vector((0, 0, 1)) for _point in points], closed, "Style smoke")
            current = runtime.settings_from_props(props)
            current["weld_style"] = style
            current["use_emission"] = closed
            shape = SimpleNamespace(**current)
            mesh = generate_weld_mesh(path, shape, mesh_name="Smoke_" + style)
            assert len(mesh.vertices) > 20 and len(mesh.polygons) > 20
            assert "UVMap" in mesh.uv_layers and "PWS_Heat" in mesh.uv_layers
            bm = bmesh.new()
            bm.from_mesh(mesh)
            try:
                assert all(edge.is_manifold for edge in bm.edges), style
                # Old BMesh calc_volume has a different signed-volume
                # convention. Compute the orientation from Blender's actual
                # tessellated mesh with the same formula on every version.
                mesh.calc_loop_triangles()
                volume = sum(
                    mesh.vertices[triangle.vertices[0]].co.dot(
                        mesh.vertices[triangle.vertices[1]].co.cross(
                            mesh.vertices[triangle.vertices[2]].co
                        )
                    ) / 6.0
                    for triangle in mesh.loop_triangles
                )
                assert volume > 0, (style, closed, volume)
            finally:
                bm.free()
            material = build_weld_material(shape, name="Smoke_" + style)
            assert material.use_nodes and material.get("pws_material")
            assert any(node.type == "BSDF_PRINCIPLED" for node in material.node_tree.nodes)
            bpy.data.meshes.remove(mesh)
            bpy.data.materials.remove(material)


def test_curve_operators():
    source = curve()
    activate(source)
    props = settings(source_mode="CURVE")
    assert bpy.ops.pws.generate_weld() == {"FINISHED"}
    weld = bpy.context.active_object
    assert weld.pws_source_a == source and weld.get("pws_is_weld")
    baseline = weld["pws_path"]
    before = path_length(runtime.read_path(weld))
    props.width *= 1.5
    props.length_scale = 0.5
    assert bpy.ops.pws.update_weld() == {"FINISHED"}
    assert weld["pws_path"] == baseline
    assert abs(path_length(runtime.effective_path(weld, runtime.read_settings(weld))) - before * 0.5) < 1e-5
    source.data.splines[0].points[-1].co.x += 0.3
    bpy.context.view_layer.update()
    assert bpy.ops.pws.refresh_source() == {"FINISHED"}
    assert path_length(runtime.read_path(weld)) > before
    assert bpy.ops.pws.export_path() == {"FINISHED"}
    assert bpy.context.active_object.type == "CURVE"
    activate(weld)
    assert bpy.ops.pws.apply_weld() == {"FINISHED"}
    assert not weld.get("pws_is_weld") and len(weld.data.vertices) > 20
    activate(source)
    settings(source_mode="CURVE")
    assert bpy.ops.pws.generate_weld() == {"FINISHED"}
    remove_name = bpy.context.active_object.name
    assert bpy.ops.pws.remove_weld() == {"FINISHED"}
    assert remove_name not in bpy.data.objects and source.name in bpy.data.objects


def test_edges():
    source = plane("Edge source")
    source.location.x = 3
    activate(source)
    settings(source_mode="SELECTED_EDGES")
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    assert bpy.ops.pws.generate_weld() == {"FINISHED"}
    weld = bpy.context.active_object
    assert runtime.read_path(weld).closed
    assert bpy.ops.pws.refresh_source() == {"FINISHED"}
    runtime.remove_weld(weld)


def test_joint():
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(5, 0, -0.05))
    a = bpy.context.object
    for vertex in a.data.vertices:
        vertex.co.z *= 0.1
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.15, depth=0.4, location=(5, 0, 0.05))
    b = bpy.context.object
    bpy.context.view_layer.update()
    paths = extract_joint_paths(a, b, threshold=0.005, sample_count=32)
    assert paths and any(path.closed for path in paths)
    activate(a, b)
    settings(source_mode="TWO_OBJECTS", seam_selection="LONGEST")
    assert bpy.ops.pws.generate_weld() == {"FINISHED"}
    weld = bpy.context.active_object
    assert weld.pws_source_a in (a, b) and weld.pws_source_b in (a, b)
    assert bpy.ops.pws.refresh_source() == {"FINISHED"}


def test_surface_and_persistence():
    source = plane("Persistent drawing source")
    solid = source.modifiers.new("Evaluated source", "SOLIDIFY")
    solid.thickness = 0.02
    source.scale = (1.5, 0.75, 1)
    activate(source)
    props = settings()
    cache = SurfaceCache([source], bpy.context.evaluated_depsgraph_get())
    assert cache.sources == [source], cache.errors
    hits = [cache.ray_cast(Vector((x, 0.15 * math.sin(x * 5), 2)), Vector((0, 0, -1))) for x in (-0.4, -0.2, 0, 0.2, 0.4)]
    assert all(hit is not None for hit in hits)
    assert all(abs(hit.location.z) < 1e-4 and abs(hit.distance - 2.0) < 1e-4 for hit in hits)
    path = make_draw_path([hit.location for hit in hits], [hit.normal for hit in hits], source, cache, samples=32)
    weld = runtime.create_weld(bpy.context, path, props, [source], "DRAW")
    store_draw_reference(weld, path, source)
    activate(weld)
    reference = weld["pws_draw_reference"]
    for vertex in source.data.vertices:
        vertex.co.z += 0.005
    source.data.update()
    bpy.context.view_layer.update()
    assert bpy.ops.pws.refresh_source() == {"FINISHED"}
    assert weld["pws_draw_reference"] == reference
    name, source_name = weld.name, source.name
    runtime.load_settings(weld, props)
    with tempfile.TemporaryDirectory() as temp:
        filename = str(Path(temp) / "weldforge_roundtrip.blend")
        bpy.ops.wm.save_as_mainfile(filepath=filename, compress=True)
        bpy.ops.wm.open_mainfile(filepath=filename)
        restored = bpy.data.objects[name]
        activate(restored)
        assert restored.get("pws_source_mode") == "DRAW"
        assert restored.pws_source_a == bpy.data.objects[source_name]
        assert restored["pws_draw_reference"] == reference
        assert bpy.ops.pws.refresh_source() == {"FINISHED"}


def run_case(name, function):
    try:
        function()
        RESULTS.append({"name": name, "status": "passed"})
        print("PASS", name, flush=True)
    except Exception as exc:
        details = traceback.format_exc()
        RESULTS.append({"name": name, "status": "failed", "error": str(exc), "traceback": details})
        print("FAIL", name, details, flush=True)
        if bpy.context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon.register()
    for name, function in (
        ("registration_rna", test_rna),
        ("ten_styles_open_closed_and_materials", test_ten_styles_and_materials),
        ("curve_generate_update_refresh_export_apply_remove", test_curve_operators),
        ("selected_edges_generate_refresh", test_edges),
        ("joint_detect_generate_refresh", test_joint),
        ("surface_draw_reference_refresh_save_reopen", test_surface_and_persistence),
    ):
        run_case(name, function)
    addon.unregister()
    assert not hasattr(bpy.types.Scene, "pws_props")
    addon.register()
    addon.unregister()
    RESULTS.append({"name": "unregister_reregister", "status": "passed"})
    result = {"blender": bpy.app.version_string, "python": sys.version, "tests": RESULTS}
    logs = ROOT / "logs"
    logs.mkdir(exist_ok=True)
    output = logs / ("matrix_" + bpy.app.version_string.replace(" ", "_") + ".json")
    output.write_text(json.dumps(result, indent=2), encoding="utf8")
    failures = [item for item in RESULTS if item["status"] != "passed"]
    print("MATRIX_RESULT", bpy.app.version_string, len(RESULTS) - len(failures), "passed;", len(failures), "failed", flush=True)
    if failures:
        raise AssertionError("Cross-version smoke failures: " + ", ".join(item["name"] for item in failures))


if __name__ == "__main__":
    main()
