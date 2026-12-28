# SPDX-License-Identifier: GPL-3.0-or-later
"""Open the 2.82 demo in another Blender and exercise real stored weld edits.

This checks the exported example, not a copy of the generation formulas.
It never saves changes back to the example file.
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
source = Path(args[0]) if args else ROOT / "preview" / "PadeeL-WeldForge_New_Styles_Blender_2.82.blend"
bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False)


def coordinates(mesh):
    values = array("f", [0]) * (len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", values)
    return hashlib.sha256(values.tobytes()).hexdigest()


welds = [obj for obj in bpy.data.objects if obj.get("pws_is_weld")]
assert len(welds) == 8, "The demo must retain all eight real editable examples."
checks = []
for obj in welds:
    settings = runtime.read_settings(obj)
    assert settings["weld_style"] in {"SMOOTH_BEAD", "STACKED_DIMES"}
    assert obj.pws_source_a is not None and obj.pws_source_a.type == "CURVE"
    assert obj.pws_source_a.name in bpy.data.objects
    assert settings["material_preset"] == "POLISHED_STEEL"
    path = runtime.read_path(obj)
    assert len(path.points) == len(path.normals) >= 65
    if "thumbnail" not in obj.name:
        expected = 32 if settings["weld_style"] == "SMOOTH_BEAD" else 144
        assert settings["pattern_count"] == expected
        assert path.closed
    checks.append({"object": obj.name, "settings_loaded": True,
                   "curve_source_restored": True, "normal_count": len(path.normals)})

for style in ("SMOOTH_BEAD", "STACKED_DIMES"):
    obj = next(obj for obj in welds if obj.name == {"SMOOTH_BEAD": "Smooth Bead", "STACKED_DIMES": "Stacked Dimes"}[style] + " | editable weld")
    settings = runtime.read_settings(obj)
    before_vertices, before_polygons = len(obj.data.vertices), len(obj.data.polygons)
    runtime.rebuild_weld(obj, settings)
    assert len(obj.data.vertices) == before_vertices
    assert len(obj.data.polygons) == before_polygons
    restored_digest = coordinates(obj.data)
    edited = dict(settings)
    edited["width"] *= 1.12
    edited["pattern_count"] += 4
    runtime.rebuild_weld(obj, edited)
    assert coordinates(obj.data) != restored_digest, "A parameter edit must change the real mesh."
    assert runtime.read_settings(obj)["pattern_count"] == edited["pattern_count"]
    runtime.rebuild_weld(obj, settings)
    assert coordinates(obj.data) == restored_digest, "Restoring settings must restore the same geometry."
    checks.append({"style": style, "regenerate_from_saved_path": True,
                   "edit_width_and_repeat_count": True, "restore_deterministic_geometry": True,
                   "vertices": before_vertices, "polygons": before_polygons})

version = "%d.%d" % bpy.app.version[:2]
report = {"blender": bpy.app.version_string, "source": source.name,
          "passed": True, "editable_welds": len(welds), "checks": checks,
          "source_file_modified": False}
destination = ROOT / "preview" / ("demo_verification_" + version + ".json")
destination.write_text(json.dumps(report, indent=2), encoding="utf-8")
print("REFERENCE_DEMO_VERIFIED", json.dumps({"blender": version, "welds": len(welds), "passed": True}), flush=True)
