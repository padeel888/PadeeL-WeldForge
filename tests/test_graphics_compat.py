"""Native material checks plus controlled GPU adapter contract tests.

Run with Blender 2.82+ --background --factory-startup --python-exit-code 1.
Material nodes are real Blender datablocks. GPU state restoration and shader
selection use explicit test doubles because background mode has no viewport.
"""

import copy
import importlib
import math
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace

import bpy
from mathutils import Vector


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "weldforge_graphics_test"
package = ModuleType(PACKAGE)
package.__path__ = [str(ROOT / "padeel_weldforge")]
sys.modules[PACKAGE] = package
materials = importlib.import_module(PACKAGE + ".materials")
graphics = importlib.import_module(PACKAGE + ".compat_graphics")
overlays = importlib.import_module(PACKAGE + ".overlays")


def props(**overrides):
    values = dict(
        material_preset="STAINLESS_STEEL", weld_color=(0.65, 0.69, 0.73, 1),
        metallic=1.0, roughness=0.26, width=0.012, thickness=0.004,
        heat_tint=0.22, bump_strength=0.18, use_emission=False,
        emission_color=(1, 0.16, 0.025, 1), emission_strength=4.2,
    )
    values.update(overrides)
    return SimpleNamespace(**values)


def close(a, b, tolerance=1e-5):
    assert abs(a - b) <= tolerance, (a, b)


def check_emission(mat, value):
    bsdf = mat.node_tree.nodes["Weld metal"]
    strength = bsdf.inputs.get("Emission Strength")
    if strength is not None:
        close(strength.default_value, value)
        color = bsdf.inputs.get("Emission Color")
        if color is None:
            color = bsdf.inputs.get("Emission")
        assert color is not None
    else:
        # Old Principled must be dark itself; the separate emission owns the
        # intensity so off really means off and values >1 remain available.
        color = bsdf.inputs.get("Emission")
        assert color is not None
        assert all(abs(c) < 1e-8 for c in color.default_value[:3])
        close(mat.node_tree.nodes["Hot metal glow"].inputs["Strength"].default_value, value)
        output = mat.node_tree.nodes["Weld surface"]
        assert output.inputs["Surface"].links[0].from_node.type == "ADD_SHADER"


def test_material_native():
    source = bpy.data.materials.new("Original artist material")
    source.use_nodes = True
    original_nodes = tuple((node.name, node.type) for node in source.node_tree.nodes)
    mat = materials.build_weld_material(props(), material=source, name="Compatibility metal")
    assert mat != source and tuple((node.name, node.type) for node in source.node_tree.nodes) == original_nodes
    assert mat.get("pws_material")
    assert mat.node_tree.nodes["Weld surface"].inputs["Surface"].is_linked
    assert mat.node_tree.nodes["Weld metal"].inputs["Base Color"].is_linked
    assert mat.node_tree.nodes["Weld metal"].inputs["Normal"].is_linked
    check_emission(mat, 0.0)

    enabled = props(use_emission=True)
    assert materials.build_weld_material(enabled, material=mat) == mat
    check_emission(mat, 4.2)
    assert materials.build_weld_material(props(), material=mat) == mat
    check_emission(mat, 0.0)

    mesh_a = bpy.data.meshes.new("First independent owner")
    mesh_b = bpy.data.meshes.new("Second independent owner")
    mesh_a.materials.append(mat)
    mesh_b.materials.append(mat)
    assert mat.users == 2
    original_roughness = mat.roughness
    changed = materials.build_weld_material(props(roughness=0.7), material=mat)
    assert changed != mat
    close(mat.roughness, original_roughness)
    close(changed.roughness, 0.7)
    bpy.data.meshes.remove(mesh_a)
    bpy.data.meshes.remove(mesh_b)
    for item in (source, mat, changed):
        bpy.data.materials.remove(item)


