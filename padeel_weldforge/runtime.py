# SPDX-License-Identifier: GPL-3.0-or-later
"""Object persistence and debounced main-thread updates.

Source paths are immutable baselines in object-local space. Shape edits only
resample those baselines; they never replace them with an already trimmed path.
"""

import json
import time
import uuid
from contextlib import contextmanager
from types import SimpleNamespace

import bpy
from bpy.app.handlers import persistent
from mathutils import Matrix, Vector

from .constants import COLLECTION_NAME, MATERIAL_KEYS, MATERIAL_PRESETS, SCHEMA_VERSION, SETTING_KEYS, SOURCE_KEYS, STYLE_DEFAULTS
from .pathing import WeldPath, path_length, resample_path
from .geometry import generate_weld_mesh
from .materials import build_weld_material
from .compat import iter_child_collections

_sync_depth = 0
_loaded_token = None
_pending = {}
_enabled = False


@contextmanager
def suspend_updates():
    global _sync_depth
    _sync_depth += 1
    try:
        yield
    finally:
        _sync_depth -= 1


def object_exists(obj):
    try:
        return obj is not None and bpy.data.objects.get(obj.name) == obj
    except ReferenceError:
        return False


def get_target_weld(context):
    obj = context.active_object if context else None
    return obj if object_exists(obj) and obj.type == "MESH" and obj.get("pws_is_weld", False) else None


def token_for(obj):
    # as_pointer is used only for the current session, not persisted across loads.
    return int(obj.as_pointer())


def loaded_token_for(obj, props):
    return (int(props.id_data.as_pointer()), token_for(obj))


def set_status(props, message, error=False):
    props.status_text = str(message)
    props.status_error = bool(error)


def settings_from_props(props):
    result = {}
    for key in SETTING_KEYS:
        value = getattr(props, key)
        result[key] = list(value) if key in ("weld_color", "emission_color") else value
    return result


def save_settings(obj, settings):
    obj["pws_settings"] = json.dumps(settings, separators=(",", ":"))
    obj["pws_schema"] = SCHEMA_VERSION


def read_settings(obj):
    try:
        data = json.loads(obj.get("pws_settings", "{}"))
    except (TypeError, ValueError):
        raise ValueError("Stored weld settings are damaged. Generate a new weld from its source.")
    if not isinstance(data, dict):
        raise ValueError("Stored weld settings have an invalid format.")
    return data


def load_settings(obj, props, preserve=None):
    global _loaded_token
    pending = _pending.get(token_for(obj))
    settings = dict(pending["settings"]) if pending else read_settings(obj)
    preserved = {key: list(getattr(props, key)) if key in ("weld_color", "emission_color") else getattr(props, key) for key in (preserve or ())}
    with suspend_updates():
        # Older v1 files do not contain the new fields. Reset them to defaults.
        for key in SETTING_KEYS:
            try:
                props.property_unset(key)
                if key in settings:
                    setattr(props, key, settings[key])
            except (TypeError, ValueError):
                pass
        for key, value in preserved.items():
            setattr(props, key, value)
        props.active_weld = obj
    _loaded_token = loaded_token_for(obj, props)
    set_status(props, "Editing " + obj.name)
    return settings


def _sync_target(props, context, preserve):
    obj = get_target_weld(context)
    if obj and props.auto_load and _loaded_token != loaded_token_for(obj, props):
        load_settings(obj, props, preserve=preserve)
    return obj


def setting_changed(props, context, key):
    if _sync_depth or context is None:
        return
    try:
        obj = _sync_target(props, context, (key,))
        if obj is None:
            return
        if obj.mode != "OBJECT":
            set_status(props, "Return to Object Mode to update the weld", True)
            return
        if not props.live_update:
            set_status(props, "Settings changed — click Update")
            return
        queue_update(obj, props, context.scene, key)
    except (ValueError, ReferenceError, RuntimeError) as exc:
        set_status(props, str(exc), True)


def style_changed(props, context):
    if _sync_depth:
        return
    style = props.weld_style
    try:
        _sync_target(props, context, ("weld_style",))
        with suspend_updates():
            for key, value in STYLE_DEFAULTS.get(style, {}).items():
                setattr(props, key, value)
        setting_changed(props, context, "weld_style")
    except (ValueError, ReferenceError, RuntimeError) as exc:
        set_status(props, str(exc), True)


