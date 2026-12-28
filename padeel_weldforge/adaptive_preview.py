# SPDX-License-Identifier: GPL-3.0-or-later
"""Temporary geometry previews; authoritative settings and full meshes stay intact.

Root runtime owns timers and lifecycle handlers. update() is safe for property
sliders and modal editors. finish() must run before saving/rendering, while
history cancellation calls discard(). No handler or background thread is used.
"""

import copy
from contextlib import contextmanager
import time
from types import SimpleNamespace

import bpy

from . import runtime
from .geometry import generate_weld_mesh

_STATES = {}
_HELD = {}
_MIN_INTERVAL = 0.10


def _discard_mesh(mesh):
    try:
        if mesh is not None and mesh.users == 0:
            bpy.data.meshes.remove(mesh)
    except (ReferenceError, RuntimeError):
        pass


def _hold_mesh(mesh):
    token = int(mesh.as_pointer())
    record = _HELD.get(token)
    if record is None:
        record = {"mesh": mesh, "fake_user": mesh.use_fake_user, "count": 0}
        _HELD[token] = record
        mesh.use_fake_user = True
    record["count"] += 1
    return token


def _release_mesh(token):
    record = _HELD.get(token)
    if record is None:
        return
    record["count"] -= 1
    if record["count"] <= 0:
        _HELD.pop(token, None)
        try:
            record["mesh"].use_fake_user = record["fake_user"]
        except ReferenceError:
            pass


def _key(obj):
    return runtime.token_for(obj)


def is_preview(obj):
    return runtime.object_exists(obj) and _key(obj) in _STATES


def desired_settings(obj):
    state = _STATES.get(_key(obj)) if runtime.object_exists(obj) else None
    return copy.deepcopy(state["settings"]) if state else None


def _normalize(settings):
    if hasattr(runtime, "normalize_settings"):
        return runtime.normalize_settings(settings)
    return dict(settings)


def update(obj, settings, scene=None, force=False):
    """Show Draft geometry without mutating saved settings or the source mesh.

    Returns True when a mesh was generated; False means the update was throttled.
    The newest requested settings are retained even for a throttled event.
    """
    from .interaction import _modifier_snapshot
    if not runtime.object_exists(obj) or not obj.get("pws_is_weld") or obj.mode != "OBJECT":
        raise ValueError("Select an editable weld in Object Mode for preview.")
    settings = _normalize(copy.deepcopy(settings))
    key = _key(obj)
    now = time.monotonic()
    state = _STATES.get(key)
    if state is None:
        state = {"object": obj, "mesh": obj.data, "settings": settings,
                 "modifiers": _modifier_snapshot(obj), "last": 0.0,
                 "scene": scene, "hold_token": _hold_mesh(obj.data),
                 "metadata": {name: obj.get(name) for name in ("pws_vertex_count", "pws_preview")},
                 "preview_mesh": None}
        # Existing modal sessions may already hold this mesh with a fake user.
        # Preserve that state so nesting preview in a session remains reversible.
        _STATES[key] = state
    else:
        state["settings"] = settings
        if scene is not None:
            state["scene"] = scene
    if not force and now - state["last"] < _MIN_INTERVAL:
        return False
    draft = dict(settings)
    draft.update(resolution="DRAFT", radial_segments=min(12, int(settings.get("radial_segments", 16))),
                 subdivisions=0, use_bevel=False)
    new_mesh = None
    try:
        path = runtime.effective_path(obj, draft)
        new_mesh = generate_weld_mesh(path, SimpleNamespace(**draft), mesh_name="WeldForge_Preview",
                                      metric_matrix=obj.matrix_world)
        for material in state["mesh"].materials:
            new_mesh.materials.append(material)
        old_preview = state["preview_mesh"]
        obj.data = new_mesh
        state["preview_mesh"] = new_mesh
        runtime.apply_modifiers(obj, SimpleNamespace(**draft))
        obj["pws_preview"] = True
        obj["pws_vertex_count"] = len(new_mesh.vertices)
        state["last"] = now
        _discard_mesh(old_preview)
        return True
    except Exception:
        if new_mesh is not None and obj.data != new_mesh:
            _discard_mesh(new_mesh)
        discard(obj)
        raise


