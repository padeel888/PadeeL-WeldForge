# SPDX-License-Identifier: GPL-3.0-or-later
"""Portable, validated user presets. Files contain data only, never Python code."""

import json
import math
import os
from pathlib import Path
import re
import tempfile
import uuid

import bpy
from bpy.props import BoolProperty, StringProperty
from bpy.types import Operator
from bpy_extras.io_utils import ImportHelper, ExportHelper

from . import runtime, previews
from .constants import SETTING_KEYS, SOURCE_KEYS

FORMAT = "PadeeL-WeldForge Presets"
FORMAT_VERSION = 1
MAX_PRESETS = 256
MAX_BYTES = 2 * 1024 * 1024
_PRESET_KEYS = tuple(key for key in SETTING_KEYS if key not in SOURCE_KEYS)
_ENUM_HISTORY = []
_ENUM_CACHE = {}
_ID = re.compile(r"^[a-f0-9]{32}$")


def storage_path():
    """Private config, never the installed add-on directory (works for extensions)."""
    directory = Path(bpy.utils.user_resource("CONFIG", path="padeel_weldforge", create=True))
    if not str(directory) or str(directory) == ".":
        raise OSError("Blender's user configuration directory is unavailable.")
    directory.mkdir(parents=True, exist_ok=True)
    return directory / "user_presets.json"


def _name(value):
    if not isinstance(value, str):
        raise ValueError("Preset name must be text.")
    name = value.strip()
    if not name or len(name) > 64 or any(ord(c) < 32 for c in name) or any(c in name for c in '/\\\0'):
        raise ValueError("Use a preset name of 1–64 characters without path separators or control characters.")
    return name


def _reject_constant(value):
    raise ValueError("Preset JSON contains a non-finite number: " + value)


def _parse_int(value):
    if len(value.lstrip("-")) > 16:
        raise ValueError("Preset JSON contains an excessively large integer.")
    return int(value)


def _parse_float(value):
    if len(value) > 64:
        raise ValueError("Preset JSON contains an excessively long number.")
    return float(value)


def validate_settings(settings):
    if not isinstance(settings, dict) or len(settings) > len(SETTING_KEYS):
        raise ValueError("Preset settings must be a supported settings object.")
    unknown = set(settings) - set(_PRESET_KEYS)
    if unknown:
        raise ValueError("Unsupported preset setting: " + sorted(unknown)[0])
    rna = bpy.types.PWS2_Properties.bl_rna.properties if hasattr(bpy.types, "PWS2_Properties") else bpy.context.scene.pws_props.bl_rna.properties
    result = {}
    for key, value in settings.items():
        prop = rna.get(key)
        if prop is None:
            raise ValueError("This Blender installation does not support setting " + key)
        if getattr(prop, "is_array", False):
            if not isinstance(value, (list, tuple)) or len(value) != prop.array_length:
                raise ValueError("Invalid array length for " + key)
            value = list(value)
            for component in value:
                if isinstance(component, bool) or not isinstance(component, (int, float)) or not math.isfinite(component) or not prop.hard_min <= component <= prop.hard_max:
                    raise ValueError("Invalid array component for " + key)
        elif prop.type == "BOOLEAN":
            if type(value) is not bool:
                raise ValueError("Expected a boolean for " + key)
        elif prop.type == "ENUM":
            allowed = {item.identifier for item in prop.enum_items}
            if not isinstance(value, str) or value not in allowed:
                raise ValueError("Unsupported choice for " + key)
        elif prop.type in {"INT", "FLOAT"}:
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError("Expected a finite number for " + key)
            if prop.type == "INT" and type(value) is not int:
                raise ValueError("Expected an integer for " + key)
            if not prop.hard_min <= value <= prop.hard_max:
                raise ValueError("Preset value is outside the supported range: " + key)
        else:
            raise ValueError("Unsupported property type for " + key)
        result[key] = value
    if not result:
        raise ValueError("Preset has no weld settings.")
    return result


