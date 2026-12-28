# SPDX-License-Identifier: GPL-3.0-or-later
"""Scoped 3D stroke previews and a small viewport HUD for Blender 2.82+.

Drawing resources are optional: background operation and unavailable graphics
contexts must never prevent the drawing operator from managing its geometry.
"""

import math
import textwrap
import weakref

import bpy

from .compat_graphics import drawing_state as _drawing_state
from .compat_graphics import font_size as _font_size
from .compat_graphics import uniform_shader, line_shader, draw_lines

try:
    import blf
    import gpu
    from gpu_extras.batch import batch_for_shader
    from bpy_extras.view3d_utils import location_3d_to_region_2d
except ImportError:
    blf = gpu = batch_for_shader = location_3d_to_region_2d = None


_LIVE = weakref.WeakSet()
_UNSET = object()
_BLUE = (0.10, 0.76, 1.0, 0.92)
_GOLD = (1.0, 0.67, 0.19, 1.0)


def _pointer(value):
    try:
        return int(value.as_pointer()) if value is not None else None
    except (AttributeError, ReferenceError):
        return None


def _window_region(context):
    region = getattr(context, "region", None)
    if region is not None and getattr(region, "type", None) == "WINDOW":
        return region
    area = getattr(context, "area", None)
    return next((r for r in getattr(area, "regions", ()) if r.type == "WINDOW"), None)


def _coordinates(path):
    """Copy only finite positions; keep closed-loop preview topology explicit."""
    if path is None:
        return ()
    positions = []
    for point in getattr(path, "points", ()):
        co = tuple(float(value) for value in point[:3])
        if len(co) != 3 or not all(math.isfinite(value) for value in co):
            return ()
        positions.append(co)
    if len(positions) < 2:
        return ()

    # A tiny surface-normal bias avoids depth fighting with the source mesh.
    span = max(max(co[axis] for co in positions) - min(co[axis] for co in positions) for axis in range(3))
    bias = max(1e-7, span * 0.0001)
    normals = getattr(path, "normals", ())
    if normals and len(normals) == len(positions):
        lifted = []
        for co, normal in zip(positions, normals):
            values = tuple(float(value) for value in normal[:3])
            length = math.sqrt(sum(value * value for value in values))
            if len(values) == 3 and length > 1e-12 and math.isfinite(length):
                lifted.append(tuple(co[axis] + values[axis] * bias / length for axis in range(3)))
            else:
                lifted.append(co)
        positions = lifted
    if getattr(path, "closed", False) and positions[0] != positions[-1]:
        positions.append(positions[0])
    return tuple(positions)