class ModernState:
    def __init__(self):
        self.blend = "ADDITIVE"
        self.depth = "GREATER"
        self.mask = True
        self.width = 1.75

    def blend_get(self): return self.blend
    def blend_set(self, value): self.blend = value
    def depth_test_get(self): return self.depth
    def depth_test_set(self, value): self.depth = value
    def depth_mask_get(self): return self.mask
    def depth_mask_set(self, value): self.mask = value
    def line_width_get(self): return self.width
    def line_width_set(self, value): self.width = value
    def viewport_get(self): return (20, 10, 1100, 700)


class LegacyGL:
    names = (
        "GL_FLOAT", "GL_INT", "GL_BLEND", "GL_DEPTH_TEST", "GL_DEPTH_FUNC",
        "GL_DEPTH_WRITEMASK", "GL_LINE_WIDTH", "GL_BLEND_SRC_RGB",
        "GL_BLEND_DST_RGB", "GL_BLEND_SRC_ALPHA", "GL_BLEND_DST_ALPHA",
        "GL_BLEND_EQUATION_RGB", "GL_BLEND_EQUATION_ALPHA", "GL_FUNC_ADD",
        "GL_SRC_ALPHA", "GL_ONE_MINUS_SRC_ALPHA", "GL_ONE", "GL_LEQUAL",
        "GL_LESS", "GL_ALWAYS",
    )

    def __init__(self, separate=True):
        for index, name in enumerate(self.names, 100):
            setattr(self, name, index)
        if not separate:
            self.glBlendFuncSeparate = None
        self.enabled = {self.GL_DEPTH_TEST}
        self.values = {
            self.GL_DEPTH_FUNC: 50,
            self.GL_DEPTH_WRITEMASK: 1,
            self.GL_LINE_WIDTH: 1.75,
            self.GL_BLEND_SRC_RGB: 51,
            self.GL_BLEND_DST_RGB: 52,
            self.GL_BLEND_SRC_ALPHA: 53,
            self.GL_BLEND_DST_ALPHA: 54,
            self.GL_BLEND_EQUATION_RGB: 55,
            self.GL_BLEND_EQUATION_ALPHA: 56,
        }

    def Buffer(self, kind, count): return [0] * count
    def glIsEnabled(self, name): return int(name in self.enabled)
    def glEnable(self, name): self.enabled.add(name)
    def glDisable(self, name): self.enabled.discard(name)
    def glGetIntegerv(self, name, result): result[0] = self.values[name]
    def glGetFloatv(self, name, result): result[0] = self.values[name]
    def glLineWidth(self, value): self.values[self.GL_LINE_WIDTH] = value
    def glDepthMask(self, value): self.values[self.GL_DEPTH_WRITEMASK] = value
    def glDepthFunc(self, value): self.values[self.GL_DEPTH_FUNC] = value
    def glBlendEquationSeparate(self, rgb, alpha):
        self.values[self.GL_BLEND_EQUATION_RGB] = rgb
        self.values[self.GL_BLEND_EQUATION_ALPHA] = alpha
    def glBlendFunc(self, source, destination):
        for name, value in zip((self.GL_BLEND_SRC_RGB, self.GL_BLEND_DST_RGB,
                                self.GL_BLEND_SRC_ALPHA, self.GL_BLEND_DST_ALPHA),
                               (source, destination, source, destination)):
            self.values[name] = value
    def glBlendFuncSeparate(self, src_rgb, dst_rgb, src_alpha, dst_alpha):
        for name, value in zip((self.GL_BLEND_SRC_RGB, self.GL_BLEND_DST_RGB,
                                self.GL_BLEND_SRC_ALPHA, self.GL_BLEND_DST_ALPHA),
                               (src_rgb, dst_rgb, src_alpha, dst_alpha)):
            self.values[name] = value


