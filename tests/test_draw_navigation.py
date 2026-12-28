# SPDX-License-Identifier: GPL-3.0-or-later
"""Navigation handoffs with controlled events and actual Blender surface/mesh data.

Run with Blender, not system Python. Events which a nested native navigation
operator would consume are deliberately omitted from several test sequences.
This exercises the handoff contract; it is not a physical desktop mouse test.
"""

import json
from pathlib import Path
import sys
from types import SimpleNamespace

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import padeel_weldforge as addon
from padeel_weldforge import draw_operator, interaction, runtime
from test_drawing_workflow import Context, activate, assert_closed, plane, start, stroke, welds


def event(kind, x=100, y=100, value="PRESS", **extra):
    values = dict(type=kind, value=value, mouse_x=x + 50, mouse_y=y + 40,
                  mouse_region_x=x, mouse_region_y=y, alt=False, shift=False, ctrl=False)
    values.update(extra)
    return SimpleNamespace(**values)


def send(session, context, kind, x=100, y=100, value="PRESS", **extra):
    return session.handle(context, event(kind, x, y, value, **extra))


def coordinates(path):
    return tuple(tuple(point) for point in path.points)


def begin_drag(session, context, y=100):
    send(session, context, "LEFTMOUSE", 60, y)
    send(session, context, "MOUSEMOVE", 140, y)
    assert session.current is not None
    return coordinates(session.current[1])


def finish(session, context):
    session.cancel(context)
    assert_closed(context)


def test_mouse_navigation_preserves_completed_strokes(source):
    for modifiers in ({}, {"shift": True}, {"ctrl": True}, {"shift": True, "ctrl": True}):
        context = Context()
        session = start(context, source)
        original = begin_drag(session, context)
        nav = event("MIDDLEMOUSE", **modifiers)
        before = vars(nav).copy()
        assert session.handle(context, nav) == {"PASS_THROUGH"}
        assert vars(nav) == before, "Native modifiers must be forwarded unchanged"
        assert len(session.strokes) == 1 and session.current is None
        assert coordinates(session.strokes[0][1]) == original
        assert not session._dragging
        assert send(session, context, "MOUSEMOVE", 240, 220, **modifiers) == {"PASS_THROUGH"}
        assert send(session, context, "LEFTMOUSE", value="RELEASE") == {"PASS_THROUGH"}
        assert send(session, context, "MIDDLEMOUSE", value="RELEASE", **modifiers) == {"PASS_THROUGH"}
        stroke(session, context, [(60, 180), (140, 200)])
        assert len(session.strokes) == 2
        assert coordinates(session.strokes[0][1]) == original
        finish(session, context)


def test_consumed_release_recovers_on_fresh_paint(source):
    for kind, modifiers in (("MIDDLEMOUSE", {}), ("LEFTMOUSE", {"alt": True}),
                            ("LEFTMOUSE", {"alt": True, "shift": True}),
                            ("LEFTMOUSE", {"alt": True, "ctrl": True})):
        context = Context()
        session = start(context, source)
        original = begin_drag(session, context)
        assert send(session, context, kind, **modifiers) == {"PASS_THROUGH"}
        assert send(session, context, "MOUSEMOVE", 250, 250, **modifiers) == {"PASS_THROUGH"}
        # Native orbit/pan consumes the release; this tool does not receive it.
        assert send(session, context, "LEFTMOUSE", 70, 190) == {"RUNNING_MODAL"}
        assert session.current is not None and not session._navigating
        send(session, context, "MOUSEMOVE", 160, 200)
        send(session, context, "LEFTMOUSE", 160, 200, value="RELEASE")
        assert len(session.strokes) == 2
        assert coordinates(session.strokes[0][1]) == original
        assert session.strokes[1][1].points[0].y > 1.8
        assert len(welds()) == 0
        finish(session, context)


def test_previous_release_resumes_hover_without_paint(source):
    context = Context()
    session = start(context, source)
    original = begin_drag(session, context)
    send(session, context, "MIDDLEMOUSE")
    assert send(session, context, "MOUSEMOVE", 90, 180, type_prev="MIDDLEMOUSE", value_prev="RELEASE") == {"RUNNING_MODAL"}
    assert not session._navigating and session.hover is not None
    assert session.current is None and not session._dragging
    assert len(session.strokes) == 1 and coordinates(session.strokes[0][1]) == original
    finish(session, context)


