# SPDX-License-Identifier: GPL-3.0-or-later
"""Surface drawing and creation as a single, cancellable Blender operator."""

import math

import bpy
from bpy.types import Operator
from bpy_extras import view3d_utils
from mathutils import Vector

from . import runtime
from .pathing import WeldPath, path_length
from .surface import SurfaceCache, make_draw_path, store_draw_reference
from .interaction import (
    AdjustSession, SelectionSnapshot, find_view_region, event_in_region,
    is_navigation_button, is_navigation_event, navigation_has_finished,
)
from .overlays import ViewportOverlay


_ACTIVE_DRAWS = []
MAX_STROKES = 32
MAX_POINTS = 2048


def _draw_sources(context, props):
    """Use the visible viewport selection, including an existing weld's sources."""
    visible = list(context.visible_objects)
    visible_ids = {runtime.token_for(obj) for obj in visible}
    candidates = visible if props.draw_scope == "VISIBLE" else list(context.selected_objects)
    sources = []
    seen = set()
    for obj in candidates:
        choices = [obj]
        if obj.get("pws_is_weld"):
            choices = [getattr(obj, "pws_source_a", None), getattr(obj, "pws_source_b", None)] if props.draw_scope == "SELECTED" else []
        for source in choices:
            if not runtime.object_exists(source) or source.type != "MESH" or source.get("pws_is_weld") or source.get("pws_is_heat_zone") or source.get("pws_bake_target") or source.get("pws_baked_asset"):
                continue
            token = runtime.token_for(source)
            if token in seen or token not in visible_ids:
                continue
            seen.add(token)
            sources.append(source)
    if not sources:
        raise ValueError("Select a visible Mesh object to draw on, or choose Draw On: Visible Meshes.")
    return sources


def _activate(context, objects):
    for obj in list(context.selected_objects):
        obj.select_set(False)
    for obj in objects:
        obj.select_set(True)
    context.view_layer.objects.active = objects[0] if objects else None