def validate_document(data):
    if not isinstance(data, dict) or data.get("format") != FORMAT or data.get("version") != FORMAT_VERSION:
        raise ValueError("Choose a WeldForge preset JSON file (format version 1).")
    items = data.get("presets")
    if not isinstance(items, list) or len(items) > MAX_PRESETS:
        raise ValueError("A preset library may contain at most {} presets.".format(MAX_PRESETS))
    result, seen = [], set()
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Invalid preset entry.")
        identifier = item.get("id")
        if not isinstance(identifier, str) or not _ID.fullmatch(identifier) or identifier in seen:
            raise ValueError("Preset IDs must be unique 32-character identifiers.")
        favorite = item.get("favorite", False)
        if type(favorite) is not bool:
            raise ValueError("Preset favorite must be a boolean.")
        seen.add(identifier)
        result.append({"id": identifier, "name": _name(item.get("name")), "favorite": favorite,
                       "settings": validate_settings(item.get("settings"))})
    return result


def _read(path):
    path = Path(path)
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("Preset JSON is larger than the 2 MB limit.")
    try:
        with path.open("r", encoding="utf-8") as stream:
            document = json.load(stream, parse_constant=_reject_constant,
                                 parse_int=_parse_int, parse_float=_parse_float)
        return validate_document(document)
    except (RecursionError, OverflowError):
        raise ValueError("Preset JSON is too deeply nested or contains an invalid number.")


def read_library():
    path = storage_path()
    return _read(path) if path.exists() else []


