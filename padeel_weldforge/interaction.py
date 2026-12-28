# SPDX-License-Identifier: GPL-3.0-or-later
"""Transactional size/roll adjustment shared by Generate, Draw and Adjust.

The owning operator installs its modal handler and forwards events to a session.
No transform or update operators are called here; preview geometry uses the
runtime directly. Only selection restoration may return an object to Edit Mode.
"""

import copy
import math
import time

import bpy

from . import runtime


_SESSIONS = set()
_REGION_EXCLUSIONS = {}
_MODIFIER_NAMES = ("PWS_Bevel", "PWS_Subsurf")
_NAVIGATION = {
    "WHEELUPMOUSE", "WHEELDOWNMOUSE", "WHEELINMOUSE", "WHEELOUTMOUSE",
    "TRACKPADPAN", "TRACKPADZOOM", "MOUSEROTATE", "MOUSESMARTZOOM",
    "NDOF_MOTION", "NUMPAD_0", "NUMPAD_1", "NUMPAD_2", "NUMPAD_3",
    "NUMPAD_4", "NUMPAD_5", "NUMPAD_6", "NUMPAD_7", "NUMPAD_8",
    "NUMPAD_9", "NUMPAD_PERIOD", "NUMPAD_PLUS", "NUMPAD_MINUS", "HOME",
    "NDOF_BUTTON_FIT", "NDOF_BUTTON_TOP", "NDOF_BUTTON_BOTTOM",
    "NDOF_BUTTON_LEFT", "NDOF_BUTTON_RIGHT", "NDOF_BUTTON_FRONT",
    "NDOF_BUTTON_BACK", "NDOF_BUTTON_ISO1", "NDOF_BUTTON_ISO2",
}
_EMULATED_NUMPAD = {"ZERO", "ONE", "TWO", "THREE", "FOUR", "FIVE", "SIX", "SEVEN", "EIGHT", "NINE"}


def is_navigation_button(event, active_button=None):
    """Keep native MMB and Alt-LMB navigation events out of the paint tool.

    Alt-LMB follows Blender's emulated-three-button/custom keymap behavior.
    Only its matching release is inherited from an earlier gesture: a fresh
    plain LMB press must be able to resume painting if Blender consumed release.
    """
    kind, value = event.type, event.value
    return kind == "MIDDLEMOUSE" or (
        kind == "LEFTMOUSE" and (
            getattr(event, "alt", False)
            or (active_button == "LEFTMOUSE" and value == "RELEASE")
        )
    )


def is_navigation_event(context, event):
    """Default viewport gestures and view keys, without changing their modifiers."""
    if event.type in _NAVIGATION:
        return True
    preferences = getattr(context, "preferences", None)
    inputs = getattr(preferences, "inputs", None)
    return event.type in _EMULATED_NUMPAD and bool(getattr(inputs, "use_emulate_numpad", False))


def navigation_has_finished(event, active_button):
    """Recover when a nested native navigation operator consumed its release.

    Newer Blender events expose the previous physical event. Blender 2.82 does
    not, so a fresh plain paint/confirm press is also an explicit handoff back
    to this tool. Mouse motion alone never resumes a paint gesture.
    """
    if active_button is None:
        return False
    if getattr(event, "type_prev", None) == active_button and getattr(event, "value_prev", None) == "RELEASE":
        return True
    return event.value == "PRESS" and (
        (event.type == "LEFTMOUSE" and not getattr(event, "alt", False))
        or event.type in {"RET", "NUMPAD_ENTER", "SPACE"}
    )


def _region_key(region):
    try:
        return region.as_pointer()
    except (AttributeError, ReferenceError):
        return id(region)


def _bounds(region):
    try:
        return (float(region.x), float(region.y), float(region.width), float(region.height))
    except (AttributeError, TypeError, ReferenceError):
        return None


