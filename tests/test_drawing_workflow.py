"""Controlled Draw/Generate events with real Blender meshes and ray casts.

The event/context surfaces are test doubles. This is not a physical mouse test.
The surface BVH, generated meshes, materials, source refresh, save/reload and
selection changes use real Blender operations on every tested release.
"""

import json
import math
import sys
import tempfile
from pathlib import Path
from types import MethodType, SimpleNamespace

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import padeel_weldforge as addon
from padeel_weldforge import draw_operator, interaction, operators, runtime, ui
from test_integration import activate, curve


class Surface:
    type = "VIEW_3D"
    header = None
    status = None
    cursor = None

    def header_text_set(self, text):
        self.header = text

    def status_text_set(self, text):
        self.status = text

    def cursor_modal_set(self, cursor):
        self.cursor = cursor

    def cursor_modal_restore(self):
        self.cursor = None

    def tag_redraw(self):
        pass

    def modal_handler_add(self, operator):
        self.operator = operator


class Context:
    def __init__(self):
        self.area = Surface()
        self.region = SimpleNamespace(type="WINDOW", x=50, y=40, width=900, height=600, data=None)
        self.sidebar = SimpleNamespace(type="UI", x=800, y=40, width=150, height=600)
        self.area.regions = [self.region, self.sidebar]
        self.space_data = SimpleNamespace(type="VIEW_3D", region_3d=SimpleNamespace())
        self.region_data = None
        self.window = Surface()
        self.workspace = Surface()
        self.window_manager = Surface()

    def __getattr__(self, name):
        return getattr(bpy.context, name)


def event(kind, x=100, y=100, value="PRESS"):
    return SimpleNamespace(type=kind, value=value, mouse_x=x + 50, mouse_y=y + 40, mouse_region_x=x, mouse_region_y=y)


def welds():
    return [obj for obj in bpy.data.objects if obj.get("pws_is_weld")]


def plane(name, x=0.0):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(x, 0, 0), (x + 3, 0, 0), (x + 3, 3, 0), (x, 3, 0)], [], [(0, 1, 2, 3)])
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.update()
    return obj


def start(context, *sources):
    activate(*sources)
    session = draw_operator.DrawSession(context, event("LEFTMOUSE"))
    # Screen-space mapper is a test double; ray casts use the actual SurfaceCache.
    def hit_at(self, screen):
        return self.cache.ray_cast(Vector((screen.x / 100, screen.y / 100, 10)), Vector((0, 0, -1)))
    session._hit_at = MethodType(hit_at, session)
    return session


def send(session, context, kind, x=100, y=100, value="PRESS"):
    return session.handle(context, event(kind, x, y, value))


def stroke(session, context, points):
    send(session, context, "LEFTMOUSE", *points[0])
    for point in points[1:]:
        send(session, context, "MOUSEMOVE", *point)
    send(session, context, "LEFTMOUSE", *points[-1], value="RELEASE")


def assert_closed(context):
    assert not draw_operator.is_active()
    assert not interaction.is_active()
    assert context.area.header is None and context.workspace.status is None and context.window.cursor is None
    assert not [mesh for mesh in bpy.data.meshes if mesh.users == 0], "Orphan mesh"
    assert not [mat for mat in bpy.data.materials if mat.get("pws_material") and mat.users == 0], "Orphan weld material"


