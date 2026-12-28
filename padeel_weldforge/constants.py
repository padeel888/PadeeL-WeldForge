# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared presets and serialized property names; no Blender state."""

VERSION = (1, 0, 1)
SCHEMA_VERSION = 2
COLLECTION_NAME = "PRO_WELD_STUDIO"

STYLE_INFO = (
    ("MIG", "MIG", "Rounded overlapping weld ripples"),
    ("TIG", "TIG", "Crisp, even stacked-dime ripples"),
    ("STICK", "Stick", "Rough, irregular weld with an organic profile"),
    ("SPOT", "Spot", "Separated round welds with a central dimple"),
    ("SEAM", "Seam", "A smooth, continuous welding seam"),
    ("ROPE", "Rope", "Twisting double-ridge weld"),
    ("ZIGZAG", "Zigzag", "Alternating side-to-side weave"),
    ("BEAD", "Bead", "Individual rounded, sculpted beads"),
)

MATERIAL_PRESETS = {
    "RAW_METAL": {"name": "Raw Metal", "color": (0.50, 0.53, 0.56, 1.0), "metallic": 0.95, "roughness": 0.35, "heat_tint": 0.12},
    "STAINLESS_STEEL": {"name": "Stainless Steel", "color": (0.65, 0.69, 0.73, 1.0), "metallic": 1.0, "roughness": 0.26, "heat_tint": 0.22},
    "DARK_STEEL": {"name": "Dark Steel", "color": (0.16, 0.18, 0.21, 1.0), "metallic": 0.94, "roughness": 0.37, "heat_tint": 0.14},
    "BURNT_METAL": {"name": "Burnt Metal", "color": (0.29, 0.22, 0.16, 1.0), "metallic": 0.88, "roughness": 0.43, "heat_tint": 0.62},
    "INDUSTRIAL_WELD": {"name": "Industrial Weld", "color": (0.29, 0.30, 0.31, 1.0), "metallic": 0.91, "roughness": 0.48, "heat_tint": 0.32},
}

MATERIAL_ITEMS = tuple((key, value["name"], value["name"] + " finish") for key, value in MATERIAL_PRESETS.items())
SOURCE_ITEMS = (
    ("AUTO", "Auto Detect", "One curve, two meshes, or selected mesh edges"),
    ("TWO_OBJECTS", "Two Objects", "Find the joint between two selected mesh objects"),
    ("CURVE", "Curve", "Follow every spline in the selected curve"),
    ("SELECTED_EDGES", "Selected Edges", "Follow connected edges selected in Edit Mode"),
)

# These describe a weld. Selection, UI state, and live-update preferences are excluded.
SETTING_KEYS = (
    "weld_style", "source_mode", "length_scale", "width", "thickness", "spacing",
    "normal_offset", "pattern_count", "randomness", "seed", "radial_segments",
    "subdivisions", "use_smooth", "use_bevel", "bevel_width", "roll",
    "normal_mode", "flip_normal", "taper_start", "taper_end", "resolution",
    "bead_profile", "material_preset", "weld_color", "metallic", "roughness",
    "heat_tint", "bump_strength", "use_emission", "emission_color",
    "emission_strength", "seam_samples", "joint_threshold", "path_smoothing",
    "seam_selection", "auto_parent",
)

MATERIAL_KEYS = frozenset(("material_preset", "weld_color", "metallic", "roughness", "heat_tint", "bump_strength", "use_emission", "emission_color", "emission_strength"))
SOURCE_KEYS = frozenset(("source_mode", "joint_threshold", "path_smoothing", "seam_selection", "auto_parent"))

STYLE_DEFAULTS = {
    "MIG": {"randomness": 0.14, "bead_profile": 0.62},
    "TIG": {"randomness": 0.05, "bead_profile": 0.72},
    "STICK": {"randomness": 0.48, "bead_profile": 0.65},
    "SPOT": {"randomness": 0.04, "bead_profile": 0.55},
    "SEAM": {"randomness": 0.06, "bead_profile": 0.30},
    "ROPE": {"randomness": 0.08, "bead_profile": 0.60},
    "ZIGZAG": {"randomness": 0.10, "bead_profile": 0.65},
    "BEAD": {"randomness": 0.10, "bead_profile": 0.60},
}