def _write(path, items):
    document = {"format": FORMAT, "version": FORMAT_VERSION, "presets": items}
    validate_document(document)
    payload = json.dumps(document, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if len(payload.encode("utf8")) > MAX_BYTES:
        raise ValueError("Preset library exceeds the 2 MB limit.")
    path = Path(path)
    if not path.parent.is_dir():
        raise ValueError("Choose an existing destination folder.")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf8", dir=str(path.parent), prefix=".weldforge-", suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(str(temporary), str(path))
        temporary = None
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()
    _ENUM_CACHE.clear()


def _unique_name(name, items):
    existing = {item["name"].casefold() for item in items}
    base = _name(name)
    if base.casefold() not in existing:
        return base
    for number in range(2, MAX_PRESETS + 2):
        suffix = " ({})".format(number)
        candidate = base[:64-len(suffix)] + suffix
        if candidate.casefold() not in existing:
            return candidate
    raise ValueError("Too many presets with the same name.")


def save_preset(name, settings):
    items = read_library()
    if len(items) >= MAX_PRESETS:
        raise ValueError("Your library already contains {} presets.".format(MAX_PRESETS))
    filtered = {key: value for key, value in settings.items() if key in _PRESET_KEYS}
    entry = {"id": uuid.uuid4().hex, "name": _unique_name(name, items), "favorite": False,
             "settings": validate_settings(filtered)}
    items.append(entry)
    _write(storage_path(), items)
    return entry


def get_preset(identifier):
    for item in read_library():
        if item["id"] == identifier:
            return item
    raise ValueError("Choose a saved preset first.")


def change_preset(identifier, name=None, favorite=None, delete=False):
    items = read_library()
    match = next((item for item in items if item["id"] == identifier), None)
    if match is None:
        raise ValueError("The selected preset is no longer in your library.")
    if delete:
        items.remove(match)
    else:
        if name is not None:
            match["name"] = _unique_name(name, [item for item in items if item is not match])
        if favorite is not None:
            match["favorite"] = bool(favorite)
    _write(storage_path(), items)
    return match


def import_presets(path):
    incoming = _read(path)
    existing = read_library()
    if not incoming:
        raise ValueError("This preset file is empty.")
    if len(existing) + len(incoming) > MAX_PRESETS:
        raise ValueError("Import would exceed the {}-preset library limit.".format(MAX_PRESETS))
    ids = {item["id"] for item in existing}
    for entry in incoming:
        if entry["id"] in ids:
            entry["id"] = uuid.uuid4().hex
        ids.add(entry["id"])
        entry["name"] = _unique_name(entry["name"], existing)
        existing.append(entry)
    _write(storage_path(), existing)
    return incoming


def export_presets(path, identifier=None):
    items = read_library() if identifier is None else [get_preset(identifier)]
    if not items:
        raise ValueError("There are no saved presets to export.")
    _write(path, items)
    return len(items)


def preset_items(self, context):
    """Keep callback strings alive; stored numeric IDs do not depend on row order."""
    try:
        path = storage_path()
        stamp = path.stat().st_mtime_ns if path.exists() else 0
        favorites = bool(getattr(self, "preset_favorites_only", False))
        icons = {item[0]: item[3] for item in previews.style_items()}
        key = (str(path), stamp, favorites, tuple(str(v) for v in icons.values()))
        cached = _ENUM_CACHE.get(key)
        if cached is not None:
            return cached
        result = [("NONE", "Choose a preset", "Save your own weld settings below", "PRESET", 0)]
        library = read_library()
        used, numbers = {0}, {}
        for entry in sorted(library, key=lambda entry: entry["id"]):
            number = int(entry["id"][:7], 16) + 1
            while number in used:
                number += 1
            used.add(number)
            numbers[entry["id"]] = number
        for item in sorted(library, key=lambda entry: (not entry["favorite"], entry["name"].casefold(), entry["id"])):
            if favorites and not item["favorite"]:
                continue
            number = numbers[item["id"]]
            label = ("★ " if item["favorite"] else "") + item["name"]
            style = item["settings"].get("weld_style", "TIG")
            result.append((item["id"], label, "Load " + item["name"], icons.get(style, "PRESET"), number))
    except (ValueError, OSError, TypeError):
        result = [("NONE", "Preset library unavailable", "Use Import or check the user configuration file", "ERROR", 0)]
        key = ("ERROR",)
    _ENUM_HISTORY.append(result)
    _ENUM_CACHE[key] = result
    return result


def _selected(props):
    return get_preset(props.preset_choice)


def _success(operator, context, message):
    runtime.set_status(context.scene.pws_props, message)
    operator.report({"INFO"}, message)
    return {"FINISHED"}


def _failure(operator, context, exc):
    message = str(exc) or type(exc).__name__
    runtime.set_status(context.scene.pws_props, message, True)
    operator.report({"WARNING"}, message)
    return {"CANCELLED"}


class PWS2_OT_PresetSave(Operator):
    bl_idname = "pws.preset_save"
    bl_label = "Save Preset"
    bl_description = "Save the current shape and finish in your private preset library"

    def execute(self, context):
        try:
            props = context.scene.pws_props
            entry = save_preset(props.preset_name, runtime.settings_from_props(props))
            props.preset_favorites_only = False
            props.preset_choice = entry["id"]
            return _success(self, context, "Saved preset: " + entry["name"])
        except (ValueError, OSError, TypeError) as exc:
            return _failure(self, context, exc)


class PWS2_OT_PresetLoad(Operator):
    bl_idname = "pws.preset_load"
    bl_label = "Load Preset"
    bl_description = "Apply the saved shape and finish to the active weld or the next new weld"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        props = context.scene.pws_props
        before = runtime.settings_from_props(props)
        try:
            entry = _selected(props)
            with runtime.suspend_updates():
                for key, value in entry["settings"].items():
                    setattr(props, key, value)
            obj = runtime.get_target_weld(context)
            if obj is not None:
                if obj.mode != "OBJECT":
                    raise ValueError("Return to Object Mode before loading a preset onto a weld.")
                pending = runtime._pending.get(runtime.token_for(obj))
                target_settings = runtime.normalize_settings(pending["settings"] if pending else runtime.read_settings(obj))
                target_settings.update(entry["settings"])
                runtime.cancel_pending(obj)
                from .batch_edit import apply_settings_transaction
                apply_settings_transaction([(obj, target_settings)])
                runtime.load_settings(obj, props)
            props.preset_name = entry["name"]
            return _success(self, context, "Loaded preset: " + entry["name"])
        except Exception as exc:
            with runtime.suspend_updates():
                for key, value in before.items():
                    setattr(props, key, value)
            return _failure(self, context, exc)


class PWS2_OT_PresetRename(Operator):
    bl_idname = "pws.preset_rename"
    bl_label = "Rename Preset"
    bl_description = "Rename the selected preset using the name field"

    def execute(self, context):
        try:
            props = context.scene.pws_props
            item = change_preset(props.preset_choice, name=props.preset_name)
            return _success(self, context, "Renamed preset: " + item["name"])
        except (ValueError, OSError, TypeError) as exc:
            return _failure(self, context, exc)


class PWS2_OT_PresetFavorite(Operator):
    bl_idname = "pws.preset_favorite"
    bl_label = "Toggle Favorite"
    bl_description = "Mark or unmark this preset as a favorite"

    def execute(self, context):
        try:
            item = _selected(context.scene.pws_props)
            change_preset(item["id"], favorite=not item["favorite"])
            if item["favorite"] and context.scene.pws_props.preset_favorites_only:
                context.scene.pws_props.preset_choice = "NONE"
            return _success(self, context, "Favorite updated: " + item["name"])
        except (ValueError, OSError, TypeError) as exc:
            return _failure(self, context, exc)


class PWS2_OT_PresetDelete(Operator):
    bl_idname = "pws.preset_delete"
    bl_label = "Delete Saved Preset"
    bl_description = "Delete the selected saved preset; existing welds stay editable"

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        try:
            props = context.scene.pws_props
            item = change_preset(props.preset_choice, delete=True)
            props.preset_choice = "NONE"
            return _success(self, context, "Deleted preset: " + item["name"])
        except (ValueError, OSError, TypeError) as exc:
            return _failure(self, context, exc)


class PWS2_OT_PresetImport(Operator, ImportHelper):
    bl_idname = "pws.preset_import"
    bl_label = "Import Presets"
    bl_description = "Import validated WeldForge JSON; duplicate names become separate copies"
    filename_ext = ".json"
    filter_glob: StringProperty(default="*.json", options={"HIDDEN"})

    def execute(self, context):
        try:
            imported = import_presets(self.filepath)
            props = context.scene.pws_props
            props.preset_favorites_only = False
            props.preset_choice = imported[0]["id"]
            return _success(self, context, "Imported {} preset(s)".format(len(imported)))
        except (ValueError, OSError, TypeError) as exc:
            return _failure(self, context, exc)


class PWS2_OT_PresetExport(Operator, ExportHelper):
    bl_idname = "pws.preset_export"
    bl_label = "Export Presets"
    bl_description = "Export one preset or your library as portable JSON"
    filename_ext = ".json"
    filter_glob: StringProperty(default="*.json", options={"HIDDEN"})
    all_presets: BoolProperty(name="All Presets", default=False)

    def execute(self, context):
        try:
            identifier = None if self.all_presets else context.scene.pws_props.preset_choice
            count = export_presets(self.filepath, identifier)
            return _success(self, context, "Exported {} preset(s)".format(count))
        except (ValueError, OSError, TypeError) as exc:
            return _failure(self, context, exc)


def draw_presets(layout, context):
    props = context.scene.pws_props
    row = layout.row(align=True)
    row.prop(props, "preset_choice", text="")
    row.prop(props, "preset_favorites_only", text="", icon="SOLO_ON", toggle=True)
    row = layout.row(align=True)
    row.operator("pws.preset_load", text="Load", icon="IMPORT")
    row.operator("pws.preset_favorite", text="", icon="SOLO_ON")
    row.operator("pws.preset_delete", text="", icon="TRASH")
    layout.prop(props, "preset_name", text="Name")
    row = layout.row(align=True)
    row.operator("pws.preset_save", text="Save New", icon="ADD")
    row.operator("pws.preset_rename", text="Rename")
    row = layout.row(align=True)
    row.operator("pws.preset_import", text="Import JSON", icon="IMPORT")
    row.operator("pws.preset_export", text="Export JSON", icon="EXPORT")


def clear_cache():
    _ENUM_CACHE.clear()
    # Call only after unregistering the dynamic enum property.
    _ENUM_HISTORY.clear()


CLASSES = (PWS2_OT_PresetSave, PWS2_OT_PresetLoad, PWS2_OT_PresetRename,
           PWS2_OT_PresetFavorite, PWS2_OT_PresetDelete, PWS2_OT_PresetImport, PWS2_OT_PresetExport)
