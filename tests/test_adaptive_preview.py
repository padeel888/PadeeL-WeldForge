# SPDX-License-Identifier: GPL-3.0-or-later
"""Native Blender verification of reversible, automatically finalized previews."""
import json
import math
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace

import bpy
from mathutils import Vector

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import padeel_weldforge as addon
from padeel_weldforge import runtime, adaptive_preview
from padeel_weldforge.constants import SETTING_KEYS
from padeel_weldforge.pathing import WeldPath
RESULTS=[]


def make_weld():
    props=bpy.context.scene.pws_props
    with runtime.suspend_updates():
        for key in SETTING_KEYS:
            props.property_unset(key)
        props.live_update=False; props.auto_load=False; props.auto_adjust=False
        props.width=.02; props.thickness=.006
        props.resolution="HIGH"; props.pattern_count=12; props.radial_segments=24
        props.subdivisions=1; props.use_bevel=True
    path=WeldPath([Vector((0,0,0)),Vector((.4,0,0))],[Vector((0,0,1)),Vector((0,0,1))],False,"Preview test")
    return runtime.create_weld(bpy.context,path,props,[],"CURVE")


def test_draft_keeps_authoritative_state_and_restores_final():
    obj=make_weld()
    original=obj.data
    base=runtime.read_settings(obj)
    saved=obj["pws_settings"]
    final=dict(base,width=.04)
    assert adaptive_preview.update(obj,final,bpy.context.scene,force=True)
    assert adaptive_preview.is_preview(obj)
    assert obj.data!=original
    assert len(obj.data.vertices)<len(original.vertices)
    assert obj["pws_settings"]==saved
    assert obj.modifiers.get("PWS_Subsurf") is None
    newer=dict(final,width=.06)
    # Throttling retains the newest user choice, not an older displayed frame.
    state=adaptive_preview._STATES[runtime.token_for(obj)]
    import time
    state["last"]=time.monotonic()
    assert not adaptive_preview.update(obj,newer,bpy.context.scene)
    assert adaptive_preview.desired_settings(obj)["width"]==.06
    adaptive_preview.finish(obj)
    assert not adaptive_preview.is_preview(obj) and not obj.get("pws_preview")
    assert runtime.read_settings(obj)["resolution"]=="HIGH"
    assert math.isclose(runtime.read_settings(obj)["width"],.06)
    assert obj.modifiers["PWS_Subsurf"].levels==1
    assert obj.modifiers.get("PWS_Bevel") is not None
    assert not adaptive_preview._HELD
    runtime.remove_weld(obj)


def test_cancel_is_exact_and_shared_mesh_holds_are_balanced():
    obj=make_weld()
    duplicate=obj.copy(); duplicate.data=obj.data
    bpy.context.scene.collection.objects.link(duplicate)
    mesh=obj.data
    saved=obj["pws_settings"]
    baseline=len(mesh.vertices)
    values=runtime.read_settings(obj)
    values["width"]*=2
    adaptive_preview.update(obj,values,force=True)
    adaptive_preview.update(duplicate,values,force=True)
    assert mesh.use_fake_user
    adaptive_preview.discard(obj)
    assert obj.data==mesh and mesh.use_fake_user
    adaptive_preview.discard(duplicate)
    assert duplicate.data==mesh and not mesh.use_fake_user
    assert obj["pws_settings"]==saved and len(mesh.vertices)==baseline
    assert obj.modifiers["PWS_Subsurf"].levels==1
    assert not adaptive_preview._STATES and not adaptive_preview._HELD
    runtime.remove_weld(duplicate); runtime.remove_weld(obj)


def test_generation_failure_and_deleted_target_cleanup():
    obj=make_weld()
    mesh=obj.data
    original=adaptive_preview.generate_weld_mesh
    def failure(*args,**kwargs):
        raise ValueError("Injected preview failure")
    adaptive_preview.generate_weld_mesh=failure
    try:
        try:
            adaptive_preview.update(obj,runtime.read_settings(obj),force=True)
        except ValueError:
            pass
        else:
            raise AssertionError("Generation failure was swallowed")
    finally:
        adaptive_preview.generate_weld_mesh=original
    assert obj.data==mesh and not mesh.use_fake_user
    assert not adaptive_preview._STATES
    adaptive_preview.update(obj,runtime.read_settings(obj),force=True)
    bpy.data.objects.remove(obj,do_unlink=True)
    adaptive_preview.discard_all()
    assert not adaptive_preview._STATES and not adaptive_preview._HELD