class ViewportOverlay:
    """A disposable preview scoped to its originating 3D View area/region."""

    def __init__(self, context):
        self._area = getattr(context, "area", None)
        self._region = _window_region(context)
        self._area_pointer = _pointer(self._area)
        self._region_pointer = _pointer(self._region)
        self._handles = []
        self._closed = False
        self._disabled = False
        self._shader = None
        self._line_shader = None
        self._expanded_lines = False
        self._batches = None
        self._paths = []
        self._active = ()
        self._hover = None
        self._radius = 7.0
        self._title = "DRAW WELD"
        self._lines = []
        self.last_error = ""
        _LIVE.add(self)
        if bpy.app.background or gpu is None or self._area_pointer is None or self._region_pointer is None:
            return
        if getattr(self._area, "type", None) != "VIEW_3D":
            return
        try:
            self._handles.append(bpy.types.SpaceView3D.draw_handler_add(self._draw_paths, (), "WINDOW", "POST_VIEW"))
            self._handles.append(bpy.types.SpaceView3D.draw_handler_add(self._draw_hud, (), "WINDOW", "POST_PIXEL"))
        except (RuntimeError, ValueError, ReferenceError) as exc:
            self._fail(exc)
            self.close()

    @property
    def available(self):
        return bool(self._handles) and not self._closed and not self._disabled

    def update(self, paths=_UNSET, active=_UNSET, hover=_UNSET, radius=_UNSET, title=_UNSET, lines=_UNSET):
        if self._closed:
            return
        if paths is not _UNSET:
            self._paths = [co for co in (_coordinates(path) for path in (paths or ())) if co]
            self._batches = None
        if active is not _UNSET:
            self._active = _coordinates(active)
            self._batches = None
        if hover is not _UNSET:
            self._hover = None if hover is None else hover.copy()
        if radius is not _UNSET:
            value = float(radius)
            self._radius = max(3.0, min(80.0, value)) if math.isfinite(value) else 7.0
        if title is not _UNSET:
            self._title = str(title or "DRAW WELD")
        if lines is not _UNSET:
            self._lines = [str(line) for line in (lines or ())]
        self._redraw()

    def _redraw(self):
        try:
            if self._area is not None:
                self._area.tag_redraw()
        except (ReferenceError, AttributeError):
            pass

    def _in_view(self):
        if self._closed or self._disabled or not self._handles:
            return False
        context = bpy.context
        return (_pointer(context.area) == self._area_pointer and
                _pointer(context.region) == self._region_pointer and
                getattr(context.region, "type", None) == "WINDOW")

    def _get_shader(self):
        if self._shader is None:
            self._shader = uniform_shader()
        return self._shader

    def _get_line_shader(self):
        if self._line_shader is None:
            self._line_shader, self._expanded_lines = line_shader()
        return self._line_shader

    def _fail(self, exc):
        """Expose a preview failure once instead of losing the overlay silently."""
        self.last_error = str(exc) or type(exc).__name__
        self._disabled = True
        message = "Viewport preview unavailable: " + self.last_error
        print("PadeeL-WeldForge: " + message)
        try:
            props = bpy.context.scene.pws_props
            props.status_text = message
            props.status_error = True
        except (AttributeError, ReferenceError):
            pass

    def _draw_paths(self):
        if not self._in_view():
            return
        try:
            shader = self._get_line_shader()
            if self._batches is None:
                entries = [(coords, _BLUE, 2.0) for coords in self._paths]
                if self._active:
                    entries.append((self._active, _GOLD, 3.0))
                self._batches = [(batch_for_shader(shader, "LINE_STRIP", {"pos": coords}), color, width)
                                 for coords, color, width in entries]
            with _drawing_state("LESS_EQUAL"):
                for batch, color, width in self._batches:
                    draw_lines(shader, self._expanded_lines, batch, color, width, bpy.context.region)
        except Exception as exc:
            self._fail(exc)

    def _colored_shape(self, primitive, positions, color, width=1.5):
        if primitive in {"LINES", "LINE_STRIP"}:
            shader = self._get_line_shader()
            batch = batch_for_shader(shader, primitive, {"pos": positions})
            draw_lines(shader, self._expanded_lines, batch, color, width, bpy.context.region)
            return
        shader = self._get_shader()
        shader.bind()
        shader.uniform_float("color", color)
        batch_for_shader(shader, primitive, {"pos": positions}).draw(shader)

    def _draw_hud(self):
        if not self._in_view():
            return
        try:
            context = bpy.context
            region = context.region
            if region.width < 100 or region.height < 80:
                return
            with _drawing_state():
                self._draw_hover(context)
                margin, padding = 20.0, 13.0
                max_width = max(70.0, min(620.0, region.width - 2.0 * margin))
                chars = max(12, int((max_width - 2.0 * padding) / 6.5))
                lines = []
                for line in self._lines:
                    lines.extend(textwrap.wrap(line, width=chars) or [""])
                lines = lines[:10]
                _font_size(12)
                width = max([blf.dimensions(0, line)[0] for line in lines] + [190.0])
                _font_size(14)
                title = textwrap.shorten(self._title, width=chars, placeholder="…")
                width = min(max_width, max(width, blf.dimensions(0, title)[0]) + 2.0 * padding)
                height = 45.0 + 18.0 * len(lines)
                x, y = margin, 28.0
                right, top = x + width, y + height
                self._colored_shape("TRIS", [(x, y, 0), (right, y, 0), (right, top, 0),
                                             (x, y, 0), (right, top, 0), (x, top, 0)],
                                    (0.025, 0.035, 0.048, 0.86))
                self._colored_shape("TRIS", [(x, top - 3, 0), (right, top - 3, 0), (right, top, 0),
                                             (x, top - 3, 0), (right, top, 0), (x, top, 0)], _BLUE)
                blf.color(0, 0.92, 0.96, 1.0, 1.0)
                blf.position(0, x + padding, top - 26, 0)
                blf.draw(0, title)
                _font_size(12)
                blf.color(0, 0.76, 0.82, 0.89, 1.0)
                for index, line in enumerate(lines):
                    blf.position(0, x + padding, top - 46 - index * 18, 0)
                    blf.draw(0, line)
        except Exception as exc:
            self._fail(exc)

    def _draw_hover(self, context):
        if self._hover is None or context.region_data is None:
            return
        center = location_3d_to_region_2d(context.region, context.region_data, self._hover)
        if center is None:
            return
        radius = self._radius
        coords = [(center.x + radius * math.cos(index * math.tau / 32),
                   center.y + radius * math.sin(index * math.tau / 32), 0.0) for index in range(33)]
        self._colored_shape("LINE_STRIP", coords, _GOLD)
        self._colored_shape("LINES", [(center.x - 3, center.y, 0), (center.x + 3, center.y, 0),
                                      (center.x, center.y - 3, 0), (center.x, center.y + 3, 0)], _GOLD)

    def close(self):
        """Remove each handler once; safe after a closed area or partial setup."""
        if self._closed:
            return
        self._closed = True
        for handler in self._handles:
            try:
                bpy.types.SpaceView3D.draw_handler_remove(handler, "WINDOW")
            except (ValueError, RuntimeError, ReferenceError):
                pass
        self._handles.clear()
        self._batches = None
        self._shader = None
        self._line_shader = None
        self._paths.clear()
        self._active = ()
        self._hover = None
        self._redraw()
        self._area = self._region = None
        _LIVE.discard(self)


def close_all():
    """Release overlays before unregister, file load or undo teardown."""
    for overlay in list(_LIVE):
        overlay.close()
