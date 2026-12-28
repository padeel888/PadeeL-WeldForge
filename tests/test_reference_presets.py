"""Preset migration and user-setting persistence in real Blender, Python 3.7+.

Run with --background --factory-startup --python-exit-code 1 --python this_file.
Geometry and shading are covered separately by the cross-version smoke suite.
"""

import json
import math
import sys
import tempfile
import traceback
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import padeel_weldforge as addon
from padeel_weldforge import previews, runtime


LEGACY_STYLES = ("MIG", "TIG", "STICK", "SPOT", "SEAM", "ROPE", "ZIGZAG", "BEAD")
NEW_STYLES = ("SMOOTH_BEAD", "STACKED_DIMES")
LEGACY_FINISHES = ("RAW_METAL", "STAINLESS_STEEL", "DARK_STEEL", "BURNT_METAL", "INDUSTRIAL_WELD")
RESULTS = []


def close(actual, expected):
    assert math.isclose(actual, expected, rel_tol=1e-6, abs_tol=1e-7), (actual, expected)


def test_style_choice_preserves_scale_and_material():
    props = bpy.context.scene.pws_props
    assert props.weld_style == "TIG"
    with runtime.suspend_updates():
        props.width = 0.037
        props.thickness = 0.0085
        props.length_scale = 0.78
        props.normal_offset = 0.0013
        props.roll = 0.49
        props.seed = 227
        props.radial_segments = 24
        props.taper_start = 0.12
        props.taper_end = 0.06
        props.material_preset = "DARK_STEEL"
        props.weld_color = (0.21, 0.31, 0.41, 1.0)
        props.roughness = 0.37
        props.heat_tint = 0.42
        props.bump_strength = 0.61
        props.use_emission = True
    before = runtime.settings_from_props(props)
    changed_keys = {"weld_style", "randomness", "bead_profile", "pattern_count", "spacing"}
    shapes = []
    for style in NEW_STYLES:
        props.weld_style = style
        after = runtime.settings_from_props(props)
        assert all(after[key] == before[key] for key in before if key not in changed_keys)
        shapes.append((props.pattern_count / props.spacing, props.bead_profile, props.randomness))
    # The first reference has sparse soft lobes, the second a dense crisp stack.
    assert (shapes[0][0], shapes[1][0]) == (32.0, 144.0)
    assert shapes[0][1] < shapes[1][1]
    assert shapes[0][2] > shapes[1][2]


def test_polished_finish_is_explicit_and_legacy_finishes_are_unchanged():
    props = bpy.context.scene.pws_props
    style = props.weld_style
    width, height = props.width, props.thickness
    props.material_preset = "POLISHED_STEEL"
    assert props.weld_style == style
    assert (props.width, props.thickness) == (width, height)
    close(props.metallic, 1.0)
    close(props.roughness, 0.17)
    close(props.heat_tint, 0.0)
    close(props.bump_strength, 0.02)
    assert not props.use_emission
    color = tuple(props.weld_color)
    close(color[0], color[1])
    close(color[1], color[2])
    for finish in LEGACY_FINISHES:
        props.bump_strength = 0.61
        props.use_emission = True
        props.material_preset = finish
        close(props.bump_strength, 0.61)
        assert props.use_emission, "Existing finishes must retain the user's glow setting"


def test_blend_roundtrip_preserves_numeric_ids_and_custom_new_styles():
    # Simulate enum integers saved by v1.0.1 instead of assigning today's labels.
    for index, identifier in enumerate(LEGACY_STYLES + NEW_STYLES):
        scene = bpy.data.scenes.new("WF_Style_" + str(index))
        scene.pws_props["weld_style"] = index
        assert scene.pws_props.weld_style == identifier
    for index, identifier in enumerate(LEGACY_FINISHES + ("POLISHED_STEEL",)):
        scene = bpy.data.scenes.new("WF_Finish_" + str(index))
        scene.pws_props["material_preset"] = index
        assert scene.pws_props.material_preset == identifier

    saved = {}
    for index, style in enumerate(NEW_STYLES):
        props = bpy.context.scene.pws_props
        props.weld_style = style
        props.material_preset = "POLISHED_STEEL"
        with runtime.suspend_updates():
            # These edits deliberately differ from the one-click preset values.
            props.pattern_count = 53 + 64 * index
            props.spacing = 0.87 + 0.22 * index
            props.bead_profile = 0.48 + 0.34 * index
            props.roughness = 0.23
        obj = bpy.data.objects.new("Saved_" + style, bpy.data.meshes.new("Saved settings"))
        bpy.context.scene.collection.objects.link(obj)
        settings = runtime.settings_from_props(props)
        runtime.save_settings(obj, settings)
        saved[obj.name] = settings

    with tempfile.TemporaryDirectory() as temp:
        filename = str(Path(temp) / "reference_presets.blend")
        bpy.ops.wm.save_as_mainfile(filepath=filename, compress=True)
        bpy.ops.wm.open_mainfile(filepath=filename)
        for index, identifier in enumerate(LEGACY_STYLES + NEW_STYLES):
            assert bpy.data.scenes["WF_Style_" + str(index)].pws_props.weld_style == identifier
        for index, identifier in enumerate(LEGACY_FINISHES + ("POLISHED_STEEL",)):
            assert bpy.data.scenes["WF_Finish_" + str(index)].pws_props.material_preset == identifier
        props = bpy.context.scene.pws_props
        for name, expected in saved.items():
            obj = bpy.data.objects[name]
            assert runtime.read_settings(obj) == expected
            runtime.load_settings(obj, props)
            assert runtime.settings_from_props(props) == expected, "Loading must not reapply preset defaults"


def test_unregister_reregister_retains_values_and_new_scene_default():
    addon.unregister()
    assert not hasattr(bpy.types.Scene, "pws_props")
    addon.register()
    assert [item[0] for item in previews.style_items()] == list(LEGACY_STYLES + NEW_STYLES)
    assert [item[4] for item in previews.style_items()] == list(range(10))
    for index, identifier in enumerate(LEGACY_STYLES + NEW_STYLES):
        assert bpy.data.scenes["WF_Style_" + str(index)].pws_props.weld_style == identifier
    scene = bpy.data.scenes.new("New scene after re-register")
    assert scene.pws_props.weld_style == "TIG"


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon.register()
    for function in (
        test_style_choice_preserves_scale_and_material,
        test_polished_finish_is_explicit_and_legacy_finishes_are_unchanged,
        test_blend_roundtrip_preserves_numeric_ids_and_custom_new_styles,
        test_unregister_reregister_retains_values_and_new_scene_default,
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
    logs = ROOT / "logs"
    logs.mkdir(exist_ok=True)
    result = {"blender": bpy.app.version_string, "python": sys.version, "tests": RESULTS}
    (logs / ("reference_presets_" + bpy.app.version_string.replace(" ", "_") + ".json")).write_text(json.dumps(result, indent=2), encoding="utf8")
    failures = [item for item in RESULTS if item["status"] != "passed"]
    print("REFERENCE_PRESETS_RESULT", bpy.app.version_string, len(RESULTS) - len(failures), "passed;", len(failures), "failed", flush=True)
    if failures:
        raise AssertionError("Reference preset persistence checks failed")


if __name__ == "__main__":
    main()