def test_world_metric_matches_geometry_generation():
    obj=make_weld()
    obj.scale=(2,3,1)
    bpy.context.view_layer.update()
    values=runtime.read_settings(obj)
    if "density_mode" not in values:
        raise AssertionError("Physical density integration is missing")
    values.update(density_mode="DISTANCE",ripple_distance=.01)
    adaptive_preview.update(obj,values,force=True)
    draft=dict(values,resolution="DRAFT",radial_segments=12,subdivisions=0,use_bevel=False)
    expected=adaptive_preview.generate_weld_mesh(runtime.effective_path(obj,draft),SimpleNamespace(**draft),metric_matrix=obj.matrix_world)
    assert math.isclose(obj.data["pws_pattern_cycles"],80.0,rel_tol=1e-5)
    assert len(obj.data.vertices)==len(expected.vertices)
    assert all((a.co-b.co).length<1e-7 for a,b in zip(obj.data.vertices,expected.vertices))
    bpy.data.meshes.remove(expected)
    adaptive_preview.discard(obj)
    runtime.remove_weld(obj)


def test_finish_all_finalizes_at_saved_quality():
    a,b=make_weld(),make_weld()
    for obj,factor in ((a,1.5),(b,2)):
        values=runtime.read_settings(obj)
        values["width"]*=factor
        adaptive_preview.update(obj,values,force=True)
    adaptive_preview.finish_all()
    assert not adaptive_preview._STATES and not adaptive_preview._HELD
    assert math.isclose(runtime.read_settings(a)["width"],.03,rel_tol=1e-6)
    assert math.isclose(runtime.read_settings(b)["width"],.04,rel_tol=1e-6)
    assert a.modifiers["PWS_Subsurf"].levels==1
    runtime.remove_weld(a); runtime.remove_weld(b)



def test_live_queue_idle_flush_and_real_save_guard():
    obj=make_weld()
    props=bpy.context.scene.pws_props
    for selected in bpy.context.selected_objects:
        selected.select_set(False)
    obj.select_set(True); bpy.context.view_layer.objects.active=obj
    runtime.load_settings(obj,props)
    with runtime.suspend_updates():
        props.preview_enabled=True
        props.preview_delay=.45
        props.width=.052
    runtime.queue_update(obj,props,bpy.context.scene,"width")
    assert adaptive_preview.is_preview(obj)
    assert runtime.read_settings(obj)["width"]!=.052
    runtime._pending[runtime.token_for(obj)]["when"]=0
    runtime._tick()
    assert not adaptive_preview.is_preview(obj)
    assert math.isclose(runtime.read_settings(obj)["width"],.052,rel_tol=1e-6)
    with runtime.suspend_updates():
        props.width=.071
    runtime.queue_update(obj,props,bpy.context.scene,"width")
    assert adaptive_preview.is_preview(obj)
    name=obj.name
    with tempfile.TemporaryDirectory(prefix="weldforge-preview-save-") as directory:
        destination=str(Path(directory)/"final_quality.blend")
        bpy.ops.wm.save_as_mainfile(filepath=destination)
        assert not adaptive_preview.is_preview(obj) and not obj.get("pws_preview")
        assert math.isclose(runtime.read_settings(obj)["width"],.071,rel_tol=1e-6)
        bpy.ops.wm.open_mainfile(filepath=destination)
        obj=bpy.data.objects[name]
        assert not obj.get("pws_preview")
        assert runtime.read_settings(obj)["resolution"]=="HIGH"
        assert obj.modifiers["PWS_Subsurf"].levels==1
        assert math.isclose(runtime.read_settings(obj)["width"],.071,rel_tol=1e-6)
    runtime.remove_weld(obj)



def test_native_delete_and_duplicate_preview_lifecycle():
    obj=make_weld()
    values=runtime.read_settings(obj); values["width"]*=2
    adaptive_preview.update(obj,values,force=True)
    duplicate=obj.copy(); duplicate.data=obj.data
    bpy.context.scene.collection.objects.link(duplicate)
    assert duplicate.get("pws_preview") and not adaptive_preview.is_preview(duplicate)
    adaptive_preview.finish_all()
    assert not duplicate.get("pws_preview")
    assert runtime.read_settings(duplicate)["resolution"]=="HIGH"
    assert len(duplicate.data.vertices)>1000
    assert not adaptive_preview._HELD
    runtime.remove_weld(duplicate)
    adaptive_preview.update(obj,runtime.read_settings(obj),force=True)
    bpy.data.objects.remove(obj,do_unlink=True)
    adaptive_preview.cleanup_dead()
    assert not adaptive_preview._STATES and not adaptive_preview._HELD


def test_edit_mode_finalization_restores_mode_and_selection():
    obj=make_weld()
    for selected in bpy.context.selected_objects:
        selected.select_set(False)
    obj.select_set(True); bpy.context.view_layer.objects.active=obj
    settings=runtime.read_settings(obj); settings["width"]=.057
    adaptive_preview.update(obj,settings,force=True)
    bpy.ops.object.mode_set(mode="EDIT")
    assert obj.mode=="EDIT"
    adaptive_preview.finish_all()
    assert obj.mode=="EDIT" and bpy.context.active_object==obj
    assert not adaptive_preview.is_preview(obj) and not obj.get("pws_preview")
    bpy.ops.object.mode_set(mode="OBJECT")
    assert math.isclose(runtime.read_settings(obj)["width"],.057,rel_tol=1e-6)
    runtime.remove_weld(obj)


