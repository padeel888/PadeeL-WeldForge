# SPDX-License-Identifier: GPL-3.0-or-later
"""Actual Blender datablocks with controlled viewport events, not mouse automation."""
import copy
import json
import math
from pathlib import Path
import sys
from types import SimpleNamespace

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import padeel_weldforge as addon
from padeel_weldforge import interaction, runtime
from padeel_weldforge.pathing import WeldPath


def close(a, b, tol=1e-5):
    assert abs(a - b) <= tol * max(1.0, abs(a), abs(b)), (a, b)


class FakeArea:
    type = "VIEW_3D"
    def __init__(self):
        self.viewport = SimpleNamespace(type="WINDOW", x=0, y=0, width=1000, height=800)
        self.sidebar = SimpleNamespace(type="UI", x=800, y=0, width=200, height=800)
        self.toolbar = SimpleNamespace(type="TOOLS", x=0, y=0, width=40, height=800)
        self.header = SimpleNamespace(type="HEADER", x=0, y=780, width=1000, height=20)
        self.regions = [self.viewport, self.sidebar, self.toolbar, self.header]
        self.text = None
    def header_text_set(self, text):
        self.text = text
    def tag_redraw(self):
        pass


class FakeWindow:
    def __init__(self):
        self.depth = 0
    def cursor_modal_set(self, _cursor):
        self.depth += 1
    def cursor_modal_restore(self):
        self.depth -= 1


class FakeManager:
    def __init__(self):
        self.timers = []
    def event_timer_add(self, _delay, window=None):
        timer = object()
        self.timers.append(timer)
        return timer
    def event_timer_remove(self, timer):
        self.timers.remove(timer)


class Context:
    def __init__(self, sidebar=False):
        self.area = FakeArea()
        self.region = self.area.sidebar if sidebar else self.area.viewport
        self.window = FakeWindow()
        self.window_manager = FakeManager()
        self.status = None
        self.workspace = SimpleNamespace(status_text_set=self._set_status)
    def _set_status(self, text):
        self.status = text
    def __getattr__(self, key):
        return getattr(bpy.context, key)


def event(kind, x=400, y=300, value="PRESS", **extra):
    return SimpleNamespace(type=kind, mouse_x=x, mouse_y=y, value=value, alt=False, **extra)


def activate(*objects):
    active = bpy.context.view_layer.objects.active
    if active is not None and active.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    for obj in list(bpy.context.selected_objects):
        obj.select_set(False)
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0] if objects else None


