# SPDX-License-Identifier: GPL-3.0-or-later
"""Direct, reversible control-point editing for saved weld paths.

Control points are world-space during a session. The committed baseline stays
in weld-local space, independent of the displayed dense mesh. Native viewport
navigation is passed through; moving the view never edits a point.
"""

import math
import json
import time

import bpy
from bpy.types import Operator
from bpy_extras import view3d_utils
from mathutils import Vector

from . import runtime
from .pathing import WeldPath, path_length
from .surface import SurfaceCache, store_draw_reference, make_draw_path
from .interaction import (SelectionSnapshot, find_view_region, event_in_region,
                          is_navigation_button, is_navigation_event, navigation_has_finished,
                          _copy_value, _modifier_snapshot, _restore_modifiers, _discard_mesh)
from .overlays import ViewportOverlay

_ACTIVE = set()
_MAX_POINTS = 2048


def _copy_path(path):
    return WeldPath([Vector(p).copy() for p in path.points],
                    [Vector(n).copy() for n in path.normals], bool(path.closed), str(path.label))


def _valid_point(value):
    point = Vector(value).to_3d()
    if not all(math.isfinite(v) for v in point):
        raise ValueError("Path coordinates must be finite.")
    return point


class PathEditModel:
    """Testable path operations with explicit checkpoints and bounded history."""
    def __init__(self, path):
        self.path = _copy_path(path)
        self.history = []
        self.validate()

    def validate(self):
        path = self.path
        if len(path.points) < (3 if path.closed else 2):
            raise ValueError("Keep at least two points, or three for a loop.")
        if len(path.points) > _MAX_POINTS:
            raise ValueError("The path editor supports up to 2,048 control points.")
        if path.normals and len(path.normals) != len(path.points):
            raise ValueError("Path normal count does not match its control points.")
        for point in path.points:
            _valid_point(point)
        for normal in path.normals:
            _valid_point(normal)
        for index in range(len(path.points) if path.closed else len(path.points) - 1):
            if (path.points[(index + 1) % len(path.points)] - path.points[index]).length < 1e-9:
                raise ValueError("Two neighboring control points cannot occupy the same position.")
        if path_length(path) < 1e-8:
            raise ValueError("The edited path is too short.")
        return self.path

    def checkpoint(self):
        self.history.append(_copy_path(self.path))
        self.history = self.history[-64:]

    def undo(self):
        if not self.history:
            return False
        self.path = self.history.pop()
        return True

    def _change(self, callback):
        previous = _copy_path(self.path)
        try:
            result = callback()
            self.validate()
            return result
        except Exception:
            self.path = previous
            raise

    def move(self, index, point, normal=None):
        point = _valid_point(point)
        def change():
            self.path.points[index] = point
            if normal is not None and self.path.normals:
                self.path.normals[index] = _valid_point(normal).normalized()
        self._change(change)

    def insert(self, after, point, normal=None):
        point = _valid_point(point)
        index = after + 1
        def change():
            self.path.points.insert(index, point)
            if self.path.normals:
                value = normal if normal is not None else self.path.normals[after]
                self.path.normals.insert(index, _valid_point(value).normalized())
        self._change(change)
        return index

    def append(self, endpoint, point, normal=None):
        if self.path.closed:
            raise ValueError("Open the loop with C before extending an endpoint.")
        if endpoint not in {0, len(self.path.points) - 1}:
            raise ValueError("Select the first or last point to extend that end.")
        if normal is None and self.path.normals:
            normal = self.path.normals[endpoint]
        return self.insert(-1 if endpoint == 0 else endpoint, point, normal)

    def delete(self, index):
        def change():
            self.path.points.pop(index)
            if self.path.normals:
                self.path.normals.pop(index)
        self._change(change)
        return min(index, len(self.path.points) - 1)

    def smooth(self, indices=None, factor=0.5):
        previous = _copy_path(self.path)
        count = len(previous.points)
        indices = list(range(count)) if indices is None else list(indices)
        def change():
            for index in indices:
                if not previous.closed and index in {0, count - 1}:
                    continue
                average = (previous.points[(index - 1) % count] + previous.points[(index + 1) % count]) * 0.5
                self.path.points[index] = previous.points[index].lerp(average, max(0.0, min(1.0, factor)))
        self._change(change)

    def toggle_closed(self):
        self._change(lambda: setattr(self.path, "closed", not self.path.closed))

    def resnap(self, cache, sources, indices=None):
        indices = list(range(len(self.path.points))) if indices is None else list(indices)
        if not sources:
            raise ValueError("This path has no mesh source for surface snapping.")
        def change():
            for index in indices:
                point = self.path.points[index]
                normal = self.path.normals[index] if self.path.normals else None
                hits = [cache.project(point, source, normal_hint=normal) for source in sources]
                hits = [hit for hit in hits if hit is not None]
                if not hits:
                    raise ValueError("A control point cannot be projected onto its original mesh.")
                hit = min(hits, key=lambda item: item.distance)
                self.path.points[index] = hit.location.copy()
                if self.path.normals:
                    self.path.normals[index] = hit.normal.copy()
        self._change(change)