def find_view_region(context):
    """Find the invoking 3D area's actual WINDOW region, excluding sidebars."""
    area = getattr(context, "area", None)
    current = getattr(context, "region", None)
    if area is not None and getattr(area, "type", None) == "VIEW_3D":
        windows = [region for region in area.regions if region.type == "WINDOW"]
        region = current if current in windows else (windows[0] if windows else None)
        if region is not None:
            # With Region Overlap enabled the WINDOW rectangle can extend
            # underneath the N-panel and toolbar. Those are not drawing space.
            _REGION_EXCLUSIONS[_region_key(region)] = [
                other for other in area.regions
                if other.type in {"UI", "TOOLS", "HEADER", "TOOL_HEADER"}
                and getattr(other, "width", 0) > 1 and getattr(other, "height", 0) > 1
            ]
        return region
    return current if getattr(current, "type", None) == "WINDOW" else None


def _mouse(event, region=None):
    x = getattr(event, "mouse_x", None)
    y = getattr(event, "mouse_y", None)
    if x is None:
        x = getattr(event, "mouse_region_x", 0) + getattr(region, "x", 0)
    if y is None:
        y = getattr(event, "mouse_region_y", 0) + getattr(region, "y", 0)
    return float(x), float(y)


def event_in_region(event, region):
    """Whether a window-coordinate event is in unobscured viewport space.

    A missing region is permitted for a controlled background test harness.
    """
    if region is None:
        return True
    bounds = _bounds(region)
    if bounds is None:
        return True
    x, y = _mouse(event, region)
    left, bottom, width, height = bounds
    if not (left <= x < left + width and bottom <= y < bottom + height):
        return False
    for other in _REGION_EXCLUSIONS.get(_region_key(region), ()):
        rectangle = _bounds(other)
        if rectangle is None:
            continue
        ox, oy, ow, oh = rectangle
        if ox <= x < ox + ow and oy <= y < oy + oh:
            return False
    return True


def _exists(obj):
    return runtime.object_exists(obj)


class SelectionSnapshot:
    """Selection and mode before creation, including an active editable weld."""
    def __init__(self, context):
        self.selected = list(getattr(context, "selected_objects", ()))
        self.active = context.view_layer.objects.active
        self.mode = getattr(self.active, "mode", "OBJECT") if self.active else "OBJECT"
        props = getattr(context.scene, "pws_props", None)
        self.active_weld = getattr(props, "active_weld", None)
        self.loaded_token = runtime._loaded_token

    def restore(self, context):
        view_layer = context.view_layer
        active = view_layer.objects.active
        if active is not None and active.mode != "OBJECT":
            try:
                bpy.ops.object.mode_set(mode="OBJECT")
            except (RuntimeError, ReferenceError):
                pass
        for obj in list(view_layer.objects):
            try:
                if obj.select_get():
                    obj.select_set(False)
            except (RuntimeError, ReferenceError):
                pass
        for obj in self.selected:
            if _exists(obj) and obj.name in view_layer.objects:
                try:
                    obj.select_set(True)
                except RuntimeError:
                    pass
        active = self.active if _exists(self.active) and self.active.name in view_layer.objects else None
        view_layer.objects.active = active
        if active is not None and self.mode != "OBJECT":
            try:
                active.select_set(True)
                bpy.ops.object.mode_set(mode=self.mode)
            except (RuntimeError, ReferenceError):
                pass


def _copy_value(value):
    if isinstance(value, bpy.types.ID):
        return value
    if hasattr(value, "to_dict"):
        return {key: _copy_value(item) for key, item in value.to_dict().items()}
    if hasattr(value, "to_list"):
        return [_copy_value(item) for item in value.to_list()]
    if isinstance(value, dict):
        return {key: _copy_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_copy_value(item) for item in value]
    return copy.deepcopy(value)