def harness(cls):
    obj = SimpleNamespace(reports=[])
    for name, method in cls.__dict__.items():
        if callable(method) and name not in {"poll"}:
            setattr(obj, name, MethodType(method, obj))
    obj.report = lambda kind, text: obj.reports.append((kind, text))
    return obj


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
    context = Context()
    a, b = plane("Surface A"), plane("Surface B", 4)

    s = start(context, a)
    assert s.cache.sources == [a]
    assert tuple(s._screen(event("MOUSEMOVE", 100, 200))) == (100, 200)
    assert not s._inside(event("LEFTMOUSE", 800, 200)), "Overlapping sidebar must not receive paint"
    stroke(s, context, [(60, 80), (140, 100), (240, 80)])
    assert len(s.strokes) == 1
    assert len(welds()) == 0, "Strokes should stay preview-only until Enter"
    send(s, context, "ESC")
    assert len(welds()) == 0 and bpy.context.active_object == a
    assert props.live_update and props.auto_load
    assert_closed(context)
    print("PASS: Selected source, WINDOW coordinate offset, sidebar exclusion and pre-create cancel", flush=True)

    s = start(context, a, b)
    stroke(s, context, [(250, 100), (450, 100)])
    assert len(s.strokes) == 1, "A fast pointer must stop at the gap"
    assert max(point.x for point in s.strokes[0][1].points) <= 3.00001
    assert s.strokes[0][0] == a
    stroke(s, context, [(430, 130), (600, 150)])
    assert len(s.strokes) == 2 and s.strokes[1][0] == b
    send(s, context, "BACK_SPACE")
    assert len(s.strokes) == 1
    send(s, context, "BACK_SPACE")
    assert not s.strokes
    stroke(s, context, [(60, 60), (160, 60), (160, 160), (60, 160)])
    send(s, context, "C")
    assert s.strokes[0][1].closed
    send(s, context, "C")
    assert not s.strokes[0][1].closed
    send(s, context, "LEFTMOUSE", 70, 200)
    send(s, context, "MOUSEMOVE", 170, 210)
    send(s, context, "MIDDLEMOUSE", value="PRESS")
    send(s, context, "LEFTMOUSE", value="RELEASE")
    assert not s._dragging and s.current is None
    assert send(s, context, "MOUSEMOVE", 150, 150) == {"PASS_THROUGH"}
    send(s, context, "MIDDLEMOUSE", value="RELEASE")
    send(s, context, "ESC")
    assert_closed(context)
    print("PASS: Fast mouse gap split, source lock, multiple strokes, Backspace/C and navigation", flush=True)

    s = start(context, a)
    stroke(s, context, [(60, 80), (160, 100), (240, 80)])
    stroke(s, context, [(60, 180), (160, 200), (240, 180)])
    s.strokes[-1][1].points[5].z = 1.0
    assert send(s, context, "RET") == {"RUNNING_MODAL"}
    assert len(s.strokes) == 2 and not s.created and not welds()
    assert "Stroke 2" in s.message
    send(s, context, "BACK_SPACE")
    assert len(s.strokes) == 1
    send(s, context, "ESC")
    assert_closed(context)
    print("PASS: Invalid stroke keeps the drawing session and other strokes available for correction", flush=True)

    props.auto_adjust = False
    s = start(context, a, b)
    stroke(s, context, [(60, 80), (160, 100), (240, 80)])
    stroke(s, context, [(440, 160), (520, 180), (620, 160)])
    assert send(s, context, "RET") == {"FINISHED"}
    outputs = list(welds())
    assert len(outputs) == 2
    assert {obj.pws_source_a for obj in outputs} == {a, b}
    for obj in outputs:
        assert obj["pws_source_mode"] == "DRAW"
        assert "pws_draw_reference" in obj
        path = runtime.transform_path(runtime.read_path(obj), obj.matrix_world)
        assert max(abs(point.z) for point in path.points) < 1e-6
        assert len(path.points) == len(path.normals)
    assert ui._effective_source_mode(bpy.context, props) == "DRAW"
    assert_closed(context)
    print("PASS: Draw creates separate mesh welds with surface normals and persistent source references", flush=True)

    original = outputs[0]
    source = original.pws_source_a
    activate(original)
    baseline = original["pws_draw_reference"]
    for vertex in source.data.vertices:
        vertex.co.z += 0.01
    source.data.update()
    bpy.context.view_layer.update()
    assert bpy.ops.pws.refresh_source() == {"FINISHED"}
    refreshed = runtime.transform_path(runtime.read_path(original), original.matrix_world)
    assert max(abs(point.z - 0.01) for point in refreshed.points) < 1e-5
    assert original["pws_draw_reference"] == baseline
    assert bpy.ops.pws.export_path() == {"FINISHED"}
    exported = bpy.context.active_object
    assert exported.type == "CURVE" and len(exported.data.splines[0].points) == len(refreshed.points)
    print("PASS: Refresh projects from immutable reference and Path to Curve preserves the drawn baseline", flush=True)

    props.auto_adjust = True
    count_before = len(welds())
    s = start(context, source)
    stroke(s, context, [(60, 130), (140, 150), (240, 130)])
    assert send(s, context, "RET", 240, 130) == {"RUNNING_MODAL"}
    assert s.adjust.stage == "SIZE" and len(welds()) == count_before + 1
    send(s, context, "MOUSEMOVE", 270, 130)
    send(s, context, "LEFTMOUSE", 270, 130)
    assert s.adjust.stage == "ROLL"
    send(s, context, "MOUSEMOVE", 300, 130)
    assert send(s, context, "LEFTMOUSE", 300, 130) == {"FINISHED"}
    assert len(welds()) == count_before + 1
    assert abs(runtime.read_settings(bpy.context.active_object)["roll"]) > 0
    assert_closed(context)
    print("PASS: Draw -> Enter -> Size -> Roll -> Commit stays in one interaction", flush=True)

    count_before = len(welds())
    previous_width = props.width
    s = start(context, source)
    stroke(s, context, [(70, 200), (170, 210), (240, 200)])
    send(s, context, "RET", 240, 200)
    send(s, context, "MOUSEMOVE", 280, 200)
    assert send(s, context, "ESC", 280, 200) == {"CANCELLED"}
    assert len(welds()) == count_before and bpy.context.active_object == source
    assert abs(props.width - previous_width) < 1e-6
    assert_closed(context)
    print("PASS: Cancelling post-draw size adjustment removes only the new batch", flush=True)

    guide = curve("Generate source", length=0.4)
    activate(guide)
    with runtime.suspend_updates():
        props.source_mode = "CURVE"
    generator = harness(operators.PWS2_OT_GenerateWeld)
    count_before = len(welds())
    assert generator.invoke(context, event("LEFTMOUSE", 800, 200)) == {"RUNNING_MODAL"}
    assert generator._session.stage == "SIZE"
    before = props.width
    generator.modal(context, event("MOUSEMOVE", 200, 200))
    assert abs(props.width - before) < 1e-6, "Sidebar-to-viewport motion must anchor before resizing"
    generator.modal(context, event("MOUSEMOVE", 230, 200))
    assert props.width > before
    assert generator.modal(context, event("ESC", 230, 200)) == {"CANCELLED"}
    assert len(welds()) == count_before and bpy.context.active_object == guide
    assert_closed(context)
    props.auto_adjust = False
    generator = harness(operators.PWS2_OT_GenerateWeld)
    assert generator.invoke(context, event("LEFTMOUSE", 800, 200)) == {"FINISHED"}
    assert len(welds()) == count_before + 1 and not interaction.is_active()
    print("PASS: Generate auto-adjust, sidebar anchoring, new-batch rollback and preference off", flush=True)

    # Persist a DRAW weld, then refresh after re-opening with registered properties.
    activate(original)
    saved_name = original.name
    with tempfile.TemporaryDirectory() as temp:
        path = str(Path(temp) / "draw_roundtrip.blend")
        bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)
        bpy.ops.wm.open_mainfile(filepath=path)
        restored = bpy.data.objects[saved_name]
        activate(restored)
        assert restored["pws_source_mode"] == "DRAW" and restored.pws_source_a
        assert json.loads(restored["pws_draw_reference"])
        assert bpy.ops.pws.refresh_source() == {"FINISHED"}
    print("PASS: Draw source reference and Refresh survive a .blend save/reopen", flush=True)

    # Unregister during a draw is a real lifecycle boundary, not just ESC.
    context = Context()
    source = bpy.context.active_object.pws_source_a
    session = start(context, source)
    stroke(session, context, [(60, 40), (130, 45), (200, 40)])
    addon.unregister()
    assert session.closed and not draw_operator.is_active() and not interaction.is_active()
    assert context.area.header is None and context.window.cursor is None
    print("PASS: Disabling the add-on cleans up an active drawing session", flush=True)
    print("DRAW WORKFLOW RESULT: 10 checks passed on Blender " + bpy.app.version_string, flush=True)


if __name__ == "__main__":
    main()