@contextmanager
def _object_mode(obj):
    """Switch a managed preview out of Edit Mode only while restoring its mesh.

    A user can press Tab during the short idle delay. Restore the selection and
    original mode afterwards, including multi-object Edit Mode selection.
    """
    snapshot = None
    if obj.mode != "OBJECT":
        from .interaction import SelectionSnapshot
        snapshot = SelectionSnapshot(bpy.context)
        active = bpy.context.view_layer.objects.active
        if active is None or active.mode == "OBJECT":
            obj.select_set(True)
            bpy.context.view_layer.objects.active = obj
        bpy.ops.object.mode_set(mode="OBJECT")
    try:
        yield
    finally:
        if snapshot is not None:
            snapshot.restore(bpy.context)


def discard(obj):
    """Restore the held original without applying pending final settings."""
    from .interaction import _restore_modifiers
    if not runtime.object_exists(obj):
        return False
    state = _STATES.get(_key(obj))
    if state is None:
        return False
    with _object_mode(obj):
        preview = state["preview_mesh"]
        obj.data = state["mesh"]
        _restore_modifiers(obj, state["modifiers"])
        for name, value in state["metadata"].items():
            if value is None:
                if name in obj:
                    del obj[name]
            else:
                obj[name] = value
        _STATES.pop(_key(obj), None)
        _release_mesh(state["hold_token"])
        _discard_mesh(preview)
    return True


def finalize(obj, settings, only_material=False):
    """Commit an explicit/output job even if the user entered Edit Mode mid-idle."""
    needs_geometry = is_preview(obj) or bool(obj.get("pws_preview"))
    with _object_mode(obj):
        discard(obj)
        runtime.rebuild_weld(obj, settings, only_material=only_material and not needs_geometry)
        if obj.get("pws_preview"):
            del obj["pws_preview"]


def finish(obj, commit=True):
    """Restore the original, then build the latest settings at chosen quality."""
    settings = desired_settings(obj)
    if settings is None:
        return False
    if commit and obj.get("pws_is_weld"):
        finalize(obj, settings)
    else:
        discard(obj)
    return True


def finish_all():
    """Finalize every preview before reporting any errors to output handlers."""
    errors = []
    for state in tuple(_STATES.values()):
        obj = state["object"]
        if runtime.object_exists(obj):
            try:
                finish(obj, commit=True)
            except Exception as exc:
                try:
                    discard(obj)
                except Exception:
                    pass
                errors.append(str(exc))
        else:
            _drop_dead(state)
    # A native duplicate made during a slider preview copies the marker but has
    # no session state. Rebuild it from its own authoritative saved settings.
    for obj in list(bpy.data.objects):
        if obj.get("pws_preview") and obj.get("pws_is_weld") and not is_preview(obj):
            try:
                with _object_mode(obj):
                    runtime.rebuild_weld(obj, runtime.read_settings(obj))
                    del obj["pws_preview"]
            except Exception as exc:
                errors.append(str(exc))
    if errors:
        raise RuntimeError("Some final weld updates could not complete: " + "; ".join(errors))


def _drop_dead(state):
    key = next((key for key, value in _STATES.items() if value is state), None)
    if key is not None:
        _STATES.pop(key, None)
    try:
        _release_mesh(state["hold_token"])
        _discard_mesh(state["mesh"])
    except (ReferenceError, RuntimeError):
        pass
    _discard_mesh(state.get("preview_mesh"))


def cleanup_dead():
    """Release held meshes after a native delete that bypasses add-on operators."""
    for state in tuple(_STATES.values()):
        if not runtime.object_exists(state["object"]):
            _drop_dead(state)


def discard_all():
    for state in tuple(_STATES.values()):
        if runtime.object_exists(state["object"]):
            discard(state["object"])
        else:
            _drop_dead(state)


def draw_quality_status(layout, context):
    props = context.scene.pws_props
    layout.prop(props, "preview_enabled", text="Automatic Lightweight Preview")
    if props.preview_enabled:
        layout.prop(props, "preview_delay", text="Final Detail Delay")
    obj = runtime.get_target_weld(context)
    if obj is not None:
        mesh = obj.data
        triangles = sum(max(0, len(poly.vertices) - 2) for poly in mesh.polygons)
        prefix = "Preview" if is_preview(obj) else "Mesh"
        layout.label(text="{}: {:,} vertices / {:,} triangles".format(prefix, len(mesh.vertices), triangles), icon="MESH_DATA")


CLASSES = ()