def _modifier_snapshot(obj):
    result = {}
    for modifier in obj.modifiers:
        if modifier.name not in _MODIFIER_NAMES:
            continue
        values = {}
        for prop in modifier.bl_rna.properties:
            name = prop.identifier
            if name in {"rna_type", "name", "type"} or prop.is_readonly or prop.type == "COLLECTION":
                continue
            try:
                value = getattr(modifier, name)
                if prop.is_array:
                    value = tuple(value)
                elif prop.type == "POINTER" and value is not None and not isinstance(value, bpy.types.ID):
                    continue
                elif isinstance(value, set):
                    value = set(value)
                values[name] = value
            except (AttributeError, TypeError, RuntimeError):
                pass
        result[modifier.name] = (modifier.type, values)
    return result


def _restore_modifiers(obj, snapshot):
    for name in _MODIFIER_NAMES:
        modifier = obj.modifiers.get(name)
        saved = snapshot.get(name)
        if saved is None:
            if modifier is not None:
                obj.modifiers.remove(modifier)
            continue
        kind, values = saved
        if modifier is None:
            modifier = obj.modifiers.new(name, kind)
        for key, value in values.items():
            try:
                setattr(modifier, key, value)
            except (TypeError, AttributeError, RuntimeError):
                pass


def _discard_mesh(mesh):
    try:
        if mesh is None or mesh.users != 0:
            return
        materials = list(mesh.materials)
        bpy.data.meshes.remove(mesh)
        for material in materials:
            if material is not None and material.users == 0 and material.get("pws_material"):
                bpy.data.materials.remove(material)
    except (ReferenceError, RuntimeError):
        pass


def is_active():
    return any(not session.closed for session in _SESSIONS)


def cancel_all(context=None):
    """Rollback active previews before unregister, load or native Undo/Redo."""
    for session in tuple(_SESSIONS):
        try:
            session.cancel(context or session.context)
        except Exception:
            session.close(context or session.context)
    _REGION_EXCLUSIONS.clear()


def finalize_all():
    """Accept the visible adjustment before an external save or render."""
    errors = []
    for session in tuple(_SESSIONS):
        if session.closed:
            continue
        try:
            session._build(force=True)
            session._write_panel(session._records[0]["current"])
            session.props.active_weld = session.targets[0]
            runtime._loaded_token = runtime.loaded_token_for(session.targets[0], session.props)
            session._pending.clear()
            session._result = {"FINISHED"}
            session.close(session.context)
        except Exception as exc:
            errors.append(str(exc))
            session.cancel(session.context)
    return errors


