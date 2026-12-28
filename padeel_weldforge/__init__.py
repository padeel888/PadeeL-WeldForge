# SPDX-License-Identifier: GPL-3.0-or-later
"""PadeeL-WeldForge 1.3.0 — procedural welds for Blender 2.82 and newer.

Based on the user-provided PRO WELD STUDIO 1.0 by Antigravity / Pro Weld Studio.
This package is distributed under GPL-3.0-or-later.
"""

bl_info = {
    "name": "PadeeL-WeldForge",
    "author": "PadeeL",
    "version": (1, 3, 0),
    "blender": (2, 82, 0),
    "location": "View3D > Sidebar (N) > PadeeL-WeldForge",
    "description": "Draw welds on mesh surfaces, generate joints, and adjust size and roll directly in the viewport",
    "category": "Object",
}

import bpy
from bpy.props import PointerProperty
from . import previews, properties, operators, ui, runtime, edit_path, user_presets, batch_edit, game_bake

_REGISTERED = []
_PROPERTIES = []


def register():
    if hasattr(bpy.types.Scene, "pws_props"):
        raise RuntimeError("Disable previous PRO WELD STUDIO / PadeeL-WeldForge versions before enabling this add-on.")
    previews.register()
    try:
        properties.configure_style_property(previews.style_items())
        for cls in properties.CLASSES + operators.CLASSES + edit_path.CLASSES + user_presets.CLASSES + batch_edit.CLASSES + game_bake.CLASSES + ui.CLASSES:
            bpy.utils.register_class(cls)
            _REGISTERED.append(cls)
        bpy.types.Scene.pws_props = PointerProperty(type=properties.PWS2_Properties)
        _PROPERTIES.append((bpy.types.Scene, "pws_props"))
        bpy.types.Object.pws_source_a = PointerProperty(type=bpy.types.Object, name="Weld Source A")
        _PROPERTIES.append((bpy.types.Object, "pws_source_a"))
        bpy.types.Object.pws_source_b = PointerProperty(type=bpy.types.Object, name="Weld Source B")
        _PROPERTIES.append((bpy.types.Object, "pws_source_b"))
        runtime.register()
    except Exception:
        unregister()
        raise


def unregister():
    runtime.unregister()
    for owner, name in reversed(_PROPERTIES):
        if hasattr(owner, name):
            delattr(owner, name)
    _PROPERTIES.clear()
    for cls in reversed(_REGISTERED):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass
    _REGISTERED.clear()
    previews.unregister()
    user_presets.clear_cache()
