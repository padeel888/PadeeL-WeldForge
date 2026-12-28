# SPDX-License-Identifier: GPL-3.0-or-later
"""Native Blender tests for portable presets and atomic multi-weld updates."""
import copy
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
from padeel_weldforge import runtime, user_presets, batch_edit
from padeel_weldforge.constants import SETTING_KEYS, MATERIAL_PRESETS
from padeel_weldforge.pathing import WeldPath

RESULTS = []
TEMP = tempfile.TemporaryDirectory(prefix="weldforge-presets-test-")
DIRECTORY = Path(TEMP.name)
user_presets.storage_path = lambda: DIRECTORY / "private_library.json"


def must_reject(function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except (ValueError, TypeError, OSError):
        return
    raise AssertionError("Invalid input was accepted")


def settings():
    props = bpy.context.scene.pws_props
    with runtime.suspend_updates():
        for key in SETTING_KEYS:
            props.property_unset(key)
        props.live_update = False
        props.auto_load = False
        props.auto_adjust = False
        props.resolution = "DRAFT"
        props.pattern_count = 10
        props.width = .02
        props.thickness = .006
    return props


def make_weld(width=.02, y=0.0):
    props = settings()
    with runtime.suspend_updates():
        props.width = width
    path = WeldPath([Vector((0,y,0)), Vector((.4,y,0))], [Vector((0,0,1)),Vector((0,0,1))], False, "Test")
    return runtime.create_weld(bpy.context, path, props, [], "CURVE")


def select(objects, active=None):
    for obj in bpy.context.selected_objects:
        obj.select_set(False)
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = active or objects[0]


def material_signature(obj):
    material = obj.data.materials[0]
    return [(n.name, [(s.name, list(s.default_value) if hasattr(s.default_value, '__len__') else s.default_value) for s in n.inputs if hasattr(s,"default_value")]) for n in material.node_tree.nodes]


def test_preset_roundtrip_and_conflicts():
    props = settings()
    saved = user_presets.save_preset("Knalpot Titanium", runtime.settings_from_props(props))
    user_presets.change_preset(saved["id"], favorite=True, name="Pipa Titanium")
    assert user_presets.get_preset(saved["id"])["favorite"]
    export = DIRECTORY / "portable.json"
    assert user_presets.export_presets(export, saved["id"]) == 1
    imported = user_presets.import_presets(export)[0]
    assert imported["id"] != saved["id"]
    assert imported["name"] == "Pipa Titanium (2)"
    assert imported["settings"] == saved["settings"]
    assert user_presets.get_preset(saved["id"])["name"] == "Pipa Titanium"
    user_presets.change_preset(imported["id"], delete=True)
    assert len(user_presets.read_library()) == 1
    payload = json.loads(export.read_text())
    assert payload["format"] == user_presets.FORMAT
    assert "source_mode" not in payload["presets"][0]["settings"]


def test_invalid_data_is_rejected_atomically():
    valid = json.loads((DIRECTORY / "portable.json").read_text())
    baseline = user_presets.storage_path().read_bytes()
    for key, bad in [("width", -1), ("width", float("nan")), ("width", True), ("weld_style", "DOES_NOT_EXIST"),
                     ("pattern_count", 12.5), ("weld_color", [1,0,0]), ("weld_color", [1,0,0,float("inf")]),
                     ("execute_python", "raise RuntimeError('unsafe')")]:
        document = copy.deepcopy(valid)
        document["presets"][0]["settings"][key] = bad
        path = DIRECTORY / "invalid.json"
        path.write_text(json.dumps(document))
        must_reject(user_presets.import_presets, path)
        assert user_presets.storage_path().read_bytes() == baseline
    for name in ("", "../escape", "x\\y", "x\nnewline", "x"*65):
        must_reject(user_presets.save_preset, name, valid["presets"][0]["settings"])
    for payload in ("[" * 1500 + "0" + "]" * 1500, "1" * 20000):
        hostile = DIRECTORY / "excessive.json"
        hostile.write_text(payload)
        must_reject(user_presets.import_presets, hostile)
        assert user_presets.storage_path().read_bytes() == baseline
    oversized = DIRECTORY / "oversized.json"
    oversized.write_bytes(b" " * (user_presets.MAX_BYTES + 1))
    must_reject(user_presets.import_presets, oversized)
    user_presets.storage_path().write_text("not JSON")
    must_reject(user_presets.save_preset, "new", valid["presets"][0]["settings"])
    assert user_presets.storage_path().read_text() == "not JSON"
    user_presets.storage_path().write_bytes(baseline)


def test_batch_groups_relative_and_sources():
    a, b = make_weld(.02, 0), make_weld(.04, .1)
    bpy.ops.mesh.primitive_plane_add(size=1)
    source = bpy.context.active_object
    select([a, b, source], a)
    props = bpy.context.scene.pws_props
    runtime.load_settings(a, props)
    before_a, before_b = runtime.read_settings(a), runtime.read_settings(b)
    with runtime.suspend_updates():
        props.material_preset = "TITANIUM_HEAT"
        props.weld_color = (.12,.2,.5,1)
        props.heat_tint = .9
    assert batch_edit.apply_batch(bpy.context, groups={"material"}, mode="ABSOLUTE", factor=1.0) == 2
    assert runtime.read_settings(a)["material_preset"] == "TITANIUM_HEAT"
    assert runtime.read_settings(b)["material_preset"] == "TITANIUM_HEAT"
    assert runtime.read_settings(a)["width"] == before_a["width"]
    assert runtime.read_settings(b)["width"] == before_b["width"]
    assert not source.get("pws_is_weld") and len(source.data.materials) == 0
    assert batch_edit.apply_batch(bpy.context, groups=set(), mode="SCALE", factor=1.5) == 2
    assert math.isclose(runtime.read_settings(a)["width"], before_a["width"]*1.5, rel_tol=1e-6)
    assert math.isclose(runtime.read_settings(b)["width"], before_b["width"]*1.5, rel_tol=1e-6)
    must_reject(batch_edit.apply_batch, bpy.context, groups=set(), mode="ABSOLUTE", factor=1.0)
    runtime.remove_weld(a); runtime.remove_weld(b)
    bpy.data.objects.remove(source, do_unlink=True)


def test_atomic_rollback_keeps_shared_mesh_and_material():
    a, b = make_weld(.02, 0), make_weld(.04, .1)
    # Linked duplicates must also preserve the original material graph.
    duplicate = a.copy()
    duplicate.data = a.data
    bpy.context.scene.collection.objects.link(duplicate)
    old_mesh_a, old_mesh_b = a.data, b.data
    before_a, before_b = dict(a.items()), dict(b.items())
    material_a, material_b = material_signature(a), material_signature(b)
    changes_a, changes_b = runtime.read_settings(a), runtime.read_settings(b)
    changes_a.update(width=.07, roughness=.8)
    changes_b.update(width=.09)
    original = runtime.rebuild_weld
    count = [0]
    def failing(obj, values, *args, **kwargs):
        count[0] += 1
        result = original(obj, values, *args, **kwargs)
        if count[0] == 2:
            raise ValueError("Injected second-target failure")
        return result
    runtime.rebuild_weld = failing
    try:
        must_reject(batch_edit.apply_settings_transaction, [(a,changes_a),(b,changes_b)])
    finally:
        runtime.rebuild_weld = original
    assert a.data == old_mesh_a and b.data == old_mesh_b
    assert a.data == duplicate.data
    assert a["pws_settings"] == before_a["pws_settings"]
    assert b["pws_settings"] == before_b["pws_settings"]
    assert material_signature(a) == material_a and material_signature(b) == material_b
    assert not old_mesh_a.use_fake_user and not old_mesh_b.use_fake_user
    runtime.remove_weld(duplicate); runtime.remove_weld(a); runtime.remove_weld(b)


def test_saved_preset_applies_to_real_geometry():
    obj = make_weld(.02)
    saved = user_presets.get_preset(user_presets.read_library()[0]["id"])
    updated = runtime.read_settings(obj)
    updated.update(saved["settings"])
    updated["width"] = .08
    before = obj.dimensions.y
    batch_edit.apply_settings_transaction([(obj,updated)])
    bpy.context.view_layer.update()
    assert obj.dimensions.y > before * 2
    assert math.isclose(runtime.read_settings(obj)["width"], .08, abs_tol=1e-6)
    runtime.remove_weld(obj)



def test_native_preset_operators_and_enum_favorites():
    obj = make_weld(.02)
    select([obj],obj)
    props = bpy.context.scene.pws_props
    runtime.load_settings(obj,props)
    with runtime.suspend_updates():
        props.width = .065
        props.preset_name = "Operator preset"
    assert bpy.ops.pws.preset_save() == {"FINISHED"}
    identifier = props.preset_choice
    assert identifier != "NONE"
    source_before = runtime.read_settings(obj)["source_mode"]
    with runtime.suspend_updates():
        props.width = .01
        props.source_mode = "TWO_OBJECTS"
    assert bpy.ops.pws.preset_load() == {"FINISHED"}
    assert runtime.read_settings(obj)["source_mode"] == source_before
    assert math.isclose(runtime.read_settings(obj)["width"],.065,rel_tol=1e-6)
    assert bpy.ops.pws.preset_favorite() == {"FINISHED"}
    props.preset_favorites_only = True
    items = user_presets.preset_items(props,bpy.context)
    assert identifier in {item[0] for item in items}
    props.preset_name = "Renamed operator preset"
    assert bpy.ops.pws.preset_rename() == {"FINISHED"}
    assert props.preset_choice == identifier
    export = DIRECTORY / "operator_export.json"
    assert bpy.ops.pws.preset_export(filepath=str(export),all_presets=False) == {"FINISHED"}
    assert bpy.ops.pws.preset_import(filepath=str(export)) == {"FINISHED"}
    assert props.preset_choice != identifier
    assert user_presets.get_preset(identifier)["name"] == "Renamed operator preset"
    assert bpy.ops.pws.preset_delete() == {"FINISHED"}
    assert props.preset_choice == "NONE"
    runtime.remove_weld(obj)


def test_rollback_restores_heat_zone_companions():
    from padeel_weldforge import heat_zone
    bpy.ops.mesh.primitive_plane_add(size=2)
    source = bpy.context.active_object
    props = settings()
    with runtime.suspend_updates():
        props.heat_zone_enabled = True
        props.heat_zone_width = .08
        props.heat_zone_strength = .8
    targets=[]
    for y in (-.1,.1):
        path=WeldPath([Vector((-.2,y,0)),Vector((.2,y,0))],[Vector((0,0,1)),Vector((0,0,1))],False,"Heat batch")
        targets.append(runtime.create_weld(bpy.context,path,props,[source],"DRAW"))
    def signature(obj):
        return [(len(h.data.vertices),[(tuple(v.co)) for v in h.data.vertices],len(h.data.materials),h.get("pws_heat_owner")) for h in heat_zone.heat_zone_objects(obj)]
    before=[signature(obj) for obj in targets]
    assert all(before)
    original=runtime.rebuild_weld
    count=[0]
    def failing(obj, values, *args, **kwargs):
        result=original(obj,values,*args,**kwargs)
        count[0]+=1
        if count[0]==2:
            raise ValueError("Injected failure after Heat Zone rebuild")
        return result
    changes=[]
    for obj in targets:
        value=runtime.read_settings(obj); value.update(heat_zone_width=.16,heat_zone_palette="PURPLE")
        changes.append((obj,value))
    runtime.rebuild_weld=failing
    try:
        must_reject(batch_edit.apply_settings_transaction,changes)
    finally:
        runtime.rebuild_weld=original
    assert [signature(obj) for obj in targets]==before
    for obj in targets:
        assert all(h.parent==obj for h in heat_zone.heat_zone_objects(obj))
        runtime.remove_weld(obj)
    bpy.data.objects.remove(source,do_unlink=True)


def test_legacy_fields_are_normalized_in_batch():
    obj=make_weld(.027)
    old=runtime.read_settings(obj)
    for key in list(old):
        if key.startswith(("density_","stitch","heat_zone_")) or key=="ripple_distance":
            old.pop(key)
    obj["pws_settings"]=json.dumps(old)
    select([obj],obj)
    batch_edit.apply_batch(bpy.context,groups=set(),mode="SCALE",factor=1.2)
    updated=runtime.read_settings(obj)
    assert math.isclose(updated["width"],old["width"]*1.2,rel_tol=1e-6)
    assert updated["density_mode"]=="COUNT" and not updated["heat_zone_enabled"]
    runtime.remove_weld(obj)


addon.register()
try:
    for test in (test_preset_roundtrip_and_conflicts, test_invalid_data_is_rejected_atomically,
                 test_batch_groups_relative_and_sources, test_atomic_rollback_keeps_shared_mesh_and_material,
                 test_saved_preset_applies_to_real_geometry, test_native_preset_operators_and_enum_favorites,
                 test_rollback_restores_heat_zone_companions, test_legacy_fields_are_normalized_in_batch):
        test()
        RESULTS.append({"name":test.__name__, "passed":True})
        print("PASS", test.__name__, flush=True)
    report = {"blender":bpy.app.version_string,"status":"passed","checks":RESULTS}
    (ROOT/"logs").mkdir(exist_ok=True)
    (ROOT/"logs"/("presets_batch_"+bpy.app.version_string.replace(" ","_")+".json")).write_text(json.dumps(report,indent=2)+"\n")
    print("PRESETS_BATCH_RESULT", bpy.app.version_string, len(RESULTS), "checks passed", flush=True)
finally:
    addon.unregister()
    TEMP.cleanup()