class AdjustSession:
    """A size-then-roll modal transaction over one weld or a new weld batch."""
    def __init__(self, context, event, targets, created=False, selection=None, panel_start=None):
        if is_active():
            raise ValueError("Finish or cancel the current weld adjustment first.")
        self.context = context
        self.scene = context.scene
        self.props = context.scene.pws_props
        self.area = getattr(context, "area", None)
        self.workspace = getattr(context, "workspace", None)
        self.window = getattr(context, "window", None)
        self.window_manager = getattr(context, "window_manager", None)
        self.region = find_view_region(context)
        self.created = bool(created)
        self.selection = selection or SelectionSnapshot(context)
        self.panel_start = copy.deepcopy(panel_start if panel_start is not None else runtime.settings_from_props(self.props))
        self._flags = (self.props.live_update, self.props.auto_load)
        self._active_weld = self.selection.active_weld
        self._loaded_token = self.selection.loaded_token
        self._records = []
        self._held_meshes = {}
        self._pending = {}
        self._timer = None
        self._cursor_set = False
        self._navigating = False
        self._navigation_button = None
        self._dirty = False
        self._last_build = 0.0
        self._scale = 1.0
        self._roll_delta = 0.0
        self._anchor = None
        self._anchor_scale = 1.0
        self._anchor_roll = 0.0
        self.stage = "SIZE"
        self.error = ""
        self.closed = False
        self._result = None
        unique = []
        seen = set()
        for obj in targets:
            if not _exists(obj) or obj.type != "MESH" or not obj.get("pws_is_weld"):
                raise ValueError("Select an editable weld to adjust.")
            if obj.mode != "OBJECT":
                raise ValueError("Return to Object Mode before adjusting a weld.")
            token = runtime.token_for(obj)
            if token not in seen:
                seen.add(token)
                unique.append(obj)
        if not unique:
            raise ValueError("No welds are available to adjust.")
        self.targets = unique
        current_panel = runtime.settings_from_props(self.props)
        try:
            for index, obj in enumerate(unique):
                from . import adaptive_preview
                adaptive_preview.discard(obj)
                token = runtime.token_for(obj)
                job = runtime._pending.pop(token, None)
                if job is not None:
                    self._pending[token] = dict(job, settings=copy.deepcopy(job["settings"]), keys=set(job["keys"]))
                base = dict(current_panel)
                base.update(job["settings"] if job else runtime.read_settings(obj))
                if not self.created and index == 0:
                    base.update(current_panel)
                record = {"object": obj, "base": copy.deepcopy(base), "current": copy.deepcopy(base)}
                if not self.created:
                    mesh = obj.data
                    record.update(
                        mesh=mesh,
                        metadata={key: _copy_value(obj[key]) for key in obj.keys() if key.startswith("pws_")},
                        modifiers=_modifier_snapshot(obj),
                    )
                    key = mesh.as_pointer()
                    if key not in self._held_meshes:
                        self._held_meshes[key] = (mesh, mesh.use_fake_user)
                        # Besides preventing removal, this makes runtime copy
                        # owned material before editing the preview mesh.
                        mesh.use_fake_user = True
                self._records.append(record)
            with runtime.suspend_updates():
                self.props.live_update = False
                self.props.auto_load = False
            self._dirty = not self.created
            self._write_panel(self._records[0]["current"])
            invoking_region = getattr(context, "region", None)
            if getattr(invoking_region, "type", "WINDOW") == "WINDOW" and event_in_region(event, self.region):
                self._anchor = _mouse(event, self.region)[0]
            if self.window is not None:
                try:
                    self.window.cursor_modal_set("SCROLL_X")
                    self._cursor_set = True
                except (AttributeError, RuntimeError):
                    pass
            if self.window_manager is not None and self.window is not None:
                try:
                    self._timer = self.window_manager.event_timer_add(0.08, window=self.window)
                except (AttributeError, TypeError, RuntimeError):
                    pass
            _SESSIONS.add(self)
            self._header()
        except Exception:
            self.cancel(context)
            raise

    def _write_panel(self, settings):
        with runtime.suspend_updates():
            for key, value in settings.items():
                if hasattr(self.props, key):
                    setattr(self.props, key, value)

    def _header(self):
        primary = self._records[0]["current"]
        if self.stage == "SIZE":
            text = "PadeeL-WeldForge • UKURAN {:.4f} | Gerakkan mouse | Klik/Enter: Rotasi | MMB: Orbit | Shift+MMB: Geser | Roda: Zoom | Esc: Batal".format(primary["width"])
        else:
            text = "PadeeL-WeldForge • ROTASI {:.1f}° | Gerakkan mouse | Klik/Enter: Selesai | MMB: Orbit | Shift+MMB: Geser | Roda: Zoom | Esc: Batal".format(math.degrees(primary.get("roll", 0.0)))
        try:
            if self.area is not None:
                self.area.header_text_set(text)
                self.area.tag_redraw()
            if self.workspace is not None:
                self.workspace.status_text_set(text)
        except (ReferenceError, RuntimeError, AttributeError):
            pass

    def _limits(self, name, default):
        try:
            prop = self.props.bl_rna.properties[name]
            return prop.hard_min, prop.hard_max
        except (AttributeError, KeyError):
            return default

    def _update_values(self, mouse_x):
        delta = mouse_x - self._anchor
        if self.stage == "SIZE":
            scale = self._anchor_scale * math.exp(max(-8.0, min(8.0, delta * 0.008)))
            lower, upper = 0.0, float("inf")
            for record in self._records:
                for name in ("width", "thickness"):
                    minimum, maximum = self._limits(name, (0.00001, 10.0))
                    base = max(1.0e-12, record["base"][name])
                    lower, upper = max(lower, minimum / base), min(upper, maximum / base)
            self._scale = max(lower, min(upper, scale))
        else:
            roll_delta = self._anchor_roll + delta * 0.01
            minimum, maximum = self._limits("roll", (-math.tau, math.tau))
            lower = max(minimum - record["base"].get("roll", 0.0) for record in self._records)
            upper = min(maximum - record["base"].get("roll", 0.0) for record in self._records)
            self._roll_delta = max(lower, min(upper, roll_delta))
        for record in self._records:
            record["current"]["width"] = record["base"]["width"] * self._scale
            record["current"]["thickness"] = record["base"]["thickness"] * self._scale
            record["current"]["roll"] = record["base"].get("roll", 0.0) + self._roll_delta
        self._write_panel(self._records[0]["current"])
        self._dirty = True

    def _build(self, force=False):
        from . import adaptive_preview
        if not self._dirty:
            if force:
                for record in self._records:
                    adaptive_preview.finish(record["object"])
            return
        if not force and time.monotonic() - self._last_build < 0.08:
            return
        all_built = True
        for record in self._records:
            obj = record["object"]
            if not _exists(obj):
                raise ValueError("A weld was removed during adjustment.")
            runtime.cancel_pending(obj)
            if self.props.preview_enabled and not force:
                all_built = adaptive_preview.update(obj, record["current"], scene=self.scene) and all_built
            else:
                runtime.rebuild_weld(obj, record["current"])
        self._last_build = time.monotonic()
        self._dirty = not all_built

    def _reset_anchor(self):
        self._anchor = None
        self._anchor_scale = self._scale
        self._anchor_roll = self._roll_delta

    def handle(self, context, event):
        if self.closed:
            return self._result or {"CANCELLED"}
        try:
            if not all(_exists(obj) for obj in self.targets):
                raise ValueError("A weld was removed during adjustment.")
            kind, value = event.type, getattr(event, "value", "PRESS")
            if kind in {"ESC", "RIGHTMOUSE"} and value == "PRESS":
                return self.cancel(context)
            if navigation_has_finished(event, self._navigation_button):
                self._navigating, self._navigation_button = False, None
                self._reset_anchor()
            if kind == "WINDOW_DEACTIVATE":
                self._navigating, self._navigation_button = False, None
                self._reset_anchor()
                return {"PASS_THROUGH"}
            if is_navigation_button(event, self._navigation_button):
                if value == "PRESS":
                    self._navigating, self._navigation_button = True, kind
                elif value == "RELEASE":
                    self._navigating, self._navigation_button = False, None
                self._reset_anchor()
                return {"PASS_THROUGH"}
            if is_navigation_event(context, event):
                self._reset_anchor()
                return {"PASS_THROUGH"}
            if self._navigating:
                return {"PASS_THROUGH"}
            if kind in {"LEFTMOUSE", "RET", "NUMPAD_ENTER", "SPACE"} and value == "PRESS":
                if kind == "LEFTMOUSE" and not event_in_region(event, self.region):
                    return {"RUNNING_MODAL"}
                self._build(force=True)
                if self.stage == "SIZE":
                    self.stage = "ROLL"
                    self._reset_anchor()
                    if event_in_region(event, self.region):
                        self._anchor = _mouse(event, self.region)[0]
                    self._header()
                    return {"RUNNING_MODAL"}
                self._write_panel(self._records[0]["current"])
                self.props.active_weld = self.targets[0]
                runtime._loaded_token = runtime.loaded_token_for(self.targets[0], self.props)
                self._pending.clear()
                self._result = {"FINISHED"}
                self.close(context)
                runtime.set_status(self.props, "Ukuran dan rotasi las diperbarui")
                return self._result
            if kind == "MOUSEMOVE":
                if not event_in_region(event, self.region):
                    self._reset_anchor()
                    return {"RUNNING_MODAL"}
                x = _mouse(event, self.region)[0]
                if self._anchor is None:
                    self._anchor = x
                    self._anchor_scale, self._anchor_roll = self._scale, self._roll_delta
                else:
                    self._update_values(x)
                    self._build()
                self._header()
            elif kind == "TIMER":
                timer = getattr(event, "timer", None)
                if timer is None or timer == self._timer:
                    self._build()
            return {"RUNNING_MODAL"}
        except Exception as exc:
            self.error = str(exc) or type(exc).__name__
            self.cancel(context)
            try:
                runtime.set_status(self.props, self.error, True)
            except (ReferenceError, AttributeError):
                pass
            return {"CANCELLED"}

    def cancel(self, context=None):
        if self.closed:
            return self._result or {"CANCELLED"}
        context = context or self.context
        discarded = []
        try:
            for record in self._records:
                obj = record["object"]
                if not _exists(obj):
                    continue
                from . import adaptive_preview, heat_zone
                adaptive_preview.discard(obj)
                runtime.cancel_pending(obj)
                if self.created:
                    runtime.remove_weld(obj)
                    continue
                current = obj.data
                try:
                    original = record["mesh"]
                    obj.data = original
                except ReferenceError:
                    continue
                if current != original:
                    discarded.append(current)
                for key in list(obj.keys()):
                    if key.startswith("pws_") and key not in record["metadata"]:
                        del obj[key]
                for key, value in record["metadata"].items():
                    obj[key] = value
                _restore_modifiers(obj, record["modifiers"])
                heat_zone.sync_heat_zone(obj, runtime.normalize_settings(runtime.read_settings(obj)), context=context)
            try:
                self.selection.restore(context)
            except (ReferenceError, RuntimeError, AttributeError):
                pass
            self._write_panel(self.panel_start)
            selected = context.view_layer.objects.active
            if _exists(selected) and selected.get("pws_is_weld"):
                self.props.active_weld = selected
                # Preserve unapplied panel values until selection changes; the
                # polling auto-load must not replace them after rollback.
                runtime._loaded_token = runtime.loaded_token_for(selected, self.props)
            else:
                self.props.active_weld = self._active_weld if _exists(self._active_weld) else None
                runtime._loaded_token = self._loaded_token if _exists(self._active_weld) else None
            for token, job in self._pending.items():
                if _exists(job["object"]):
                    runtime._pending[token] = dict(job, when=time.monotonic() + 0.18)
            runtime.set_status(self.props, "Penyesuaian dibatalkan; kondisi sebelumnya dipulihkan")
        except (ReferenceError, RuntimeError, AttributeError):
            # A file-load/undo may already have invalidated a captured RNA.
            # Cleanup still releases all surviving resources and UI state.
            pass
        finally:
            self._result = {"CANCELLED"}
            self.close(context)
            for mesh in discarded:
                _discard_mesh(mesh)
        return self._result

    def close(self, context=None):
        """Release transaction resources and UI state; safe to call repeatedly."""
        if self.closed:
            return
        self.closed = True
        _SESSIONS.discard(self)
        for mesh, fake_user in self._held_meshes.values():
            try:
                mesh.use_fake_user = fake_user
                _discard_mesh(mesh)
            except ReferenceError:
                pass
        self._held_meshes.clear()
        try:
            with runtime.suspend_updates():
                self.props.live_update, self.props.auto_load = self._flags
        except (ReferenceError, AttributeError):
            pass
        if self._timer is not None and self.window_manager is not None:
            try:
                self.window_manager.event_timer_remove(self._timer)
            except (ReferenceError, RuntimeError, ValueError):
                pass
            self._timer = None
        try:
            if self.area is not None:
                self.area.header_text_set(None)
                self.area.tag_redraw()
            if self.workspace is not None:
                self.workspace.status_text_set(None)
        except (ReferenceError, RuntimeError, AttributeError):
            pass
        if self._cursor_set and self.window is not None:
            try:
                self.window.cursor_modal_restore()
            except (ReferenceError, RuntimeError, AttributeError):
                pass
            self._cursor_set = False