class _PointOverlay(ViewportOverlay):
    def __init__(self, context):
        self.controls = []
        self.selected = -1
        super().__init__(context)

    def _draw_hover(self, context):
        if context.region_data is None:
            return
        for index, point in enumerate(self.controls):
            screen = view3d_utils.location_3d_to_region_2d(context.region, context.region_data, point)
            if screen is None:
                continue
            x, y = screen
            radius = 4.5 if index == self.selected else 2.4
            color = (1.0, 0.68, 0.16, 1.0) if index == self.selected else (0.18, 0.77, 1.0, 0.9)
            self._colored_shape("TRIS", [(x-radius, y, 0), (x, y-radius, 0), (x+radius, y, 0),
                                          (x-radius, y, 0), (x+radius, y, 0), (x, y+radius, 0)], color)
        super()._draw_hover(context)


class PathEditSession:
    def __init__(self, context, event):
        self.context = context
        self.area = getattr(context, "area", None)
        self.window = getattr(context, "window", None)
        self.workspace = getattr(context, "workspace", None)
        self.wm = getattr(context, "window_manager", None)
        self.region = find_view_region(context)
        self.rv3d = getattr(self.region, "data", None) or getattr(context, "region_data", None) or getattr(context.space_data, "region_3d", None)
        if self.region is None or self.rv3d is None:
            raise ValueError("Edit Path needs an active 3D viewport.")
        self.obj = runtime.get_target_weld(context)
        if self.obj is None or self.obj.mode != "OBJECT":
            raise ValueError("Select an editable weld in Object Mode.")
        self.props = context.scene.pws_props
        runtime._sync_target(self.props, context, ())
        runtime.flush_updates()
        self.settings = dict(runtime.read_settings(self.obj))
        if hasattr(runtime, "normalize_settings"):
            self.settings = runtime.normalize_settings(self.settings)
        self.panel_start = runtime.settings_from_props(self.props)
        self.selection = SelectionSnapshot(context)
        self.flags = (self.props.live_update, self.props.auto_load)
        control_path = runtime.read_path(self.obj)
        raw_controls = self.obj.get("pws_edit_controls")
        if raw_controls:
            try:
                data = json.loads(raw_controls)
                control_path = PathEditModel(WeldPath(
                    [Vector(p) for p in data["points"]],
                    [Vector(n) for n in data.get("normals", [])],
                    bool(data.get("closed", False)), data.get("label", "Edited path"))).path
            except (ValueError, TypeError, KeyError):
                raise ValueError("Saved editor controls are damaged. Use Refresh Source to reset them.")
        self.model = PathEditModel(runtime.transform_path(control_path, self.obj.matrix_world))
        self.sources = [source for source in (self.obj.pws_source_a, self.obj.pws_source_b)
                        if runtime.object_exists(source) and source.type == "MESH"]
        self.cache = SurfaceCache(self.sources, context.evaluated_depsgraph_get())
        self.sources = list(self.cache.sources[:1])
        self.original_mesh = self.obj.data
        self.original_fake = self.original_mesh.use_fake_user
        self.original_mesh.use_fake_user = True
        self.metadata = {key: _copy_value(self.obj[key]) for key in self.obj.keys() if key.startswith("pws_")}
        self.modifiers = _modifier_snapshot(self.obj)
        self.selected = 0
        self.closed = False
        self._result = None
        self.changed = False
        self._dirty = False
        self._dragging = False
        self._navigating = False
        self._navigation_button = None
        self._last_build = 0.0
        self._timer = None
        self._cursor = False
        self.overlay = None
        self._heat_snapshot = []
        self._heat_saved = False
        self.message = "Select and drag a control point"
        try:
            from .batch_edit import _snapshot_heat
            self._heat_snapshot = _snapshot_heat(self.obj)
            self._heat_saved = True
            with runtime.suspend_updates():
                self.props.live_update = self.props.auto_load = False
            self.overlay = _PointOverlay(context)
            if self.window:
                self.window.cursor_modal_set("CROSSHAIR")
                self._cursor = True
            if self.window and self.wm:
                try:
                    self._timer = self.wm.event_timer_add(0.08, window=self.window)
                except (AttributeError, TypeError, RuntimeError):
                    pass
            _ACTIVE.add(self)
            self.display()
        except Exception:
            self.cancel()
            raise

    def _screen(self, event):
        return Vector((float(event.mouse_x - self.region.x), float(event.mouse_y - self.region.y)))

    def _project(self, point):
        self.rv3d = getattr(self.region, "data", None) or getattr(self.context.space_data, "region_3d", None) or self.rv3d
        return view3d_utils.location_3d_to_region_2d(self.region, self.rv3d, point)

    def pick(self, screen):
        choices = []
        for index, point in enumerate(self.model.path.points):
            projected = self._project(point)
            if projected is not None:
                distance = (projected - screen).length
                if distance <= 14.0:
                    choices.append((distance, index))
        return min(choices)[1] if choices else None

    def nearest_segment(self, screen):
        points = self.model.path.points
        choices = []
        for index in range(len(points) if self.model.path.closed else len(points) - 1):
            following = (index + 1) % len(points)
            a, b = self._project(points[index]), self._project(points[following])
            if a is None or b is None:
                continue
            delta = b - a
            amount = max(0.0, min(1.0, (screen - a).dot(delta) / max(delta.length_squared, 1e-12)))
            choices.append(((screen - (a + delta * amount)).length, index, amount))
        if not choices:
            raise ValueError("The path is outside the current view.")
        return min(choices)[1:]

    def point_at(self, screen, anchor):
        self.rv3d = getattr(self.region, "data", None) or getattr(self.context.space_data, "region_3d", None) or self.rv3d
        if self.sources:
            direction = view3d_utils.region_2d_to_vector_3d(self.region, self.rv3d, screen)
            origin = view3d_utils.region_2d_to_origin_3d(self.region, self.rv3d, screen)
            hit = self.cache.ray_cast(origin, direction, source=self.sources[0])
            return (hit.location.copy(), hit.normal.copy()) if hit else (None, None)
        point = view3d_utils.region_2d_to_location_3d(self.region, self.rv3d, screen, anchor)
        return point, None

    def mark_changed(self):
        self.changed = self._dirty = True
        self.preview()

    def surface_path(self):
        path = self.model.validate()
        if not self.sources:
            return _copy_path(path)
        return make_draw_path(path.points, path.normals, self.sources[0], self.cache,
                              samples=min(_MAX_POINTS, max(int(self.settings.get("seam_samples", 96)), len(path.points))),
                              smoothing=0.0, closed=path.closed, label=path.label)

    def preview(self, force=False):
        if not self._dirty or (not force and time.monotonic() - self._last_build < 0.08):
            return
        local = runtime.transform_path(self.surface_path(), self.obj.matrix_world.inverted_safe())
        runtime.store_path(self.obj, local)
        from . import adaptive_preview
        if getattr(self.props, "preview_enabled", True):
            if not adaptive_preview.update(self.obj, self.settings, self.context.scene, force=force):
                return
        else:
            runtime.rebuild_weld(self.obj, self.settings)
        self._dirty = False
        self._last_build = time.monotonic()

    def display(self):
        if self.closed:
            return
        help_text = "LMB drag: move | Ctrl+LMB: insert | Shift+LMB: extend | X: delete | S: smooth | R: resnap | Enter: confirm | Esc: cancel"
        if self.area:
            self.area.header_text_set("PadeeL-WeldForge | Edit Path | " + help_text)
            self.area.tag_redraw()
        if self.workspace:
            self.workspace.status_text_set(help_text + " | Shift+S: smooth all | Ctrl+Z: undo edit | C: loop | MMB: navigate")
        if self.overlay:
            self.overlay.controls = self.model.path.points
            self.overlay.selected = self.selected
            self.overlay.update(active=self.model.path,
                                hover=self.model.path.points[self.selected] if self.selected is not None else None,
                                radius=8, title="EDIT PATH | {} points | {}".format(len(self.model.path.points), "LOOP" if self.model.path.closed else "OPEN"),
                                lines=[self.message, "LMB: move | Ctrl+LMB: insert | Shift+LMB: extend endpoint",
                                       "X: delete | S: smooth selected | Shift+S: smooth all | R: resnap",
                                       "C: loop | Ctrl+Z: undo edit | Enter: confirm | Esc: cancel",
                                       "MMB / Shift+MMB / wheel: orbit, pan and zoom"])

    def confirm(self):
        if self.closed:
            return self._result or {"FINISHED"}
        if not self.changed:
            self._result = {"FINISHED"}
            self.close()
            return self._result
        from . import adaptive_preview
        self.preview(force=True)
        adaptive_preview.discard(self.obj)
        surface_path = self.surface_path()
        local = runtime.transform_path(surface_path, self.obj.matrix_world.inverted_safe())
        runtime.store_path(self.obj, local)
        runtime.rebuild_weld(self.obj, self.settings)
        self.obj["pws_manual_path"] = True
        controls = runtime.transform_path(self.model.path, self.obj.matrix_world.inverted_safe())
        self.obj["pws_edit_controls"] = json.dumps({"points": [list(p) for p in controls.points],
            "normals": [list(n) for n in controls.normals], "closed": controls.closed,
            "label": controls.label}, separators=(",", ":"), allow_nan=False)
        if self.sources and self.obj.pws_source_a in self.sources:
            if "pws_draw_reference" in self.obj:
                del self.obj["pws_draw_reference"]
            store_draw_reference(self.obj, surface_path, self.obj.pws_source_a)
        runtime.load_settings(self.obj, self.props)
        runtime.set_status(self.props, "Path updated: {} control points".format(len(self.model.path.points)))
        self._result = {"FINISHED"}
        self.close()
        return self._result

    def handle(self, context, event):
        if self.closed:
            return self._result or {"CANCELLED"}
        if not runtime.object_exists(self.obj) or self.obj.mode != "OBJECT":
            return self.cancel()
        kind, value = event.type, event.value
        if kind == "S" and value == "PRESS" and getattr(event, "ctrl", False):
            self.message = "Press Enter to finish this path edit before saving the file"
            self.display()
            return {"RUNNING_MODAL"}
        if kind in {"ESC", "RIGHTMOUSE"} and value == "PRESS":
            return self.cancel()
        if self._navigating and navigation_has_finished(event, self._navigation_button):
            self._navigating = False
            self._navigation_button = None
            self._dragging = False
        if kind in {"RET", "NUMPAD_ENTER"} and value == "PRESS":
            return self.confirm()
        navigation = is_navigation_button(event, self._navigation_button)
        if navigation or is_navigation_event(context, event):
            self._dragging = False
            if navigation and value == "PRESS":
                self._navigating, self._navigation_button = True, kind
            elif navigation and value == "RELEASE":
                self._navigating, self._navigation_button = False, None
            self.message = "Navigate, then click a point to resume editing"
            self.display()
            return {"PASS_THROUGH"}
        if self._navigating:
            return {"PASS_THROUGH"}
        if kind == "TIMER":
            self.preview()
            return {"RUNNING_MODAL"}
        if kind == "LEFTMOUSE" and value == "RELEASE":
            self._dragging = False
            self.preview(force=True)
            self.display()
            return {"RUNNING_MODAL"}
        try:
            if kind == "Z" and value == "PRESS" and getattr(event, "ctrl", False):
                if self.model.undo():
                    self.selected = min(self.selected or 0, len(self.model.path.points) - 1)
                    self.mark_changed()
                    self.message = "Previous path edit restored"
            elif kind in {"X", "DEL", "BACK_SPACE"} and value == "PRESS":
                if self.selected is not None:
                    self.model.checkpoint()
                    self.selected = self.model.delete(self.selected)
                    self.mark_changed()
                    self.message = "Control point removed"
            elif kind == "S" and value == "PRESS":
                indices = None if getattr(event, "shift", False) else [self.selected]
                self.model.checkpoint()
                previous = _copy_path(self.model.path)
                try:
                    self.model.smooth(indices)
                    if self.sources:
                        self.model.resnap(self.cache, self.sources, indices)
                except Exception:
                    self.model.path = previous
                    raise
                self.mark_changed()
                self.message = "Path smoothed and snapped to the source" if self.sources else "Path smoothed"
            elif kind == "R" and value == "PRESS":
                self.model.checkpoint()
                self.model.resnap(self.cache, self.sources)
                self.mark_changed()
                self.message = "Control points snapped to their source meshes"
            elif kind == "C" and value == "PRESS":
                self.model.checkpoint()
                self.model.toggle_closed()
                self.mark_changed()
                self.message = "Closed loop" if self.model.path.closed else "Open path"
            elif kind == "LEFTMOUSE" and value == "PRESS" and event_in_region(event, self.region):
                screen = self._screen(event)
                if getattr(event, "ctrl", False):
                    index, amount = self.nearest_segment(screen)
                    anchor = self.model.path.points[index].lerp(self.model.path.points[(index + 1) % len(self.model.path.points)], amount)
                    point, normal = self.point_at(screen, anchor)
                    if point is not None:
                        self.model.checkpoint()
                        self.selected = self.model.insert(index, point, normal)
                        self.mark_changed()
                        self.message = "Inserted control point"
                elif getattr(event, "shift", False):
                    if self.selected not in {0, len(self.model.path.points) - 1}:
                        raise ValueError("Select the first or last point, then Shift-click to extend it.")
                    point, normal = self.point_at(screen, self.model.path.points[self.selected])
                    if point is not None:
                        self.model.checkpoint()
                        self.selected = self.model.append(self.selected, point, normal)
                        self.mark_changed()
                        self.message = "Endpoint extended"
                else:
                    selected = self.pick(screen)
                    if selected is not None:
                        self.selected = selected
                        self.model.checkpoint()
                        self._dragging = True
                        self.message = "Moving point {}".format(selected + 1)
            elif kind in {"MOUSEMOVE", "INBETWEEN_MOUSEMOVE"} and self._dragging:
                if event_in_region(event, self.region):
                    point, normal = self.point_at(self._screen(event), self.model.path.points[self.selected])
                    if point is not None:
                        self.model.move(self.selected, point, normal)
                        self.mark_changed()
                else:
                    self._dragging = False
        except ValueError as exc:
            self.message = str(exc)
        self.display()
        return {"RUNNING_MODAL"}

    def cancel(self, context=None):
        if self.closed:
            return {"CANCELLED"}
        discarded = None
        try:
            from . import adaptive_preview
            if runtime.object_exists(self.obj):
                runtime.cancel_pending(self.obj)
                adaptive_preview.discard(self.obj)
                discarded = self.obj.data
                self.obj.data = self.original_mesh
                if self._heat_saved:
                    from .batch_edit import _restore_heat
                    _restore_heat(self.obj, self._heat_snapshot)
                    self._heat_snapshot = []
                    self._heat_saved = False
                for key in list(self.obj.keys()):
                    if key.startswith("pws_") and key not in self.metadata:
                        del self.obj[key]
                for key, value in self.metadata.items():
                    self.obj[key] = value
                _restore_modifiers(self.obj, self.modifiers)
            with runtime.suspend_updates():
                for key, value in self.panel_start.items():
                    if hasattr(self.props, key):
                        setattr(self.props, key, value)
            self.selection.restore(context or self.context)
            runtime._loaded_token = runtime.loaded_token_for(self.obj, self.props) if runtime.object_exists(self.obj) else None
            runtime.set_status(self.props, "Path edit cancelled; previous weld restored")
        finally:
            self._result = {"CANCELLED"}
            self.close()
            if discarded is not None and discarded != self.original_mesh:
                _discard_mesh(discarded)
        return {"CANCELLED"}

    def close(self):
        if self.closed:
            return
        self.closed = True
        _ACTIVE.discard(self)
        from .batch_edit import _dispose_heat
        _dispose_heat(self._heat_snapshot)
        self._heat_snapshot = []
        try:
            self.original_mesh.use_fake_user = self.original_fake
            _discard_mesh(self.original_mesh)
        except ReferenceError:
            pass
        try:
            with runtime.suspend_updates():
                self.props.live_update, self.props.auto_load = self.flags
        except (ReferenceError, AttributeError):
            pass
        if self.overlay:
            self.overlay.close()
            self.overlay = None
        if self._timer and self.wm:
            try:
                self.wm.event_timer_remove(self._timer)
            except (ReferenceError, RuntimeError, ValueError):
                pass
        try:
            if self.area:
                self.area.header_text_set(None)
                self.area.tag_redraw()
            if self.workspace:
                self.workspace.status_text_set(None)
            if self._cursor and self.window:
                self.window.cursor_modal_restore()
        except (ReferenceError, RuntimeError, AttributeError):
            pass
        self.cache = None


