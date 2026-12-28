# SPDX-License-Identifier: GPL-3.0-or-later
"""Selected-weld editing with an all-or-nothing geometry/material transaction."""

import copy
import math

import bpy
from bpy.types import Operator

from . import runtime
from .constants import MATERIAL_KEYS, SETTING_KEYS

MAX_BATCH = 128


def _defaults():
    if hasattr(runtime, "default_settings"):
        return runtime.default_settings()
    props = bpy.context.scene.pws_props
    result = {}
    for key in SETTING_KEYS:
        prop = props.bl_rna.properties[key]
        result[key] = list(prop.default_array) if getattr(prop, "is_array", False) else prop.default
    return result


def normalized(settings):
    if hasattr(runtime, "normalize_settings"):
        return runtime.normalize_settings(settings)
    result = _defaults()
    result.update({key: value for key, value in settings.items() if key in SETTING_KEYS})
    return result


def _dispose_mesh(mesh):
    try:
        if mesh is None or mesh.users:
            return
        materials = list(mesh.materials)
        bpy.data.meshes.remove(mesh)
        for material in materials:
            if material is not None and material.users == 0 and (material.get("pws_material") or material.get("pws_heat_material")):
                bpy.data.materials.remove(material)
    except (ReferenceError, RuntimeError):
        pass


def _snapshot_heat(obj):
    try:
        from . import heat_zone
    except ImportError:
        return []
    held = []
    try:
        from .interaction import _copy_value
        for helper in heat_zone.heat_zone_objects(obj):
            metadata = {key: _copy_value(helper[key]) for key in helper.keys()}
            backup = helper.copy()
            held.append({"object": backup, "name": helper.name, "collections": list(helper.users_collection), "metadata": metadata})
            for key in list(backup.keys()):
                if key.startswith("pws_"):
                    del backup[key]
            backup.data = helper.data.copy()
            backup.data.materials.clear()
            for material in helper.data.materials:
                backup.data.materials.append(material.copy() if material else None)
    except Exception:
        _dispose_heat(held)
        raise
    return held


def _dispose_heat(snapshots):
    for saved in snapshots:
        helper = saved["object"]
        try:
            data = helper.data
            materials = list(data.materials)
            bpy.data.objects.remove(helper, do_unlink=True)
            if data.users == 0:
                bpy.data.meshes.remove(data)
            for material in materials:
                if material is not None and material.users == 0:
                    bpy.data.materials.remove(material)
        except (ReferenceError, RuntimeError):
            pass


def _restore_heat(obj, snapshots):
    try:
        from . import heat_zone
    except ImportError:
        return
    heat_zone.remove_heat_zone(obj)
    for saved in snapshots:
        helper = saved["object"]
        for key, value in saved["metadata"].items():
            helper[key] = value
        helper.name = saved["name"]
        collections = [collection for collection in saved["collections"] if bpy.data.collections.get(collection.name) == collection]
        if not collections:
            collections = list(obj.users_collection) or [bpy.context.scene.collection]
        for collection in collections:
            collection.objects.link(helper)


def apply_settings_transaction(pairs):
    """Apply complete settings to editable welds; preserve originals on any error.

    Held original meshes force runtime's own-material path to make private copies.
    Heat-zone backups are unlinked and untagged until a rollback needs them.
    """
    from . import adaptive_preview
    from .interaction import _modifier_snapshot, _restore_modifiers, _copy_value
    pairs = list(pairs)
    if not pairs or len(pairs) > MAX_BATCH:
        raise ValueError("Select between 1 and {} editable welds.".format(MAX_BATCH))
    seen = set()
    for obj, settings in pairs:
        if not runtime.object_exists(obj) or obj.type != "MESH" or not obj.get("pws_is_weld") or obj.mode != "OBJECT":
            raise ValueError("All selected welds must be editable and in Object Mode.")
        token = runtime.token_for(obj)
        if token in seen:
            raise ValueError("A weld appears more than once in this batch.")
        seen.add(token)
        runtime.read_path(obj)
    records, held_meshes = [], {}
    successful = False
    try:
        for obj, settings in pairs:
            adaptive_preview.discard(obj)
            runtime.cancel_pending(obj)
            mesh = obj.data
            key = int(mesh.as_pointer())
            if key not in held_meshes:
                held_meshes[key] = (mesh, mesh.use_fake_user)
                mesh.use_fake_user = True
            record = {"object": obj, "settings": normalized(settings), "mesh": mesh,
                      "metadata": {key: _copy_value(obj[key]) for key in obj.keys() if key.startswith("pws_")},
                      "modifiers": _modifier_snapshot(obj), "heat": [], "applied": False}
            records.append(record)
            record["heat"] = _snapshot_heat(obj)
        for record in records:
            record["applied"] = True
            runtime.rebuild_weld(record["object"], record["settings"])
        successful = True
    except Exception:
        for record in records:
            obj = record["object"]
            if not record["applied"] or not runtime.object_exists(obj):
                continue
            current_mesh = obj.data
            obj.data = record["mesh"]
            for key in list(obj.keys()):
                if key.startswith("pws_"):
                    del obj[key]
            for key, value in record["metadata"].items():
                obj[key] = value
            _restore_modifiers(obj, record["modifiers"])
            _restore_heat(obj, record["heat"])
            # Restored helpers now belong to the scene and must not be disposed.
            record["heat"] = []
            if current_mesh != obj.data:
                _dispose_mesh(current_mesh)
        raise
    finally:
        for record in records:
            _dispose_heat(record["heat"])
        for mesh, fake_user in held_meshes.values():
            try:
                mesh.use_fake_user = fake_user
                if successful:
                    _dispose_mesh(mesh)
            except ReferenceError:
                pass
    return len(records)


