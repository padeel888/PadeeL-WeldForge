# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify titanium finish and existing materials in native Blender, Python 3.7+.

Run with Blender --background --factory-startup --python-exit-code 1 --python
this_file. Optional legacy graph comparison:
  -- --legacy-materials /path/to/v1.1.0/padeel_weldforge/materials.py
"""

import importlib.util
import json
import math
from pathlib import Path
import sys
import tempfile
import traceback

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import padeel_weldforge as addon
from padeel_weldforge import runtime
from padeel_weldforge.constants import MATERIAL_ITEMS, MATERIAL_KEYS, MATERIAL_PRESETS, SETTING_KEYS
from padeel_weldforge.materials import build_weld_material
from padeel_weldforge.pathing import WeldPath


OLD_FINISHES = ("RAW_METAL", "STAINLESS_STEEL", "DARK_STEEL", "BURNT_METAL", "INDUSTRIAL_WELD", "POLISHED_STEEL")
NEW_KEYS = ("titanium_band_width", "titanium_variation")
RESULTS = []
LEGACY_COMPARISONS = []


def close(a, b):
    assert math.isclose(float(a), float(b), rel_tol=1e-6, abs_tol=1e-7), (a, b)


def material_props(finish="TITANIUM_HEAT"):
    props = bpy.context.scene.pws_props
    with runtime.suspend_updates():
        for key in SETTING_KEYS:
            props.property_unset(key)
        props.live_update = False
        props.auto_load = False
        props.auto_adjust = False
        props.resolution = "DRAFT"
        props.pattern_count = 12
        props.width = 0.035
        props.thickness = 0.011
        props.material_preset = finish
        for key, value in MATERIAL_PRESETS[finish].items():
            if key == "name":
                continue
            setattr(props, "weld_color" if key == "color" else key, value)
    return props


def value_signature(value):
    if isinstance(value, (str, int, float, bool)):
        return value
    try:
        return tuple(value)
    except TypeError:
        return str(value)


def graph_signature(material):
    nodes = []
    for node in material.node_tree.nodes:
        settings = {}
        for key in ("operation", "blend_type", "uv_map", "noise_dimensions", "distribution", "space", "vector_type", "clamp", "use_clamp"):
            if hasattr(node, key):
                settings[key] = value_signature(getattr(node, key))
        if hasattr(node, "color_ramp"):
            settings["ramp"] = (node.color_ramp.interpolation, [(e.position, tuple(e.color)) for e in node.color_ramp.elements])
        inputs = [(s.identifier, value_signature(s.default_value)) for s in node.inputs if hasattr(s, "default_value")]
        nodes.append((node.name, node.bl_idname, settings, inputs))
    links = sorted((l.from_node.name, l.from_socket.identifier, l.to_node.name, l.to_socket.identifier) for l in material.node_tree.links)
    return nodes, links


def emission_strength(material):
    node = material.node_tree.nodes["Titanium metal"]
    socket = node.inputs.get("Emission Strength")
    return socket.default_value if socket is not None else material.node_tree.nodes["Hot titanium glow"].inputs["Strength"].default_value


def test_enum_preset_and_existing_defaults():
    props = bpy.context.scene.pws_props
    assert props.material_preset == "STAINLESS_STEEL"
    assert [item[0] for item in MATERIAL_ITEMS] == list(OLD_FINISHES) + ["TITANIUM_HEAT"]
    for index, finish in enumerate(OLD_FINISHES + ("TITANIUM_HEAT",)):
        props["material_preset"] = index
        assert props.material_preset == finish
    assert all(key in SETTING_KEYS and key in MATERIAL_KEYS for key in NEW_KEYS)
    with runtime.suspend_updates():
        props.material_preset = "POLISHED_STEEL"
        props.titanium_band_width = 1.7
        props.titanium_variation = 0.7
        props.use_emission = True
        props.width = 0.055
        props.thickness = 0.016
        props.weld_style = "STACKED_DIMES"
    before = (props.width, props.thickness, props.weld_style)
    props.material_preset = "TITANIUM_HEAT"
    assert before == (props.width, props.thickness, props.weld_style)
    for key in ("metallic", "roughness", "heat_tint", "bump_strength") + NEW_KEYS:
        close(getattr(props, key), MATERIAL_PRESETS["TITANIUM_HEAT"][key])
    assert not props.use_emission


def test_shader_controls_and_nonemissive_heat():
    props = material_props()
    material = build_weld_material(props, name="Titanium controls")
    nodes = material.node_tree.nodes
    assert material["pws_material_preset"] == "TITANIUM_HEAT"
    assert material["pws_material_version"] == 3
    assert nodes["Titanium lateral UV"].uv_map == "PWS_Heat"
    assert not any(node.type == "TEX_IMAGE" for node in nodes)
    close(nodes["Titanium heat amount"].inputs["Fac"].default_value, 0.92)
    close(emission_strength(material), 0.0)
    # Both long-wave color variation and fine grain share cyclic UV embedding.
    for name in ("Slow variation along seam", "Directional fine grain"):
        assert nodes[name].inputs[0].links[0].from_node.name == "Seamless titanium coordinates"
    assert nodes["Periodic seam phase"].operation == "MULTIPLY"
    close(nodes["Periodic seam phase"].inputs[1].default_value, math.tau)
    before = graph_signature(material)
    with runtime.suspend_updates():
        props.titanium_band_width = 0.65
        props.titanium_variation = 0.73
        props.heat_tint = 0.0
        props.roughness = 0.34
        props.bump_strength = 0.11
    material = build_weld_material(props, material, "Titanium controls")
    nodes = material.node_tree.nodes
    assert graph_signature(material) != before
    close(nodes["Titanium band width"].inputs[1].default_value, 0.65)
    close(nodes["Titanium variation amount"].inputs[1].default_value, 0.73 * 0.18)
    close(nodes["Titanium heat amount"].inputs["Fac"].default_value, 0.0)
    assert tuple(nodes["Titanium heat amount"].inputs["Color1"].default_value) == tuple(props.weld_color)
    close(nodes["Titanium roughness variation"].inputs["To Min"].default_value, 0.315)
    close(nodes["Titanium microscopic brushing"].inputs["Strength"].default_value, 0.11)
    # Glow remains an explicit independent control; selecting titanium turned it off.
    for enabled, expected in ((True, 2.75), (False, 0.0)):
        with runtime.suspend_updates():
            props.use_emission = enabled
            props.emission_strength = 2.75
        material = build_weld_material(props, material, "Titanium controls")
        close(emission_strength(material), expected)
    bpy.data.materials.remove(material)


def test_six_legacy_finish_graphs():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    legacy_path = None
    if "--legacy-materials" in args:
        legacy_path = Path(args[args.index("--legacy-materials") + 1])
        assert legacy_path.is_file(), legacy_path
    legacy = None
    if legacy_path:
        spec = importlib.util.spec_from_file_location("wf_legacy_materials", str(legacy_path))
        legacy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(legacy)
    for finish in OLD_FINISHES:
        props = material_props(finish)
        props.titanium_band_width = 0.4
        props.titanium_variation = 0.9
        current = build_weld_material(props, name="Current " + finish)
        assert current["pws_material_version"] == 2
        assert "Titanium metal" not in current.node_tree.nodes
        if legacy:
            baseline = legacy.build_weld_material(props, name="Baseline " + finish)
            assert graph_signature(current) == graph_signature(baseline), finish
            assert tuple(current.diffuse_color) == tuple(baseline.diffuse_color)
            close(current.metallic, baseline.metallic)
            close(current.roughness, baseline.roughness)
            bpy.data.materials.remove(baseline)
            LEGACY_COMPARISONS.append(finish)
        bpy.data.materials.remove(current)


def test_owned_and_shared_material_isolation():
    props = material_props()
    protected = bpy.data.materials.new("User supplied material")
    protected.use_nodes = True
    before = graph_signature(protected)
    owned = build_weld_material(props, protected, "Owned titanium")
    assert owned != protected
    assert graph_signature(protected) == before
    objects = []
    for index in range(2):
        mesh = bpy.data.meshes.new("Shared titanium mesh " + str(index))
        obj = bpy.data.objects.new("Shared titanium object " + str(index), mesh)
        bpy.context.scene.collection.objects.link(obj)
        obj.data.materials.append(owned)
        objects.append(obj)
    before = graph_signature(owned)
    props.heat_tint = 0.3
    independent = build_weld_material(props, owned, "Independent titanium")
    assert independent != owned
    assert graph_signature(owned) == before
    assert objects[1].data.materials[0] == owned
    for obj in objects:
        mesh = obj.data
        bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.meshes.remove(mesh)
    for mat in (protected, owned, independent):
        bpy.data.materials.remove(mat)


def test_material_updates_and_file_roundtrip():
    props = material_props()
    points = [Vector((0, 0, 0)), Vector((0.3, 0, 0)), Vector((0.6, 0, 0))]
    normals = [Vector((0, 0, 1)) for _ in points]
    obj = runtime.create_weld(bpy.context, WeldPath(points, normals, False, "Titanium sample"), props, [], "CURVE")
    mesh = obj.data
    coordinates = [tuple(v.co) for v in mesh.vertices]
    with runtime.suspend_updates():
        props.titanium_band_width = 1.36
        props.titanium_variation = 0.42
    settings = runtime.settings_from_props(props)
    runtime.rebuild_weld(obj, settings, only_material=True)
    assert obj.data == mesh
    assert [tuple(v.co) for v in obj.data.vertices] == coordinates
    assert runtime.read_settings(obj) == settings
    name = obj.name
    # Old settings omit the two new fields and restore their RNA defaults.
    old = dict(settings)
    for key in NEW_KEYS:
        old.pop(key)
    old["material_preset"] = "POLISHED_STEEL"
    runtime.save_settings(obj, old)
    runtime.load_settings(obj, props)
    close(props.titanium_band_width, 1.0)
    close(props.titanium_variation, 0.12)
    runtime.save_settings(obj, settings)
    runtime.load_settings(obj, props)
    with tempfile.TemporaryDirectory() as directory:
        path = str(Path(directory) / "titanium_roundtrip.blend")
        bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)
        bpy.ops.wm.open_mainfile(filepath=path)
        obj = bpy.data.objects[name]
        assert runtime.read_settings(obj) == settings
        props = bpy.context.scene.pws_props
        runtime.load_settings(obj, props)
        assert props.material_preset == "TITANIUM_HEAT"
        close(props.titanium_band_width, 1.36)
        close(props.titanium_variation, 0.42)
        material = obj.data.materials[0]
        assert material["pws_material_preset"] == "TITANIUM_HEAT"
        close(material.node_tree.nodes["Titanium band width"].inputs[1].default_value, 1.36)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon.register()
    for function in (
        test_enum_preset_and_existing_defaults,
        test_shader_controls_and_nonemissive_heat,
        test_six_legacy_finish_graphs,
        test_owned_and_shared_material_isolation,
        test_material_updates_and_file_roundtrip,
    ):
        try:
            function()
            RESULTS.append({"name": function.__name__, "status": "passed"})
            print("PASS", function.__name__, flush=True)
        except Exception as exc:
            details = traceback.format_exc()
            RESULTS.append({"name": function.__name__, "status": "failed", "error": str(exc), "traceback": details})
            print("FAIL", function.__name__, details, flush=True)
    addon.unregister()
    output = ROOT / "logs" / ("titanium_material_" + bpy.app.version_string.replace(" ", "_") + ".json")
    output.parent.mkdir(exist_ok=True)
    result = {"blender": bpy.app.version_string, "tests": RESULTS, "legacy_graphs_compared": LEGACY_COMPARISONS}
    output.write_text(json.dumps(result, indent=2), encoding="utf8")
    failed = [item for item in RESULTS if item["status"] != "passed"]
    print("TITANIUM_MATERIAL_RESULT", bpy.app.version_string, len(RESULTS) - len(failed), "passed;", len(failed), "failed", flush=True)
    if failed:
        raise AssertionError("Titanium material tests failed")


if __name__ == "__main__":
    main()