def material_preset_changed(props, context):
    if _sync_depth:
        return
    preset = MATERIAL_PRESETS.get(props.material_preset)
    if not preset:
        return
    try:
        _sync_target(props, context, ("material_preset",))
        with suspend_updates():
            props.weld_color = preset["color"]
            props.metallic = preset["metallic"]
            props.roughness = preset["roughness"]
            props.heat_tint = preset["heat_tint"]
            # Each finish opts into its additional controls. Existing presets
            # retain their established behavior for every key they omit.
            for key in ("bump_strength", "use_emission", "titanium_band_width", "titanium_variation"):
                if key in preset:
                    setattr(props, key, preset[key])
        setting_changed(props, context, "material_preset")
    except (ValueError, ReferenceError, RuntimeError) as exc:
        set_status(props, str(exc), True)


def queue_update(obj, props, scene, key=None):
    token = token_for(obj)
    pending = _pending.get(token)
    keys = set(pending["keys"]) if pending else set()
    keys.add(key or "all")
    _pending[token] = {"object": obj, "scene": scene, "settings": settings_from_props(props), "when": time.monotonic() + 0.18, "keys": keys}
    set_status(props, "Updating " + obj.name + "…")


def cancel_pending(obj=None):
    if obj is None:
        _pending.clear()
    elif object_exists(obj):
        _pending.pop(token_for(obj), None)


def get_collection(scene):
    collection = bpy.data.collections.get(COLLECTION_NAME)
    if collection is None:
        collection = bpy.data.collections.new(COLLECTION_NAME)
    if collection.name not in scene.collection.children and collection.name not in {c.name for c in iter_child_collections(scene.collection)}:
        scene.collection.children.link(collection)
    return collection


def transform_path(path, matrix):
    normal_matrix = matrix.to_3x3().inverted_safe().transposed()
    normals = [(normal_matrix @ n).normalized() for n in path.normals] if path.normals else []
    return WeldPath([matrix @ p for p in path.points], normals, path.closed, path.label)


def store_path(obj, path):
    data = {"points": [list(p) for p in path.points], "normals": [list(n) for n in path.normals], "closed": bool(path.closed), "label": path.label}
    obj["pws_path"] = json.dumps(data, separators=(",", ":"))
    # Flat coordinates preserve basic interoperability with the original add-on.
    obj["pws_points"] = [float(c) for p in path.points for c in p]
    obj["pws_path_length"] = path_length(path)
    obj["pws_closed"] = path.closed


def store_source_identity(obj, world_path, sources, path_index):
    """Keep a spatial anchor in each source, independent of names/seam ranking."""
    center = sum(world_path.points, Vector()) / len(world_path.points)
    obj["pws_path_index"] = int(path_index)
    obj["pws_source_label"] = world_path.label
    for index, source in enumerate(sources[:2]):
        local_center = source.matrix_world.inverted_safe() @ center
        obj["pws_anchor_" + ("a" if index == 0 else "b")] = list(local_center)


def read_path(obj):
    raw = obj.get("pws_path")
    if raw:
        try:
            data = json.loads(raw)
            path = WeldPath([Vector(p) for p in data["points"]], [Vector(n) for n in data.get("normals", [])], bool(data.get("closed", False)), data.get("label", "Seam"))
        except (ValueError, TypeError, KeyError):
            raise ValueError("Stored weld path is damaged. Use Refresh Source or generate a new weld.")
    else:
        flat = obj.get("pws_points")
        if flat is None or len(flat) < 6 or len(flat) % 3:
            raise ValueError("This object has no editable weld path.")
        points = [Vector(flat[i:i + 3]) for i in range(0, len(flat), 3)]
        closed = len(points) > 3 and (points[0] - points[-1]).length < 1e-7
        if closed:
            points.pop()
        path = WeldPath(points, [], closed, "Legacy Seam")
    if len(path.points) < 2 or path_length(path) < 1e-8:
        raise ValueError("The weld path is too short.")
    return path