class DrawSession:
    """Keep raw strokes until Enter, then hand the new batch to AdjustSession."""

    def __init__(self, context, event):
        self.context = context
        self.area = context.area
        self.window = context.window
        self.workspace = context.workspace
        self.props = context.scene.pws_props
        self.region = find_view_region(context)
        self.rv3d = getattr(self.region, "data", None) or getattr(context, "region_data", None) or context.space_data.region_3d
        if self.region is None or self.rv3d is None:
            raise ValueError("Draw Weld needs an active 3D viewport.")
        self.closed = False
        self.adjust = None
        self.overlay = None
        self.created = []
        self.strokes = []
        self.current = None
        self.hover = None
        self._dragging = False
        self._navigating = False
        self._navigation_button = None
        self._await_release = False
        self._last_screen = None
        self._cursor_set = False
        self._paused = False
        self.message = "Drag on a mesh to draw a weld path"
        self.selection = SelectionSnapshot(context)
        runtime._sync_target(self.props, context, ())
        runtime.flush_updates()
        self.panel_start = runtime.settings_from_props(self.props)
        self.live = self.props.live_update
        self.auto_load = self.props.auto_load
        self.sources = _draw_sources(context, self.props)
        self.cache = SurfaceCache(self.sources, context.evaluated_depsgraph_get())
        if not self.cache.sources:
            raise ValueError("The selected meshes have no visible faces to draw on.")
        try:
            self.props.live_update = False
            self.props.auto_load = False
            self._paused = True
            self.overlay = ViewportOverlay(context)
            if self.window:
                self.window.cursor_modal_set("CROSSHAIR")
                self._cursor_set = True
            _ACTIVE_DRAWS.append(self)
            self._display()
        except Exception:
            self.close(context)
            raise

    def _screen(self, event):
        return Vector((float(event.mouse_x - self.region.x), float(event.mouse_y - self.region.y)))

    def _inside(self, event):
        if not event_in_region(event, self.region):
            return False
        # With Region Overlap enabled, WINDOW also extends under the sidebar.
        for region in getattr(self.area, "regions", ()):
            if region.type in {"UI", "TOOLS"} and region.width > 1 and event_in_region(event, region):
                return False
        return True

    def _hit_at(self, screen):
        # Screen coordinates are relative to the WINDOW region even when the
        # operator was invoked by a button in the N sidebar.
        # Re-read the view reference after native orbit/pan/view changes. Its
        # matrix usually updates in place, but camera/quad-view transitions
        # can replace the region's data while this drawing session stays open.
        self.rv3d = (getattr(self.region, "data", None)
                     or getattr(self.context.space_data, "region_3d", None)
                     or self.rv3d)
        direction = view3d_utils.region_2d_to_vector_3d(self.region, self.rv3d, screen)
        origin = view3d_utils.region_2d_to_origin_3d(self.region, self.rv3d, screen)
        return self.cache.ray_cast(origin, direction)

    def _display(self):
        if self.closed or self.adjust is not None:
            return
        count = len(self.strokes)
        closed_path = self.current[1].closed if self.current else (self.strokes[-1][1].closed if self.strokes else self.props.draw_close)
        mode = "LOOP" if closed_path else "OPEN"
        title = "DRAW WELD  |  {} stroke{}  |  {}".format(count, "s" if count != 1 else "", mode)
        help_text = "LMB: Draw   MMB: Orbit   Shift+MMB: Pan   Wheel / Ctrl+MMB: Zoom   Enter: Create   Esc: Cancel"
        if self.area:
            self.area.header_text_set("PadeeL-WeldForge | " + help_text)
            self.area.tag_redraw()
        if self.workspace:
            self.workspace.status_text_set(help_text + "   Backspace: Undo stroke   C: Loop")
        if self.overlay:
            self.overlay.update(
                paths=[path for _source, path in self.strokes],
                active=self.current[1] if self.current else None,
                hover=self.hover,
                radius=10.0,
                title=title,
                lines=[self.message, "LMB drag: draw  |  Enter: create  |  Esc: cancel",
                       "MMB: orbit  |  Shift+MMB: pan  |  Wheel / Ctrl+MMB: zoom",
                       "Numpad: view  |  Backspace: undo stroke  |  C: loop"],
            )

    def _start_stroke(self, screen):
        if len(self.strokes) >= MAX_STROKES:
            self.message = "Maximum 32 strokes. Press Enter to create these welds."
            return
        hit = self._hit_at(screen)
        self._dragging = True
        self._await_release = False
        if hit is None:
            self.current = None
            self.hover = None
            self.message = "Start the stroke on a target mesh surface"
            self._await_release = True
            return
        self.current = (hit.source, WeldPath([hit.location.copy()], [hit.normal.copy()], self.props.draw_close, "Drawn seam"))
        self._last_screen = screen.copy()
        self.hover = hit.location.copy()
        self.message = "Drawing on " + hit.source.name

    def _finish_stroke(self):
        if self.current is not None:
            source, path = self.current
            minimum = 3 if path.closed else 2
            if len(path.points) >= minimum and path_length(path) > 1e-8:
                path.label = "{} / Draw {}".format(source.name, len(self.strokes) + 1)
                self.strokes.append((source, path))
                self.message = "{} stroke{} ready. Draw another, or press Enter.".format(len(self.strokes), "s" if len(self.strokes) != 1 else "")
            elif path.points:
                self.message = "Stroke too short. Drag farther on the surface."
        self.current = None
        self._last_screen = None

    def _extend_stroke(self, screen, force=False):
        if self.current is None or self._await_release:
            return
        source, path = self.current
        distance = (screen - self._last_screen).length
        spacing = max(2.0, float(self.props.draw_sampling))
        if distance < (0.5 if force else spacing):
            return
        # Sample the screen segment between events too. A fast mouse must not
        # silently bridge a gap that it crossed between two recorded events.
        steps = min(256, max(1, int(math.ceil(distance / spacing))))
        start = self._last_screen.copy()
        for index in range(1, steps + 1):
            sample = start.lerp(screen, index / steps)
            hit = self._hit_at(sample)
            if hit is None or hit.source != source:
                self._finish_stroke()
                self._await_release = True
                self.hover = None
                self.message = "Surface ended. Release, then draw a new stroke."
                return
            self.hover = hit.location.copy()
            epsilon = max(self.cache.extent(source) * 1e-7, 1e-8)
            if (hit.location - path.points[-1]).length > epsilon:
                path.points.append(hit.location.copy())
                path.normals.append(hit.normal.copy())
            if len(path.points) >= MAX_POINTS:
                self._finish_stroke()
                self._await_release = True
                self.message = "Stroke sample limit reached. Release and start another stroke."
                return
        self._last_screen = screen.copy()

    def _release_ui(self):
        if self.overlay:
            self.overlay.close()
            self.overlay = None
        if self._paused:
            self.props.live_update = self.live
            self.props.auto_load = self.auto_load
            self._paused = False
        for surface, method in ((self.area, "header_text_set"), (self.workspace, "status_text_set")):
            if surface:
                try:
                    getattr(surface, method)(None)
                except (ReferenceError, RuntimeError):
                    pass
        if self._cursor_set and self.window:
            try:
                self.window.cursor_modal_restore()
            except (ReferenceError, RuntimeError):
                pass
        self._cursor_set = False

    def _create(self, context, event):
        self._finish_stroke()
        self._dragging = False
        if not self.strokes:
            self.message = "No usable strokes yet. Drag on the mesh first."
            self._display()
            return {"RUNNING_MODAL"}
        # Validate the complete batch before adding any objects.
        prepared = []
        for stroke_index, (source, raw) in enumerate(self.strokes, 1):
            try:
                if not runtime.object_exists(source):
                    raise ValueError("The stroke source was removed. Draw on an existing mesh.")
                path = make_draw_path(
                    raw.points, raw.normals, source, self.cache,
                    samples=max(self.props.seam_samples, min(MAX_POINTS, len(raw.points))),
                    smoothing=self.props.draw_smoothing, closed=raw.closed, label=raw.label,
                )
            except ValueError as exc:
                # Preserve the other strokes so a bad loop or surface gap can
                # be corrected with Backspace instead of losing the session.
                self.message = "Stroke {}: {} Backspace removes the last stroke.".format(stroke_index, exc)
                runtime.set_status(self.props, self.message, True)
                self._display()
                return {"RUNNING_MODAL"}
            prepared.append((source, path))
        for index, (source, path) in enumerate(prepared):
            obj = runtime.create_weld(context, path, self.props, [source], "DRAW", path_index=index)
            self.created.append(obj)
            store_draw_reference(obj, path, source)
        _activate(context, self.created)
        runtime.load_settings(self.created[0], self.props)
        self._release_ui()
        if self.props.auto_adjust:
            self.adjust = AdjustSession(context, event, self.created, created=True, selection=self.selection, panel_start=self.panel_start)
            return {"RUNNING_MODAL"}
        runtime.set_status(self.props, "Created {} drawn weld{}".format(len(self.created), "s" if len(self.created) != 1 else ""))
        self.close(context)
        return {"FINISHED"}

    def handle(self, context, event):
        if self.closed:
            return getattr(self, "_completed_result", {"CANCELLED"})
        if self.adjust is not None:
            result = self.adjust.handle(context, event)
            if result in ({"FINISHED"}, {"CANCELLED"}):
                self.close(context)
            return result
        kind, value = event.type, event.value
        if navigation_has_finished(event, self._navigation_button):
            self._navigating, self._navigation_button = False, None
        if kind == "WINDOW_DEACTIVATE":
            self._finish_stroke()
            self._dragging = self._await_release = self._navigating = False
            self._navigation_button = None
            self.hover = None
            self.message = "Strokes kept. Click and drag to continue drawing."
            self._display()
            return {"PASS_THROUGH"}
        if kind in {"ESC", "RIGHTMOUSE"} and value == "PRESS":
            self.cancel(context)
            return {"CANCELLED"}
        if kind in {"RET", "NUMPAD_ENTER"} and value == "PRESS":
            return self._create(context, event)
        if kind == "BACK_SPACE" and value == "PRESS":
            if self.current:
                self.current = None
                self._await_release = self._dragging
            elif self.strokes:
                self.strokes.pop()
            self.message = "Last stroke removed" if self.strokes else "Drag on a mesh to draw a weld path"
            self._display()
            return {"RUNNING_MODAL"}
        if kind == "C" and value == "PRESS":
            path = self.current[1] if self.current else (self.strokes[-1][1] if self.strokes else None)
            if path is not None:
                if not path.closed and len(path.points) < 3:
                    self.message = "A loop needs at least three distinct points"
                else:
                    path.closed = not path.closed
                    self.message = "Closed loop" if path.closed else "Open stroke"
            else:
                self.props.draw_close = not self.props.draw_close
                self.message = "New strokes: closed loops" if self.props.draw_close else "New strokes: open paths"
            self._display()
            return {"RUNNING_MODAL"}
        navigation_button = is_navigation_button(event, self._navigation_button)
        if navigation_button or is_navigation_event(context, event):
            if self.current:
                self._finish_stroke()
            # LMB can be released while Blender's navigation modal owns the
            # event stream. Finish the paint gesture before passing control.
            self._dragging = False
            self._await_release = False
            if navigation_button and value == "PRESS":
                self._navigating, self._navigation_button = True, kind
            elif navigation_button and value == "RELEASE":
                self._navigating, self._navigation_button = False, None
            self.hover = None
            self.message = "Navigate the view; click and drag again to draw another stroke."
            self._display()
            return {"PASS_THROUGH"}
        if self._navigating:
            return {"PASS_THROUGH"}
        if kind == "LEFTMOUSE" and value == "RELEASE":
            if self.current and self._inside(event):
                self._extend_stroke(self._screen(event), force=True)
            self._finish_stroke()
            self._dragging = False
            self._await_release = False
            self._display()
            return {"RUNNING_MODAL"}
        if kind not in {"LEFTMOUSE", "MOUSEMOVE", "INBETWEEN_MOUSEMOVE"}:
            return {"RUNNING_MODAL"}
        if not self._inside(event):
            self.hover = None
            if self.current:
                self._finish_stroke()
                self._await_release = self._dragging
            self._display()
            return {"RUNNING_MODAL"}
        screen = self._screen(event)
        if kind == "LEFTMOUSE" and value == "PRESS":
            self._start_stroke(screen)
        elif kind in {"MOUSEMOVE", "INBETWEEN_MOUSEMOVE"}:
            if self._dragging:
                self._extend_stroke(screen)
            else:
                hit = self._hit_at(screen)
                self.hover = hit.location.copy() if hit else None
        self._display()
        return {"RUNNING_MODAL"}

    def cancel(self, context=None):
        if self.closed:
            return
        context = context or self.context
        try:
            if self.adjust:
                self.adjust.cancel(context)
            else:
                for obj in list(self.created):
                    if runtime.object_exists(obj):
                        runtime.remove_weld(obj)
                with runtime.suspend_updates():
                    for key, value in self.panel_start.items():
                        setattr(self.props, key, value)
                self.selection.restore(context)
                target = runtime.get_target_weld(context)
                with runtime.suspend_updates():
                    self.props.active_weld = target
                runtime._loaded_token = runtime.loaded_token_for(target, self.props) if target else None
                runtime.set_status(self.props, "Drawing cancelled")
        finally:
            self.close(context)

    def close(self, context=None):
        if self.closed:
            return
        if self.adjust:
            self.adjust.close(context or self.context)
        else:
            self._release_ui()
        self.closed = True
        self.cache = None
        self.strokes.clear()
        self.current = None
        if self in _ACTIVE_DRAWS:
            _ACTIVE_DRAWS.remove(self)
        if self.area:
            try:
                self.area.tag_redraw()
            except (ReferenceError, RuntimeError):
                pass