def test_state_restoration():
    original_gpu, original_legacy = graphics.gpu, graphics._legacy_gl
    try:
        state = ModernState()
        before = copy.deepcopy(state.__dict__)
        graphics.gpu = SimpleNamespace(state=state)
        assert graphics.modern_state_available()
        try:
            with graphics.drawing_state("LESS_EQUAL"):
                assert (state.blend, state.depth, state.mask) == ("ALPHA", "LESS_EQUAL", False)
                graphics.line_width_set(3)
                raise ValueError("simulated draw failure")
        except ValueError:
            pass
        assert state.__dict__ == before

        gl = LegacyGL()
        before = copy.deepcopy((gl.enabled, gl.values))
        graphics.gpu = SimpleNamespace()
        graphics._legacy_gl = lambda: gl
        assert not graphics.modern_state_available()
        try:
            with graphics.drawing_state("LESS_EQUAL"):
                assert gl.GL_BLEND in gl.enabled and gl.GL_DEPTH_TEST in gl.enabled
                assert gl.values[gl.GL_DEPTH_FUNC] == gl.GL_LEQUAL
                assert not gl.values[gl.GL_DEPTH_WRITEMASK]
                graphics.line_width_set(3)
                raise ValueError("simulated legacy draw failure")
        except ValueError:
            pass
        assert (gl.enabled, gl.values) == before
        with graphics.drawing_state("NONE"):
            assert gl.GL_DEPTH_TEST not in gl.enabled
        assert (gl.enabled, gl.values) == before

        # Actual 2.82 BGL has no glBlendFuncSeparate. Different incoming
        # RGB/alpha factors must survive even when the preview is drawn opaque.
        gl = LegacyGL(separate=False)
        graphics._legacy_gl = lambda: gl
        before = copy.deepcopy((gl.enabled, gl.values))
        with graphics.drawing_state():
            assert gl.GL_BLEND not in gl.enabled
        assert (gl.enabled, gl.values) == before

        # Matching RGB/alpha factors can be safely changed and fully restored.
        gl.values[gl.GL_BLEND_SRC_ALPHA] = gl.values[gl.GL_BLEND_SRC_RGB]
        gl.values[gl.GL_BLEND_DST_ALPHA] = gl.values[gl.GL_BLEND_DST_RGB]
        before = copy.deepcopy((gl.enabled, gl.values))
        with graphics.drawing_state():
            assert gl.GL_BLEND in gl.enabled
            assert gl.values[gl.GL_BLEND_SRC_RGB] == gl.GL_SRC_ALPHA
        assert (gl.enabled, gl.values) == before

        # A normal alpha RGB blend does not need changing even if its alpha
        # channel factors differ, which keeps the translucent HUD available.
        gl.values[gl.GL_BLEND_SRC_RGB] = gl.GL_SRC_ALPHA
        gl.values[gl.GL_BLEND_DST_RGB] = gl.GL_ONE_MINUS_SRC_ALPHA
        before = copy.deepcopy((gl.enabled, gl.values))
        with graphics.drawing_state():
            assert gl.GL_BLEND in gl.enabled
        assert (gl.enabled, gl.values) == before
    finally:
        graphics.gpu, graphics._legacy_gl = original_gpu, original_legacy


class Shader:
    def __init__(self, name):
        self.name = name
        self.uniforms = {}
        self.bound = False
    def bind(self): self.bound = True
    def uniform_float(self, name, value): self.uniforms[name] = value


def test_shader_and_font_adapters():
    old_gpu, old_bpy, old_blf = graphics.gpu, graphics.bpy, graphics.blf
    try:
        attempted = []
        def factory(name):
            attempted.append(name)
            if name != "3D_UNIFORM_COLOR":
                raise ValueError("unsupported old shader")
            return Shader(name)
        graphics.gpu = SimpleNamespace(shader=SimpleNamespace(from_builtin=factory))
        shader, expanded = graphics.line_shader()
        assert shader.name == "3D_UNIFORM_COLOR" and not expanded
        assert "POLYLINE_UNIFORM_COLOR" in attempted

        graphics.gpu = SimpleNamespace(state=ModernState(), shader=SimpleNamespace(from_builtin=Shader))
        shader, expanded = graphics.line_shader()
        assert expanded
        draws = []
        batch = SimpleNamespace(draw=lambda value: draws.append(value))
        graphics.draw_lines(shader, expanded, batch, (1, 0.5, 0, 1), 3.0)
        assert draws == [shader] and shader.bound
        assert shader.uniforms["viewportSize"] == (1100, 700)
        close(shader.uniforms["lineWidth"], 3.0)

        sizes = []
        graphics.blf = SimpleNamespace(size=lambda *args: sizes.append(args))
        graphics.bpy = SimpleNamespace(app=SimpleNamespace(version=(2, 82, 0)))
        graphics.font_size(12)
        graphics.bpy = SimpleNamespace(app=SimpleNamespace(version=(5, 3, 1)))
        graphics.font_size(14)
        assert sizes == [(0, 12, 72), (0, 14)]
    finally:
        graphics.gpu, graphics.bpy, graphics.blf = old_gpu, old_bpy, old_blf