def effective_path(obj, settings):
    path = read_path(obj)
    count = max(16, int(settings.get("seam_samples", 96)))
    # Preserve the recorded surface detail of a drawn path. Reducing it to the
    # panel's default sample count can cut across a curved source surface.
    if obj.get("pws_source_mode") == "DRAW":
        count = max(count, min(2048, len(path.points)))
    return resample_path(path, count, float(settings.get("length_scale", 1.0)))


def apply_modifiers(obj, props):
    bevel = obj.modifiers.get("PWS_Bevel")
    if props.use_bevel:
        if bevel is None:
            bevel = obj.modifiers.new("PWS_Bevel", "BEVEL")
        bevel.width = min(props.bevel_width, props.width * 0.2)
        bevel.segments = 2
        bevel.limit_method = "ANGLE"
    elif bevel is not None:
        obj.modifiers.remove(bevel)
    sub = obj.modifiers.get("PWS_Subsurf")
    if props.subdivisions:
        if sub is None:
            sub = obj.modifiers.new("PWS_Subsurf", "SUBSURF")
        sub.levels = props.subdivisions
        sub.render_levels = props.subdivisions
    elif sub is not None:
        obj.modifiers.remove(sub)


def _own_material(obj, props):
    material = obj.data.materials[0] if obj.data.materials else None
    result = build_weld_material(props, material=material, name=obj.name + " • Metal")
    obj.data.materials.clear()
    obj.data.materials.append(result)
    return result


def rebuild_weld(obj, settings, only_material=False):
    if not object_exists(obj) or not obj.get("pws_is_weld"):
        raise ValueError("Select an editable weld object.")
    if obj.mode != "OBJECT":
        raise ValueError("Return to Object Mode before updating the weld.")
    props = SimpleNamespace(**settings)
    if only_material:
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        _own_material(obj, props)
    else:
        path = effective_path(obj, settings)
        new_mesh = generate_weld_mesh(path, props, mesh_name="ProWeld_" + props.weld_style)
        old_mesh = obj.data
        material = old_mesh.materials[0] if old_mesh.materials else None
        # A linked duplicate can share a mesh while material.users is still one.
        if material is not None and old_mesh.users > 1:
            material = material.copy()
        try:
            material = build_weld_material(props, material=material, name=obj.name + " • Metal")
            new_mesh.materials.append(material)
            obj.data = new_mesh
            apply_modifiers(obj, props)
        except Exception:
            if obj.data == new_mesh:
                obj.data = old_mesh
            if new_mesh.users == 0:
                bpy.data.meshes.remove(new_mesh)
            raise
        if old_mesh.users == 0:
            bpy.data.meshes.remove(old_mesh)
    save_settings(obj, settings)
    obj["pws_style"] = props.weld_style
    obj["pws_vertex_count"] = len(obj.data.vertices)
    return obj


def create_weld(context, world_path, props, sources, mode, edge_keys=None, path_index=0):
    settings = settings_from_props(props)
    center = sum(world_path.points, Vector()) / len(world_path.points)
    world_matrix = Matrix.Translation(center)
    local_path = transform_path(world_path, world_matrix.inverted())
    sample_count = max(props.seam_samples, min(2048, len(local_path.points))) if mode == "DRAW" else props.seam_samples
    path = resample_path(local_path, sample_count, props.length_scale)
    mesh = generate_weld_mesh(path, props, mesh_name="ProWeld_" + props.weld_style)
    obj = bpy.data.objects.new("Weld_" + props.weld_style, mesh)
    try:
        get_collection(context.scene).objects.link(obj)
        obj.matrix_world = world_matrix
        obj["pws_is_weld"] = True
        obj["pws_uid"] = uuid.uuid4().hex
        obj["pws_style"] = props.weld_style
        obj["pws_source_mode"] = mode
        store_source_identity(obj, world_path, sources, path_index)
        obj["pws_edge_keys"] = json.dumps(edge_keys or [])
        obj.pws_source_a = sources[0] if sources else None
        obj.pws_source_b = sources[1] if len(sources) > 1 else None
        store_path(obj, local_path)
        save_settings(obj, settings)
        _own_material(obj, props)
        apply_modifiers(obj, props)
        if props.auto_parent and sources:
            obj.parent = sources[0]
            obj.matrix_parent_inverse = sources[0].matrix_world.inverted_safe()
            obj.matrix_world = world_matrix
        obj["pws_vertex_count"] = len(mesh.vertices)
        return obj
    except Exception:
        remove_weld(obj)
        raise