def source_object():
    mesh = bpy.data.meshes.new("Interaction source")
    mesh.from_pydata([(0, 0, 0), (1, 0, 0)], [(0, 1)], [])
    obj = bpy.data.objects.new("Interaction source", mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def configure(**values):
    props = bpy.context.scene.pws_props
    with runtime.suspend_updates():
        for key in runtime.settings_from_props(props):
            props.property_unset(key)
        props.resolution = "DRAFT"
        props.radial_segments = 8
        props.pattern_count = 6
        props.seam_samples = 24
        props.auto_parent = False
        for key, value in values.items():
            setattr(props, key, value)
    return props


def create(source, **values):
    props = configure(**values)
    path = WeldPath([Vector((0, 0, 0)), Vector((1, 0, 0))], [Vector((0, 0, 1)), Vector((0, 0, 1))], False, "Interaction test")
    return runtime.create_weld(bpy.context, path, props, [source], "CURVE")


def assert_clean(session, context):
    assert session.closed
    assert not interaction.is_active()
    assert context.window.depth == 0
    assert context.window_manager.timers == []
    assert context.area.text is None and context.status is None


def panel_equal(expected, props):
    actual = runtime.settings_from_props(props)
    assert actual == expected, {key: (expected[key], actual[key]) for key in expected if actual[key] != expected[key]}


def test_manual_cancel(source):
    weld = create(source, use_bevel=True, bevel_width=0.0004)
    linked = weld.copy()
    linked.data = weld.data
    bpy.context.scene.collection.objects.link(linked)
    activate(weld)
    props = bpy.context.scene.pws_props
    runtime.load_settings(weld, props)
    props.live_update, props.auto_load = False, True
    original = weld.data
    original.vertices[0].co.z += 0.00123
    coordinates = [tuple(v.co) for v in original.vertices]
    material = original.materials[0]
    material_roughness = material.node_tree.nodes.get("Weld Surface").inputs["Roughness"].default_value if material.node_tree.nodes.get("Weld Surface") else material.roughness
    metadata = weld["pws_settings"]
    weld.modifiers["PWS_Bevel"].segments = 4
    with runtime.suspend_updates():
        props.width *= 1.4
        props.roughness = 0.72
    panel = runtime.settings_from_props(props)
    context = Context(sidebar=True)
    session = interaction.AdjustSession(context, event("LEFTMOUSE", 900), [weld])
    assert interaction.is_active()
    assert props.live_update is False and props.auto_load is False
    assert session.handle(context, event("MOUSEMOVE", 850, value="NOTHING")) == {"RUNNING_MODAL"}
    assert weld.data == original
    assert session.handle(context, event("MOUSEMOVE", 700, value="NOTHING")) == {"RUNNING_MODAL"}
    assert weld.data == original
    session.handle(context, event("MOUSEMOVE", 760, value="NOTHING"))
    assert weld.data != original and linked.data == original
    assert original.materials[0] == material
    close(material.roughness, material_roughness)
    assert session.handle(context, event("ESC", 760, value="RELEASE")) == {"RUNNING_MODAL"}
    assert session.handle(context, event("ESC", 760)) == {"CANCELLED"}
    assert weld.data == original and linked.data == original
    assert original.materials[0] == material
    assert [tuple(v.co) for v in original.vertices] == coordinates
    assert weld["pws_settings"] == metadata
    assert not original.use_fake_user and original.users == 2
    assert weld.modifiers["PWS_Bevel"].segments == 4
    panel_equal(panel, props)
    assert props.live_update is False and props.auto_load is True
    assert props.active_weld == weld
    assert runtime._loaded_token == runtime.loaded_token_for(weld, props)
    runtime._sync_target(props, bpy.context, ())
    panel_equal(panel, props)
    assert_clean(session, context)
    session.cancel(context)
    session.close(context)
    return weld


def test_navigation_commit(weld):
    activate(weld)
    props = bpy.context.scene.pws_props
    runtime.load_settings(weld, props)
    props.live_update, props.auto_load = True, False
    baseline = runtime.settings_from_props(props)
    context = Context()
    session = interaction.AdjustSession(context, event("LEFTMOUSE", 100), [weld])
    session.handle(context, event("MOUSEMOVE", 150, value="NOTHING"))
    expected_width = baseline["width"] * math.exp(0.4)
    close(props.width, expected_width)
    assert session.handle(context, event("MIDDLEMOUSE", 150)) == {"PASS_THROUGH"}
    session.handle(context, event("MOUSEMOVE", 650, value="NOTHING"))
    close(props.width, expected_width)
    assert session.handle(context, event("MIDDLEMOUSE", 650, value="RELEASE")) == {"PASS_THROUGH"}
    session.handle(context, event("MOUSEMOVE", 600, value="NOTHING"))
    close(props.width, expected_width)
    assert session.handle(context, event("WHEELUPMOUSE", 600)) == {"PASS_THROUGH"}
    session.handle(context, event("MOUSEMOVE", 550, value="NOTHING"))
    close(props.width, expected_width)
    session.handle(context, event("LEFTMOUSE", 550, value="RELEASE"))
    assert session.stage == "SIZE"
    session.handle(context, event("RET", 550))
    assert session.stage == "ROLL"
    session.handle(context, event("MOUSEMOVE", 575, value="NOTHING"))
    assert session.handle(context, event("LEFTMOUSE", 575)) == {"FINISHED"}
    committed = runtime.read_settings(weld)
    close(committed["width"], expected_width)
    close(committed["thickness"], baseline["thickness"] * math.exp(0.4))
    close(committed["roll"], baseline["roll"] + 0.25)
    assert props.live_update is True and props.auto_load is False
    assert_clean(session, context)


def test_pending_cancel(weld):
    activate(weld)
    props = bpy.context.scene.pws_props
    runtime.load_settings(weld, props)
    props.live_update, props.auto_load = True, True
    original = weld.data
    with runtime.suspend_updates():
        props.width *= 1.15
    pending_settings = runtime.settings_from_props(props)
    runtime.queue_update(weld, props, bpy.context.scene, "width")
    token = runtime.token_for(weld)
    context = Context()
    session = interaction.AdjustSession(context, event("LEFTMOUSE", 100), [weld])
    assert token not in runtime._pending
    session.handle(context, event("MOUSEMOVE", 180, value="NOTHING"))
    session.cancel(context)
    assert weld.data == original
    assert runtime._pending[token]["settings"] == pending_settings
    panel_equal(pending_settings, props)
    runtime.flush_updates()
    close(runtime.read_settings(weld)["width"], pending_settings["width"])
    assert_clean(session, context)


def test_created_cancel_edit_mode(source):
    activate(source)
    bpy.ops.object.mode_set(mode="EDIT")
    props = bpy.context.scene.pws_props
    configure(width=0.017, seed=73)
    props.live_update, props.auto_load = True, True
    context = Context(sidebar=True)
    selection = interaction.SelectionSnapshot(context)
    panel = runtime.settings_from_props(props)
    bpy.ops.object.mode_set(mode="OBJECT")
    first = create(source, width=0.012)
    second = create(source, width=0.024, weld_style="BEAD")
    names = [first.name, second.name]
    activate(first, second)
    session = interaction.AdjustSession(context, event("LEFTMOUSE", 900), [first, second], created=True, selection=selection, panel_start=panel)
    session.handle(context, event("MOUSEMOVE", 200, value="NOTHING"))
    session.handle(context, event("MOUSEMOVE", 240, value="NOTHING"))
    assert session.handle(context, event("RIGHTMOUSE", 240)) == {"CANCELLED"}
    assert all(name not in bpy.data.objects for name in names)
    assert bpy.context.view_layer.objects.active == source and source.mode == "EDIT"
    panel_equal(panel, props)
    assert_clean(session, context)
    bpy.ops.object.mode_set(mode="OBJECT")


def test_batch_commit(source):
    activate(source)
    context = Context()
    selection = interaction.SelectionSnapshot(context)
    panel = runtime.settings_from_props(bpy.context.scene.pws_props)
    first = create(source, width=0.012, thickness=0.004, roll=0.2, seed=11)
    second = create(source, width=0.030, thickness=0.006, roll=-0.3, weld_style="BEAD", roughness=0.60, seed=74)
    originals = [runtime.read_settings(obj) for obj in (first, second)]
    activate(first, second)
    session = interaction.AdjustSession(context, event("LEFTMOUSE", 100), [first, second], created=True, selection=selection, panel_start=panel)
    session.handle(context, event("MOUSEMOVE", 150, value="NOTHING"))
    session.handle(context, event("LEFTMOUSE", 150))
    session.handle(context, event("MOUSEMOVE", 200, value="NOTHING"))
    assert session.handle(context, event("RET", 200)) == {"FINISHED"}
    for obj, original in zip((first, second), originals):
        actual = runtime.read_settings(obj)
        close(actual["width"], original["width"] * math.exp(0.4))
        close(actual["thickness"], original["thickness"] * math.exp(0.4))
        close(actual["roll"], original["roll"] + 0.5)
        for key in original:
            if key not in {"width", "thickness", "roll"}:
                assert actual[key] == original[key], key
    assert_clean(session, context)


def test_creation_previous_weld_panel(source, weld):
    activate(weld)
    props = bpy.context.scene.pws_props
    runtime.load_settings(weld, props)
    props.live_update, props.auto_load = False, True
    with runtime.suspend_updates():
        props.width *= 1.22
        props.roughness = 0.48
    panel = runtime.settings_from_props(props)
    context = Context()
    selection = interaction.SelectionSnapshot(context)
    created = create(source, width=0.027)
    activate(created)
    runtime.load_settings(created, props)
    session = interaction.AdjustSession(context, event("LEFTMOUSE", 100), [created], created=True, selection=selection, panel_start=panel)
    session.cancel(context)
    assert bpy.context.view_layer.objects.active == weld
    assert props.active_weld == weld
    assert runtime._loaded_token == runtime.loaded_token_for(weld, props)
    runtime._sync_target(props, bpy.context, ())
    panel_equal(panel, props)
    assert_clean(session, context)


def test_global_cancel_and_deleted_target(source):
    weld = create(source)
    activate(weld)
    runtime.load_settings(weld, bpy.context.scene.pws_props)
    context = Context()
    original = weld.data
    session = interaction.AdjustSession(context, event("LEFTMOUSE", 100), [weld])
    try:
        interaction.AdjustSession(context, event("LEFTMOUSE", 100), [weld])
    except ValueError:
        pass
    else:
        raise AssertionError("Second simultaneous session was accepted")
    session.handle(context, event("MOUSEMOVE", 180, value="NOTHING"))
    interaction.cancel_all()
    assert weld.data == original
    assert_clean(session, context)
    second = interaction.AdjustSession(context, event("LEFTMOUSE", 100), [weld])
    runtime.remove_weld(weld)
    assert second.handle(context, event("MOUSEMOVE", 150, value="NOTHING")) == {"CANCELLED"}
    assert_clean(second, context)


def main():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    addon.register()
    source = source_object()
    passed = []
    weld = test_manual_cancel(source)
    passed.append("manual_cancel_exact_mesh_material_linked_duplicates_unapplied_panel_sidebar")
    for name, function, arguments in (
        ("navigation_two_stage_commit_release_ignored", test_navigation_commit, (weld,)),
        ("pending_live_edit_restored_after_cancel", test_pending_cancel, (weld,)),
        ("created_batch_cancel_restores_edit_mode", test_created_cancel_edit_mode, (source,)),
        ("batch_relative_size_roll_preserves_individual_settings", test_batch_commit, (source,)),
        ("creation_cancel_preserves_previous_weld_unapplied_panel", test_creation_previous_weld_panel, (source, weld)),
        ("global_cleanup_and_deleted_target", test_global_cancel_and_deleted_target, (source,)),
    ):
        function(*arguments)
        passed.append(name)
    print("PWS_INTERACTION_TESTS=" + json.dumps({"blender": bpy.app.version_string, "passed": passed}))
    addon.unregister()


try:
    main()
except Exception:
    import traceback
    traceback.print_exc()
    sys.exit(1)