def is_active():
    return any(not session.closed for session in _ACTIVE)


def finalize_all():
    """Settle editor transactions before external save/render calls.

    Valid pending edits are committed at final quality; a failed edit rolls
    back atomically. Return error strings so the caller can report any rollback.
    """
    errors = []
    for session in list(_ACTIVE):
        try:
            session.confirm()
        except Exception as exc:
            errors.append(str(exc))
            try:
                session.cancel()
            except Exception as rollback_error:
                errors.append("Path rollback: " + str(rollback_error))
                session.close()
    return errors


def cancel_all(context=None):
    for session in list(_ACTIVE):
        try:
            session.cancel(context)
        except (ReferenceError, RuntimeError, AttributeError):
            session.close()


class PWS2_OT_EditPath(Operator):
    bl_idname = "pws.edit_path"
    bl_label = "Edit Path"
    bl_description = "Edit saved weld control points directly: move, insert, delete, smooth, extend or resnap"
    bl_options = {"REGISTER", "UNDO", "BLOCKING"}

    @classmethod
    def poll(cls, context):
        return (context.area is not None and context.area.type == "VIEW_3D"
                and context.mode == "OBJECT" and runtime.get_target_weld(context) is not None)

    def invoke(self, context, event):
        from . import draw_operator, interaction, game_bake
        if is_active() or draw_operator.is_active() or interaction.is_active() or game_bake.is_active():
            self.report({"WARNING"}, "Finish or cancel the active weld operation first")
            return {"CANCELLED"}
        try:
            self._session = PathEditSession(context, event)
            context.window_manager.modal_handler_add(self)
            return {"RUNNING_MODAL"}
        except Exception as exc:
            if getattr(self, "_session", None):
                self._session.cancel(context)
            self.report({"WARNING"}, str(exc))
            runtime.set_status(context.scene.pws_props, str(exc), True)
            return {"CANCELLED"}

    def modal(self, context, event):
        try:
            return self._session.handle(context, event)
        except Exception as exc:
            self._session.cancel(context)
            self.report({"WARNING"}, str(exc))
            runtime.set_status(context.scene.pws_props, str(exc), True)
            return {"CANCELLED"}

    def cancel(self, context):
        if getattr(self, "_session", None):
            self._session.cancel(context)


CLASSES = (PWS2_OT_EditPath,)