def test_gestures_and_view_keys_do_not_bridge_paths(source):
    controls = (
        "WHEELUPMOUSE", "WHEELDOWNMOUSE", "WHEELINMOUSE", "WHEELOUTMOUSE",
        "TRACKPADPAN", "TRACKPADZOOM", "MOUSEROTATE", "MOUSESMARTZOOM", "NDOF_MOTION",
        "NUMPAD_0", "NUMPAD_1", "NUMPAD_2", "NUMPAD_3", "NUMPAD_4", "NUMPAD_5",
        "NUMPAD_6", "NUMPAD_7", "NUMPAD_8", "NUMPAD_9", "NUMPAD_PERIOD",
        "NUMPAD_PLUS", "NUMPAD_MINUS", "HOME", "NDOF_BUTTON_FIT",
    )
    for kind in controls:
        context = Context()
        session = start(context, source)
        original = begin_drag(session, context)
        assert send(session, context, kind, shift=True) == {"PASS_THROUGH"}, kind
        assert len(session.strokes) == 1 and session.current is None
        send(session, context, "MOUSEMOVE", 240, 230)
        send(session, context, "LEFTMOUSE", 240, 230, value="RELEASE")
        assert len(session.strokes) == 1 and coordinates(session.strokes[0][1]) == original
        assert not session._dragging
        finish(session, context)


def test_emulated_numpad_follows_blender_preference(source):
    context = Context()
    context.preferences = SimpleNamespace(inputs=SimpleNamespace(use_emulate_numpad=False))
    session = start(context, source)
    original = begin_drag(session, context)
    assert send(session, context, "ONE") == {"RUNNING_MODAL"}
    assert session.current is not None
    context.preferences.inputs.use_emulate_numpad = True
    assert send(session, context, "ONE") == {"PASS_THROUGH"}
    assert session.current is None and coordinates(session.strokes[0][1]) == original
    finish(session, context)


def test_updated_region_view_drives_real_surface_rays(source):
    context = Context()
    context.region.data = SimpleNamespace(offset=0.0)
    activate(source)
    session = draw_operator.DrawSession(context, event("LEFTMOUSE"))
    utilities = draw_operator.view3d_utils
    original_vector = utilities.region_2d_to_vector_3d
    original_origin = utilities.region_2d_to_origin_3d
    utilities.region_2d_to_vector_3d = lambda region, view, screen: Vector((0, 0, -1))
    utilities.region_2d_to_origin_3d = lambda region, view, screen: Vector((screen.x / 100 + view.offset, screen.y / 100, 10))
    try:
        original = begin_drag(session, context)
        send(session, context, "MIDDLEMOUSE", shift=True)
        # Model a new RegionView3D following a camera/quad-view transition.
        context.region.data = SimpleNamespace(offset=1.0)
        send(session, context, "MIDDLEMOUSE", value="RELEASE", shift=True)
        stroke(session, context, [(60, 180), (140, 200)])
        assert len(session.strokes) == 2
        assert coordinates(session.strokes[0][1]) == original
        assert abs(session.strokes[1][1].points[0].x - 1.6) < 1e-6
        assert all(abs(point.z) < 1e-6 for _source, path in session.strokes for point in path.points)
        session.props.auto_adjust = False
        assert send(session, context, "RET") == {"FINISHED"}
        made = list(welds())
        assert len(made) == 2
        baselines = [runtime.transform_path(runtime.read_path(obj), obj.matrix_world) for obj in made]
        assert all(max(point.x for point in path.points) - min(point.x for point in path.points) < 0.9 for path in baselines)
        for obj in made:
            runtime.remove_weld(obj)
        assert_closed(context)
    finally:
        utilities.region_2d_to_vector_3d = original_vector
        utilities.region_2d_to_origin_3d = original_origin
        if not session.closed:
            session.cancel(context)
        bpy.context.scene.pws_props.auto_adjust = True