def remove_weld(obj):
    cancel_pending(obj)
    mesh = obj.data
    materials = list(mesh.materials) if mesh else []
    bpy.data.objects.remove(obj, do_unlink=True)
    if mesh and mesh.users == 0:
        bpy.data.meshes.remove(mesh)
    for material in materials:
        if material and material.users == 0 and material.get("pws_material"):
            bpy.data.materials.remove(material)


def flush_updates():
    """Flush current jobs synchronously for an explicit operator or regression test."""
    for token in list(_pending):
        job = _pending.pop(token)
        obj = job["object"]
        if not object_exists(obj):
            continue
        keys = job["keys"]
        if keys <= SOURCE_KEYS:
            save_settings(obj, job["settings"])
        else:
            rebuild_weld(obj, job["settings"], only_material=keys <= MATERIAL_KEYS)


def _tick():
    global _loaded_token
    if not _enabled:
        return None
    context = bpy.context
    scene = context.scene
    if scene is None or not hasattr(scene, "pws_props"):
        return 0.25
    props = scene.pws_props
    try:
        obj = get_target_weld(context)
        if props.auto_load and obj and obj.mode == "OBJECT" and _loaded_token != loaded_token_for(obj, props):
            load_settings(obj, props)
        elif obj is None:
            _loaded_token = None
            if props.active_weld:
                props.active_weld = None
        now = time.monotonic()
        for token in list(_pending):
            job = _pending.get(token)
            if not job or job["when"] > now:
                continue
            target = job["object"]
            if not object_exists(target) or not target.get("pws_is_weld"):
                _pending.pop(token, None)
                continue
            if target.mode != "OBJECT":
                _pending.pop(token, None)
                set_status(props, "Return to Object Mode and click Update", True)
                continue
            _pending.pop(token, None)
            keys = job["keys"]
            if keys <= SOURCE_KEYS:
                save_settings(target, job["settings"])
                message = "Detection settings saved — use Refresh Source"
            else:
                rebuild_weld(target, job["settings"], only_material=keys <= MATERIAL_KEYS)
                message = "Updated " + target.name
            if target == get_target_weld(context):
                set_status(props, message)
        for window in context.window_manager.windows:
            for area in window.screen.areas:
                if area.type == "VIEW_3D" and _pending:
                    area.tag_redraw()
    except (ValueError, ReferenceError, RuntimeError, KeyError) as exc:
        set_status(props, str(exc), True)
    return 0.10


@persistent
def _clear_after_history(*_args):
    global _loaded_token
    cancel_pending()
    _loaded_token = None


@persistent
def _cancel_before_history(*_args):
    # End interactions while their original datablocks still exist. The post
    # handler then resets selection tokens after Blender replaces history data.
    from . import draw_operator, interaction, overlays
    draw_operator.cancel_all()
    interaction.cancel_all()
    overlays.close_all()


def register():
    global _enabled
    _enabled = True
    if not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=0.2, persistent=True)
    for name in ("load_post", "undo_post", "redo_post"):
        handlers = getattr(bpy.app.handlers, name)
        if _clear_after_history not in handlers:
            handlers.append(_clear_after_history)
    for name in ("load_pre", "undo_pre", "redo_pre"):
        handlers = getattr(bpy.app.handlers, name)
        if _cancel_before_history not in handlers:
            handlers.append(_cancel_before_history)


def unregister():
    global _enabled, _loaded_token
    _cancel_before_history()
    _enabled = False
    _loaded_token = None
    cancel_pending()
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)
    for name in ("load_post", "undo_post", "redo_post"):
        handlers = getattr(bpy.app.handlers, name)
        if _clear_after_history in handlers:
            handlers.remove(_clear_after_history)
    for name in ("load_pre", "undo_pre", "redo_pre"):
        handlers = getattr(bpy.app.handlers, name)
        if _cancel_before_history in handlers:
            handlers.remove(_cancel_before_history)