def selected_welds(context):
    return [obj for obj in context.selected_objects if obj.type == "MESH" and obj.get("pws_is_weld")]


def group_keys(groups):
    keys = set()
    if "size" in groups:
        keys.update(("width", "thickness"))
    if "material" in groups:
        keys.update(MATERIAL_KEYS)
        keys.update(key for key in SETTING_KEYS if key.startswith("heat_zone_"))
    if "density" in groups:
        keys.update(("spacing", "pattern_count", "density_mode", "ripple_distance", "density_fit_loop"))
        keys.update(key for key in SETTING_KEYS if key.startswith("stitch"))
    if "orientation" in groups:
        keys.update(("normal_offset", "roll", "normal_mode", "flip_normal"))
    if "shape" in groups:
        keys.update(("weld_style", "length_scale", "randomness", "seed", "bead_profile", "taper_start", "taper_end",
                     "resolution", "radial_segments", "subdivisions", "use_smooth", "use_bevel", "bevel_width"))
    return keys.intersection(SETTING_KEYS)


def apply_batch(context, groups=None, mode=None, factor=None):
    props = context.scene.pws_props
    runtime.flush_updates()
    runtime._sync_target(props, context, ())
    source = runtime.settings_from_props(props)
    groups = set(groups if groups is not None else [name for name in ("size", "material", "density", "orientation", "shape") if getattr(props, "batch_" + name)])
    mode = mode or props.batch_mode
    factor = float(props.batch_scale if factor is None else factor)
    if mode not in {"ABSOLUTE", "SCALE"}:
        raise ValueError("Choose Copy Settings or Scale Size.")
    targets = selected_welds(context)
    if not targets:
        raise ValueError("Select at least one editable weld.")
    keys = group_keys(groups)
    if mode == "ABSOLUTE" and not keys:
        raise ValueError("Choose at least one settings group to copy.")
    if mode == "SCALE" and (not math.isfinite(factor) or not 0.01 <= factor <= 100.0):
        raise ValueError("Scale factor must be between 0.01 and 100.")
    pairs = []
    for obj in targets:
        settings = normalized(runtime.read_settings(obj))
        if mode == "SCALE":
            for key in ("width", "thickness"):
                value = float(settings[key]) * factor
                prop = props.bl_rna.properties[key]
                if not prop.hard_min <= value <= prop.hard_max:
                    raise ValueError("Scaled {} of {} would exceed the supported range.".format(key, obj.name))
                settings[key] = value
        else:
            settings.update({key: copy.deepcopy(source[key]) for key in keys})
        pairs.append((obj, settings))
    count = apply_settings_transaction(pairs)
    active = runtime.get_target_weld(context)
    if active is not None:
        runtime.load_settings(active, props)
    return count


class PWS2_OT_BatchEdit(Operator):
    bl_idname = "pws.batch_edit"
    bl_label = "Apply to Selected Welds"
    bl_description = "Copy chosen settings or scale selected existing welds together"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and any(obj.get("pws_is_weld") for obj in context.selected_objects)

    def execute(self, context):
        try:
            count = apply_batch(context)
            message = "Updated {} selected weld(s)".format(count)
            runtime.set_status(context.scene.pws_props, message)
            self.report({"INFO"}, message)
            return {"FINISHED"}
        except Exception as exc:
            message = str(exc) or type(exc).__name__
            runtime.set_status(context.scene.pws_props, message, True)
            self.report({"WARNING"}, message)
            return {"CANCELLED"}


def draw_batch(layout, context):
    props = context.scene.pws_props
    layout.label(text="{} selected weld(s)".format(len(selected_welds(context))), icon="OUTLINER_OB_MESH")
    layout.prop(props, "batch_mode", text="Action")
    if props.batch_mode == "SCALE":
        layout.prop(props, "batch_scale", text="Size Multiplier")
        layout.label(text="1.10 = 10% larger; 0.90 = 10% smaller")
    else:
        layout.label(text="Copy from the current panel settings")
        col = layout.column(align=True)
        for name, label in (("size", "Width / Height"), ("material", "Material / Heat Zone"),
                            ("density", "Density / Stitch"), ("orientation", "Orientation / Offset"), ("shape", "Shape / Quality")):
            col.prop(props, "batch_" + name, text=label)
    layout.operator("pws.batch_edit", icon="CHECKMARK")


CLASSES = (PWS2_OT_BatchEdit,)