def test_loop_and_sidebar_remain_safe_after_navigation(source):
    context = Context()
    session = start(context, source)
    stroke(session, context, [(60, 60), (160, 60), (160, 160), (60, 160)])
    send(session, context, "C")
    original = coordinates(session.strokes[0][1])
    assert session.strokes[0][1].closed
    send(session, context, "NUMPAD_3")
    send(session, context, "LEFTMOUSE", 800, 200)
    send(session, context, "MOUSEMOVE", 150, 150)
    assert session.current is None and len(session.strokes) == 1
    assert coordinates(session.strokes[0][1]) == original and session.strokes[0][1].closed
    send(session, context, "BACK_SPACE")
    assert not session.strokes
    finish(session, context)


def test_focus_loss_preserves_strokes_and_clears_gesture(source):
    context = Context()
    session = start(context, source)
    original = begin_drag(session, context)
    assert send(session, context, "WINDOW_DEACTIVATE", value="NOTHING") == {"PASS_THROUGH"}
    assert len(session.strokes) == 1 and coordinates(session.strokes[0][1]) == original
    assert not session._dragging and not session._navigating
    send(session, context, "MOUSEMOVE", 240, 220)
    assert session.current is None
    stroke(session, context, [(60, 180), (140, 200)])
    assert len(session.strokes) == 2
    assert send(session, context, "ESC") == {"CANCELLED"}
    assert_closed(context)


def test_post_draw_adjustment_recovers_from_native_navigation(source):
    context = Context()
    props = bpy.context.scene.pws_props
    props.auto_adjust = True
    session = start(context, source)
    stroke(session, context, [(60, 100), (140, 110)])
    assert send(session, context, "RET", 140, 110) == {"RUNNING_MODAL"}
    assert session.adjust.stage == "SIZE"
    send(session, context, "MOUSEMOVE", 160, 110)
    width = props.width
    assert send(session, context, "MIDDLEMOUSE", shift=True) == {"PASS_THROUGH"}
    assert send(session, context, "MOUSEMOVE", 500, 200, shift=True) == {"PASS_THROUGH"}
    assert abs(props.width - width) < 1e-8
    # The release is consumed by the nested native operator; Enter confirms size.
    assert send(session, context, "RET", 500, 200) == {"RUNNING_MODAL"}
    assert session.adjust.stage == "ROLL" and not session.adjust._navigating
    assert send(session, context, "LEFTMOUSE", 500, 200, alt=True, ctrl=True) == {"PASS_THROUGH"}
    assert send(session, context, "MOUSEMOVE", 600, 300, alt=True, ctrl=True) == {"PASS_THROUGH"}
    # A new plain click also recovers the old Alt-LMB latch, then commits roll.
    assert send(session, context, "LEFTMOUSE", 600, 300) == {"FINISHED"}
    assert len(welds()) == 1
    obj = welds()[0]
    assert abs(runtime.read_settings(obj)["width"] - width) < 1e-8
    runtime.remove_weld(obj)
    assert_closed(context)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon.register()
    props = bpy.context.scene.pws_props
    with runtime.suspend_updates():
        props.resolution = "DRAFT"
        props.pattern_count = 8
        props.seam_samples = 32
        props.radial_segments = 8
        props.width = 0.05
        props.thickness = 0.015
    source = plane("Navigation test surface")
    checks = []
    tests = (
        test_mouse_navigation_preserves_completed_strokes,
        test_consumed_release_recovers_on_fresh_paint,
        test_previous_release_resumes_hover_without_paint,
        test_gestures_and_view_keys_do_not_bridge_paths,
        test_emulated_numpad_follows_blender_preference,
        test_updated_region_view_drives_real_surface_rays,
        test_loop_and_sidebar_remain_safe_after_navigation,
        test_focus_loss_preserves_strokes_and_clears_gesture,
        test_post_draw_adjustment_recovers_from_native_navigation,
    )
    try:
        for test in tests:
            test(source)
            checks.append({"name": test.__name__, "status": "passed"})
            print("PASS:", test.__name__, flush=True)
    finally:
        addon.unregister()
    report = {
        "blender": bpy.app.version_string,
        "tests": checks,
        "physical_mouse_test": False,
        "scope": "Controlled native-event handoffs with real Blender surface rays, mesh creation, and adjustment; no desktop/GPU input assertion.",
    }
    output = ROOT / "logs" / ("draw_navigation_" + bpy.app.version_string.replace(" ", "_") + ".json")
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf8")
    print("DRAW_NAVIGATION_RESULT", bpy.app.version_string, len(checks), "checks passed", flush=True)


if __name__ == "__main__":
    main()