def test_finalize_failure_does_not_leave_other_draft_meshes():
    a,b=make_weld(),make_weld()
    original_a=runtime.read_settings(a)
    for obj in (a,b):
        values=runtime.read_settings(obj); values["width"]=.064
        adaptive_preview.update(obj,values,force=True)
    original=runtime.rebuild_weld
    def failure(obj,settings,*args,**kwargs):
        if obj==a:
            raise ValueError("Injected invalid final settings")
        return original(obj,settings,*args,**kwargs)
    runtime.rebuild_weld=failure
    try:
        try:
            adaptive_preview.finish_all()
        except RuntimeError:
            pass
        else:
            raise AssertionError("Expected an aggregated finalization error")
    finally:
        runtime.rebuild_weld=original
    assert not adaptive_preview._STATES and not adaptive_preview._HELD
    assert not a.get("pws_preview") and not b.get("pws_preview")
    assert runtime.read_settings(a)==original_a
    assert math.isclose(runtime.read_settings(b)["width"],.064,rel_tol=1e-6)
    runtime.remove_weld(a); runtime.remove_weld(b)


def test_material_only_finalize_preserves_previewed_shape():
    obj=make_weld()
    settings=runtime.read_settings(obj); settings["width"]=.08
    adaptive_preview.update(obj,settings,force=True)
    settings["roughness"]=.7
    adaptive_preview.finalize(obj,settings,only_material=True)
    bpy.context.view_layer.update()
    assert obj.dimensions.y>.07
    assert math.isclose(runtime.read_settings(obj)["width"],.08,rel_tol=1e-6)
    assert not adaptive_preview.is_preview(obj)
    runtime.remove_weld(obj)



def test_source_and_material_jobs_finalize_existing_draft():
    obj=make_weld()
    props=bpy.context.scene.pws_props
    for selected in bpy.context.selected_objects:
        selected.select_set(False)
    obj.select_set(True); bpy.context.view_layer.objects.active=obj
    runtime.load_settings(obj,props)
    with runtime.suspend_updates():
        props.preview_enabled=True
        props.width=.045
    runtime.queue_update(obj,props,bpy.context.scene,"width")
    runtime.cancel_pending(obj)
    with runtime.suspend_updates():
        props.joint_threshold=.024
    runtime.queue_update(obj,props,bpy.context.scene,"joint_threshold")
    runtime.flush_updates()
    bpy.context.view_layer.update()
    assert not adaptive_preview.is_preview(obj)
    assert obj.dimensions.y>.04
    assert math.isclose(runtime.read_settings(obj)["joint_threshold"],.024,rel_tol=1e-6)
    with runtime.suspend_updates():
        props.width=.085
    runtime.queue_update(obj,props,bpy.context.scene,"width")
    runtime.cancel_pending(obj)
    with runtime.suspend_updates():
        props.roughness=.72
    runtime.queue_update(obj,props,bpy.context.scene,"roughness")
    runtime.flush_updates()
    bpy.context.view_layer.update()
    assert not adaptive_preview.is_preview(obj)
    assert obj.dimensions.y>.075, "Material-only job restored old mesh but saved new width"
    assert math.isclose(runtime.read_settings(obj)["roughness"],.72,rel_tol=1e-6)
    runtime.remove_weld(obj)


addon.register()
try:
    for test in (test_draft_keeps_authoritative_state_and_restores_final,
                 test_cancel_is_exact_and_shared_mesh_holds_are_balanced,
                 test_generation_failure_and_deleted_target_cleanup,
                 test_world_metric_matches_geometry_generation,
                 test_finish_all_finalizes_at_saved_quality,
                 test_live_queue_idle_flush_and_real_save_guard,
                 test_native_delete_and_duplicate_preview_lifecycle,
                 test_edit_mode_finalization_restores_mode_and_selection,
                 test_finalize_failure_does_not_leave_other_draft_meshes,
                 test_material_only_finalize_preserves_previewed_shape,
                 test_source_and_material_jobs_finalize_existing_draft):
        test(); RESULTS.append({"name":test.__name__,"passed":True})
        print("PASS",test.__name__,flush=True)
    report={"blender":bpy.app.version_string,"status":"passed","checks":RESULTS}
    (ROOT/"logs").mkdir(exist_ok=True)
    (ROOT/"logs"/("adaptive_preview_"+bpy.app.version_string.replace(" ","_")+".json")).write_text(json.dumps(report,indent=2)+"\n")
    print("ADAPTIVE_PREVIEW_RESULT",bpy.app.version_string,len(RESULTS),"checks passed",flush=True)
finally:
    adaptive_preview.discard_all()
    addon.unregister()
