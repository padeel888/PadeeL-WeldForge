# SPDX-License-Identifier: GPL-3.0-or-later
"""Open the titanium demo, edit actual saved materials and weld parameters.

Run this in a separate Blender process. The source .blend is never overwritten.
"""

from array import array
import hashlib
import json
from pathlib import Path
import sys

import bpy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import padeel_weldforge as addon
from padeel_weldforge import runtime

addon.register()
args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
source = Path(args[0]) if args else ROOT / "preview" / "PadeeL-WeldForge_Titanium_Blender_2.82.blend"
before_file = hashlib.sha256(source.read_bytes()).hexdigest()
bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False)


def geometry_signature(mesh):
    values = array("f", [0]) * (len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", values)
    return hashlib.sha256(values.tobytes()).hexdigest()


def close(actual, expected):
    assert abs(actual - expected) < 1e-5, (actual, expected)


welds = sorted((obj for obj in bpy.data.objects if obj.get("pws_is_weld")), key=lambda obj: obj.name)
assert len(welds) == 4
checks = []
for obj in welds:
    settings = runtime.read_settings(obj)
    assert settings["weld_style"] == "STACKED_DIMES"
    assert settings["material_preset"] == "TITANIUM_HEAT"
    close(settings["titanium_band_width"], 1.0)
    close(settings["titanium_variation"], 0.12)
    assert obj.pws_source_a is not None and obj.pws_source_a.type == "CURVE"
    assert obj.pws_source_b is not None and obj.pws_source_b.type == "MESH"
    path = runtime.read_path(obj)
    assert path.closed and len(path.points) == len(path.normals) == 384
    assert settings["pattern_count"] == 144
    assert obj.data.materials[0]["pws_material_preset"] == "TITANIUM_HEAT"
    assert "Titanium gold violet cobalt cyan" in obj.data.materials[0].node_tree.nodes
    checks.append({"object": obj.name, "stored_material_and_controls": True,
                   "source_curve_and_pipe": True, "closed_path_normals": len(path.normals)})

for obj in (welds[0], welds[-1]):
    original = runtime.read_settings(obj)
    runtime.rebuild_weld(obj, original)
    baseline = geometry_signature(obj.data)
    nodes = obj.data.materials[0].node_tree.nodes
    assert "Titanium heat amount" in nodes
    material_edit = dict(original)
    material_edit.update(heat_tint=0.35, titanium_band_width=1.35, titanium_variation=0.48)
    runtime.rebuild_weld(obj, material_edit, only_material=True)
    assert geometry_signature(obj.data) == baseline
    nodes = obj.data.materials[0].node_tree.nodes
    close(nodes["Titanium heat amount"].inputs[0].default_value, 0.35)
    close(nodes["Titanium band width"].inputs[1].default_value, 1.35)
    close(nodes["Titanium variation amount"].inputs[1].default_value, 0.48 * 0.18)
    assert runtime.read_settings(obj)["material_preset"] == "TITANIUM_HEAT"
    shape_edit = dict(original)
    shape_edit["width"] *= 1.12
    shape_edit["pattern_count"] += 4
    runtime.rebuild_weld(obj, shape_edit)
    assert geometry_signature(obj.data) != baseline
    runtime.rebuild_weld(obj, original)
    assert geometry_signature(obj.data) == baseline
    nodes = obj.data.materials[0].node_tree.nodes
    close(nodes["Titanium heat amount"].inputs[0].default_value, original["heat_tint"])
    checks.append({"object": obj.name, "regenerate_saved_path": True,
                   "edit_titanium_controls_without_changing_mesh": True,
                   "edit_width_and_density_changes_mesh": True,
                   "restore_deterministic_geometry_and_material": True})

assert hashlib.sha256(source.read_bytes()).hexdigest() == before_file
version = "%d.%d" % bpy.app.version[:2]
report = {"blender": bpy.app.version_string, "source": source.name, "passed": True,
          "editable_welds": len(welds), "checks": checks,
          "source_file_modified": False, "source_sha256": before_file}
(ROOT / "preview" / ("titanium_demo_verification_" + version + ".json")).write_text(json.dumps(report, indent=2), encoding="utf-8")
print("TITANIUM_DEMO_VERIFIED", json.dumps({"blender": bpy.app.version_string, "welds": len(welds), "passed": True}), flush=True)
