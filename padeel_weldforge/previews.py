# SPDX-License-Identifier: GPL-3.0-or-later
"""Thumbnail resources and stable enum values for the weld style browser."""

from pathlib import Path

import bpy.utils.previews


# Keep these strings alive for the whole registration lifetime. Blender does not
# take ownership of strings returned by dynamic EnumProperty callbacks.
STYLE_DEFINITIONS = (
    ("MIG", "MIG", "Rounded, overlapping weld ripples", "MOD_WAVE"),
    ("TIG", "TIG", "Clean, closely spaced crescent ripples", "MOD_WAVE"),
    ("STICK", "Stick", "An irregular, heavier weld with an organic surface", "MOD_DISPLACE"),
    ("SPOT", "Spot", "Separate flattened weld spots with a central dimple", "MESH_UVSPHERE"),
    ("SEAM", "Seam", "A smooth continuous seam", "CURVE_PATH"),
    ("ROPE", "Rope", "A continuous weld with a twisted ridge", "FORCE_VORTEX"),
    ("ZIGZAG", "Zigzag", "A side-to-side woven weld", "IPO_SINE"),
    ("BEAD", "Bead", "Separate sculpted weld beads", "MESH_UVSPHERE"),
    # New entries stay at the end so legacy enum values 0 through 7 survive.
    ("SMOOTH_BEAD", "Smooth Bead", "Soft, broad lobes along a continuous rounded weld", "CURVE_PATH"),
    ("STACKED_DIMES", "Stacked Dimes", "Dense overlapping crescent ridges with shallow scalloped sides", "MOD_WAVE"),
)

_PREVIEWS = None
_STYLE_ITEMS = [
    (identifier, label, description, fallback, index)
    for index, (identifier, label, description, fallback) in enumerate(STYLE_DEFINITIONS)
]


def style_items(_self=None, _context=None):
    """Return a retained list; numeric enum values remain stable across reloads."""
    return _STYLE_ITEMS


def register():
    """Load shipped thumbnails, keeping a built-in icon for a missing file."""
    global _PREVIEWS, _STYLE_ITEMS
    if _PREVIEWS is not None:
        unregister()
    _PREVIEWS = bpy.utils.previews.new()
    icon_dir = Path(__file__).resolve().parent / "icons"
    items = []
    for index, (identifier, label, description, fallback) in enumerate(STYLE_DEFINITIONS):
        icon = fallback
        image_path = icon_dir / (identifier + ".png")
        if image_path.is_file():
            try:
                icon = _PREVIEWS.load(identifier, str(image_path), "IMAGE").icon_id
            except (RuntimeError, ValueError, OSError):
                # A corrupt optional thumbnail must not prevent addon startup.
                icon = fallback
        items.append((identifier, label, description, icon, index))
    _STYLE_ITEMS = items


def unregister():
    global _PREVIEWS, _STYLE_ITEMS
    if _PREVIEWS is not None:
        bpy.utils.previews.remove(_PREVIEWS)
        _PREVIEWS = None
    _STYLE_ITEMS = [
        (identifier, label, description, fallback, index)
        for index, (identifier, label, description, fallback) in enumerate(STYLE_DEFINITIONS)
    ]