def test_overlay_lifecycle():
    redraws = []
    area = SimpleNamespace(type="VIEW_3D", tag_redraw=lambda: redraws.append(True), regions=[])
    context = SimpleNamespace(area=area, region=None)
    overlay = overlays.ViewportOverlay(context)
    points = [Vector((0, 0, 0)), Vector((1, 0, 0)), Vector((1, 1, 0))]
    path = SimpleNamespace(points=points, normals=[Vector((0, 0, 1))] * 3, closed=True)
    before = [tuple(point) for point in points]
    overlay.update(paths=[path], active=path, hover=points[0], title="Compatibility", lines=["Draw test"])
    assert overlay._paths[0][0] == overlay._paths[0][-1]
    assert before == [tuple(point) for point in points]
    assert overlay._paths[0][0][2] > 0
    overlay._fail(ValueError("simulated preview error"))
    assert overlay.last_error == "simulated preview error" and overlay._disabled
    overlay.close()
    overlay.close()
    overlays.close_all()
    assert not overlays._LIVE and not overlay._handles


def test_native_graphics_api():
    assert all(hasattr(graphics.blf, name) for name in ("size", "color", "position", "draw"))
    if not graphics.modern_state_available():
        gl = graphics._legacy_gl()
        names = (
            "Buffer", "glGetIntegerv", "glGetFloatv", "glIsEnabled",
            "glEnable", "glDisable", "glBlendFunc", "glBlendEquationSeparate",
            "glDepthMask", "glDepthFunc", "glLineWidth", "GL_BLEND",
            "GL_DEPTH_TEST", "GL_DEPTH_FUNC", "GL_DEPTH_WRITEMASK", "GL_LINE_WIDTH",
            "GL_BLEND_SRC_RGB", "GL_BLEND_DST_RGB", "GL_BLEND_SRC_ALPHA", "GL_BLEND_DST_ALPHA",
            "GL_BLEND_EQUATION_RGB", "GL_BLEND_EQUATION_ALPHA", "GL_FUNC_ADD",
            "GL_SRC_ALPHA", "GL_ONE_MINUS_SRC_ALPHA", "GL_ONE", "GL_LEQUAL", "GL_LESS", "GL_ALWAYS",
        )
        missing = [name for name in names if not hasattr(gl, name)]
        assert not missing, missing
        # Reading legacy builtin source does not require a GPU draw context.
        source = graphics.gpu.shader.code_from_builtin("3D_UNIFORM_COLOR")
        assert source.get("vertex_shader") and source.get("fragment_shader")


def main():
    tests = (
        ("Native owned materials, Glow toggle/intensity and shared-data isolation", test_material_native),
        ("Modern/legacy GPU state restored after drawing errors", test_state_restoration),
        ("Legacy/current shaders, polyline uniforms and BLF signatures", test_shader_and_font_adapters),
        ("Overlay path immutability, visible error reporting and idempotent cleanup", test_overlay_lifecycle),
        ("Required native GPU/BLF API names exist on this Blender build", test_native_graphics_api),
    )
    for name, test in tests:
        test()
        print("PASS:", name, flush=True)
    print("GRAPHICS COMPAT RESULT: {} checks passed on Blender {}".format(len(tests), bpy.app.version_string), flush=True)


if __name__ == "__main__":
    main()
