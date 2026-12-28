# SPDX-License-Identifier: GPL-3.0-or-later
"""Small drawing adapters for Blender 2.82 and later.

Old OpenGL releases do not expose the state getters used by ``gpu.state``.
They use the bundled ``bgl`` module only while drawing. Newer versions use
the backend-neutral GPU API and never import bgl, which is absent in 5.x.
"""

from contextlib import contextmanager

import bpy
import blf
import gpu


def modern_state_available():
    state = getattr(gpu, "state", None)
    return state is not None and all(callable(getattr(state, name, None)) for name in (
        "blend_get", "blend_set", "depth_test_get", "depth_test_set",
        "depth_mask_get", "depth_mask_set",
    ))


def _legacy_gl():
    # Only legacy OpenGL Blender builds can use this fallback. Calling BGL on
    # a Metal or Vulkan context is not a meaningful substitute for gpu.state.
    if bpy.app.version >= (4, 0, 0):
        raise RuntimeError("This Blender build is missing the required GPU state API")
    import bgl
    return bgl


def _gl_value(gl, parameter, floating=False):
    buffer = gl.Buffer(gl.GL_FLOAT if floating else gl.GL_INT, 1)
    if floating:
        gl.glGetFloatv(parameter, buffer)
    else:
        gl.glGetIntegerv(parameter, buffer)
    return buffer[0]


@contextmanager
def drawing_state(depth_test="NONE"):
    """Restore blend, depth-test/write and line-width state on every exit."""
    if modern_state_available():
        state = gpu.state
        old = (state.blend_get(), state.depth_test_get(), state.depth_mask_get())
        get_width = getattr(state, "line_width_get", None)
        old_width = get_width() if callable(get_width) else None
        try:
            state.blend_set("ALPHA")
            state.depth_test_set(depth_test)
            state.depth_mask_set(False)
            yield
        finally:
            if old_width is not None:
                state.line_width_set(old_width)
            state.depth_mask_set(old[2])
            state.depth_test_set(old[1])
            state.blend_set(old[0])
        return

    gl = _legacy_gl()
    blend = bool(gl.glIsEnabled(gl.GL_BLEND))
    depth = bool(gl.glIsEnabled(gl.GL_DEPTH_TEST))
    old_depth_function = int(_gl_value(gl, gl.GL_DEPTH_FUNC))
    old_depth_mask = bool(_gl_value(gl, gl.GL_DEPTH_WRITEMASK))
    old_line_width = float(_gl_value(gl, gl.GL_LINE_WIDTH, floating=True))
    old_blend = tuple(int(_gl_value(gl, value)) for value in (
        gl.GL_BLEND_SRC_RGB, gl.GL_BLEND_DST_RGB, gl.GL_BLEND_SRC_ALPHA, gl.GL_BLEND_DST_ALPHA,
    ))
    old_equation = (
        int(_gl_value(gl, gl.GL_BLEND_EQUATION_RGB)),
        int(_gl_value(gl, gl.GL_BLEND_EQUATION_ALPHA)),
    )
    separate_blend = getattr(gl, "glBlendFuncSeparate", None)
    paired_factors = old_blend[:2] == old_blend[2:]
    standard_rgb = old_blend[:2] == (gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)
    changed_factors = False
    try:
        # Blender 2.82's bgl omits glBlendFuncSeparate. If an earlier draw
        # callback left different RGB/alpha factors, glBlendFunc cannot put
        # them back. Keep those factors intact: use their existing standard
        # RGB alpha blend, or draw opaque for an unusual incoming blend mode.
        alpha_supported = callable(separate_blend) or paired_factors or standard_rgb
        (gl.glEnable if alpha_supported else gl.glDisable)(gl.GL_BLEND)
        gl.glBlendEquationSeparate(gl.GL_FUNC_ADD, gl.GL_FUNC_ADD)
        if callable(separate_blend):
            separate_blend(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA,
                           gl.GL_ONE, gl.GL_ONE_MINUS_SRC_ALPHA)
            changed_factors = True
        elif paired_factors:
            gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)
            changed_factors = True
        if depth_test == "NONE":
            gl.glDisable(gl.GL_DEPTH_TEST)
        else:
            gl.glEnable(gl.GL_DEPTH_TEST)
            gl.glDepthFunc({"LESS_EQUAL": gl.GL_LEQUAL, "LESS": gl.GL_LESS,
                            "ALWAYS": gl.GL_ALWAYS}.get(depth_test, gl.GL_LEQUAL))
        gl.glDepthMask(False)
        yield
    finally:
        gl.glLineWidth(old_line_width)
        gl.glDepthMask(old_depth_mask)
        gl.glDepthFunc(old_depth_function)
        (gl.glEnable if depth else gl.glDisable)(gl.GL_DEPTH_TEST)
        gl.glBlendEquationSeparate(*old_equation)
        if changed_factors:
            if callable(separate_blend):
                separate_blend(*old_blend)
            else:
                gl.glBlendFunc(*old_blend[:2])
        (gl.glEnable if blend else gl.glDisable)(gl.GL_BLEND)


def uniform_shader():
    """Return a color shader whose position attribute accepts 3D coordinates."""
    for name in ("UNIFORM_COLOR", "3D_UNIFORM_COLOR"):
        try:
            return gpu.shader.from_builtin(name)
        except (ValueError, RuntimeError):
            pass
    raise RuntimeError("No supported uniform-color viewport shader is available")


def line_shader():
    """Prefer shader-expanded lines, which work consistently across backends."""
    try:
        return gpu.shader.from_builtin("POLYLINE_UNIFORM_COLOR"), True
    except (ValueError, RuntimeError):
        return uniform_shader(), False


def line_width_set(width):
    state = getattr(gpu, "state", None)
    method = getattr(state, "line_width_set", None)
    if callable(method) and modern_state_available():
        method(float(width))
    else:
        _legacy_gl().glLineWidth(float(width))


def draw_lines(shader, expanded, batch, color, width, region=None):
    shader.bind()
    shader.uniform_float("color", color)
    if expanded:
        state = getattr(gpu, "state", None)
        viewport_get = getattr(state, "viewport_get", None)
        if callable(viewport_get):
            viewport = viewport_get()
            size = (max(1, viewport[2]), max(1, viewport[3]))
        else:
            size = (max(1, getattr(region, "width", 1)), max(1, getattr(region, "height", 1)))
        shader.uniform_float("viewportSize", size)
        shader.uniform_float("lineWidth", float(width))
    else:
        line_width_set(width)
    batch.draw(shader)


def font_size(size, font_id=0):
    # Blender 4.0 removed the positional DPI argument. Older versions require
    # it, so avoid catching exceptions on every redraw in the common case.
    if bpy.app.version < (4, 0, 0):
        blf.size(font_id, size, 72)
    else:
        blf.size(font_id, size)