def is_active():
    return bool(_ACTIVE_DRAWS)


def cancel_all():
    for session in list(_ACTIVE_DRAWS):
        try:
            session.cancel()
        except (ReferenceError, RuntimeError, AttributeError):
            session.close()


class PWS2_OT_DrawWeld(Operator):
    bl_idname = "pws.draw_weld"
    bl_label = "Draw Weld"
    bl_description = "Paint weld paths on mesh surfaces; Enter creates them, then adjust size and roll"
    bl_options = {"REGISTER", "UNDO", "BLOCKING"}

    @classmethod
    def poll(cls, context):
        return context.area is not None and context.area.type == "VIEW_3D" and context.mode == "OBJECT"

    def invoke(self, context, event):
        from . import interaction
        from . import edit_path, game_bake
        if is_active() or interaction.is_active() or edit_path.is_active() or game_bake.is_active():
            self.report({"WARNING"}, "Finish or cancel the current weld operation first")
            return {"CANCELLED"}
        try:
            self._session = DrawSession(context, event)
            context.window_manager.modal_handler_add(self)
            return {"RUNNING_MODAL"}
        except Exception as exc:
            if getattr(self, "_session", None):
                self._session.cancel(context)
            runtime.set_status(context.scene.pws_props, str(exc), True)
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}

    def modal(self, context, event):
        try:
            return self._session.handle(context, event)
        except Exception as exc:
            try:
                self._session.cancel(context)
            finally:
                runtime.set_status(context.scene.pws_props, str(exc), True)
                self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}

    def cancel(self, context):
        if getattr(self, "_session", None):
            self._session.cancel(context)
