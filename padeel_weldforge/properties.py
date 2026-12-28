# SPDX-License-Identifier: GPL-3.0-or-later
"""Blender 2.82+ property definitions. Runtime imports are deliberately lazy."""

import math
from bpy.props import BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty, IntProperty, PointerProperty, StringProperty
from bpy.types import Object, PropertyGroup
from .constants import MATERIAL_ITEMS, SOURCE_ITEMS, STYLE_INFO
from .previews import style_items


def changed(key):
    def callback(self, context):
        from . import runtime
        runtime.setting_changed(self, context, key)
    return callback


def material_changed(self, context):
    from . import runtime
    runtime.material_preset_changed(self, context)


def style_changed(self, context):
    from . import runtime
    runtime.style_changed(self, context)


def preset_items(self, context):
    from .user_presets import preset_items as items
    return items(self, context)


class PWS2_Properties(PropertyGroup):
    weld_style: EnumProperty(name="Weld Style", items=STYLE_INFO, default="TIG", update=style_changed)
    source_mode: EnumProperty(name="Source", items=SOURCE_ITEMS, default="AUTO", update=changed("source_mode"))
    length_scale: FloatProperty(name="Length", description="Visible fraction of the original path; trim both ends equally", default=1.0, min=0.05, max=1.0, subtype="FACTOR", update=changed("length_scale"))
    width: FloatProperty(name="Width", description="Weld width across the path", default=0.012, min=0.00001, soft_max=0.15, precision=4, unit="LENGTH", update=changed("width"))
    thickness: FloatProperty(name="Height", description="Height of the weld above its centerline", default=0.004, min=0.00001, soft_max=0.05, precision=4, unit="LENGTH", update=changed("thickness"))
    spacing: FloatProperty(name="Spacing", description="Relative spacing of the ripples or beads; larger values mean fewer repeats", default=0.75, min=0.15, max=3.0, precision=2, update=changed("spacing"))
    normal_offset: FloatProperty(name="Surface Offset", description="Move along the weld's surface normal", default=0.0, min=-10.0, max=10.0, soft_min=-0.02, soft_max=0.02, precision=4, unit="LENGTH", update=changed("normal_offset"))
    pattern_count: IntProperty(name="Pattern Count", description="Base number of repeated ripples, adjusted by spacing", default=36, min=3, max=400, soft_max=120, update=changed("pattern_count"))
    density_mode: EnumProperty(name="Density", items=(("COUNT", "Fixed Count", "Legacy count and relative spacing"), ("DISTANCE", "Physical Spacing", "Keep the distance between ripples consistent in world units")), default="COUNT", update=changed("density_mode"))
    ripple_distance: FloatProperty(name="Ripple Distance", description="World-space distance between repeated ripples", default=0.002, min=0.00001, soft_max=0.05, precision=4, unit="LENGTH", update=changed("ripple_distance"))
    density_fit_loop: BoolProperty(name="Fit Closed Loop", description="Distribute whole repeats evenly around a closed weld", default=True, update=changed("density_fit_loop"))
    stitch_enabled: BoolProperty(name="Stitch Weld", description="Split the path into separate capped weld sections", default=False, update=changed("stitch_enabled"))
    stitch_length: FloatProperty(name="Stitch Length", default=0.03, min=0.00001, soft_max=0.5, precision=4, unit="LENGTH", update=changed("stitch_length"))
    stitch_gap: FloatProperty(name="Gap", default=0.02, min=0.0, soft_max=0.5, precision=4, unit="LENGTH", update=changed("stitch_gap"))
    stitch_offset: FloatProperty(name="Start Offset", default=0.0, min=-100.0, max=100.0, soft_min=0.0, soft_max=0.1, precision=4, unit="LENGTH", update=changed("stitch_offset"))
    stitch_variation: FloatProperty(name="Stitch Variation", default=0.0, min=0.0, max=0.45, subtype="FACTOR", update=changed("stitch_variation"))
    stitch_taper: FloatProperty(name="Stitch End Taper", default=0.12, min=0.0, max=0.45, subtype="FACTOR", update=changed("stitch_taper"))
    randomness: FloatProperty(name="Variation", description="Natural variation in weld shape and placement", default=0.05, min=0.0, max=1.0, subtype="FACTOR", update=changed("randomness"))
    seed: IntProperty(name="Seed", default=42, min=0, max=99999, update=changed("seed"))
    bead_profile: FloatProperty(name="Ridge Definition", description="Strength of the bead or ripple shape", default=0.72, min=0.0, max=1.0, subtype="FACTOR", update=changed("bead_profile"))
    roll: FloatProperty(name="Roll", description="Rotate the weld cross-section around the path", default=0.0, min=-math.tau, max=math.tau, subtype="ANGLE", update=changed("roll"))
    normal_mode: EnumProperty(name="Orientation", description="Use source surface normals or an axis in the weld object's local space", items=(("SURFACE", "Surface", "Follow mesh surface normals; curves use a stable frame"), ("Z", "Local Z", "Use the weld object's Z axis as the up reference"), ("Y", "Local Y", "Use the weld object's Y axis as the up reference"), ("X", "Local X", "Use the weld object's X axis as the up reference")), default="SURFACE", update=changed("normal_mode"))
    flip_normal: BoolProperty(name="Flip Normal", description="Place the raised side on the opposite side of the path", default=False, update=changed("flip_normal"))
    taper_start: FloatProperty(name="Start Taper", description="Length of the soft start as a fraction of the open seam", default=0.04, min=0.0, max=0.45, subtype="FACTOR", update=changed("taper_start"))
    taper_end: FloatProperty(name="End Taper", description="Length of the soft end as a fraction of the open seam", default=0.04, min=0.0, max=0.45, subtype="FACTOR", update=changed("taper_end"))
    resolution: EnumProperty(name="Quality", items=(("DRAFT", "Draft", "Fast preview with fewer path samples"), ("BALANCED", "Balanced", "Good detail and responsive editing"), ("HIGH", "High", "Finer shape for close-up renders")), default="BALANCED", update=changed("resolution"))
    radial_segments: IntProperty(name="Radial Segments", default=16, min=8, max=48, soft_max=24, update=changed("radial_segments"))
    subdivisions: IntProperty(name="Subdivision", description="Optional extra smoothing; high values increase memory use", default=0, min=0, max=2, update=changed("subdivisions"))
    use_smooth: BoolProperty(name="Smooth Shading", default=True, update=changed("use_smooth"))
    use_bevel: BoolProperty(name="Bevel", default=False, update=changed("use_bevel"))
    bevel_width: FloatProperty(name="Bevel Width", default=0.0003, min=0.000001, soft_max=0.01, precision=4, unit="LENGTH", update=changed("bevel_width"))
    material_preset: EnumProperty(name="Finish", items=MATERIAL_ITEMS, default="STAINLESS_STEEL", update=material_changed)
    weld_color: FloatVectorProperty(name="Metal Color", subtype="COLOR", size=4, min=0.0, max=1.0, default=(0.65, 0.69, 0.73, 1.0), update=changed("weld_color"))
    metallic: FloatProperty(name="Metallic", default=1.0, min=0.0, max=1.0, subtype="FACTOR", update=changed("metallic"))
    roughness: FloatProperty(name="Roughness", default=0.26, min=0.02, max=1.0, subtype="FACTOR", update=changed("roughness"))
    heat_tint: FloatProperty(name="Heat Tint", default=0.22, min=0.0, max=1.0, subtype="FACTOR", update=changed("heat_tint"))
    titanium_band_width: FloatProperty(name="Heat Band Width", description="Width of the titanium color bands across the weld; does not change the mesh or paint source objects", default=1.0, min=0.35, max=2.0, precision=2, update=changed("titanium_band_width"))
    titanium_variation: FloatProperty(name="Heat Variation", description="Subtle irregularity in the titanium heat-color bands along the seam", default=0.12, min=0.0, max=1.0, subtype="FACTOR", update=changed("titanium_variation"))
    heat_zone_enabled: BoolProperty(name="Heat Zone on Source", description="Project a feathered heat-color surface beside the weld", default=False, update=changed("heat_zone_enabled"))
    heat_zone_width: FloatProperty(name="Heat Zone Width", description="Total width of the heat zone following the source surface", default=0.025, min=0.00001, soft_max=0.2, precision=4, unit="LENGTH", update=changed("heat_zone_width"))
    heat_zone_strength: FloatProperty(name="Heat Zone Strength", default=0.75, min=0.0, max=1.0, subtype="FACTOR", update=changed("heat_zone_strength"))
    heat_zone_softness: FloatProperty(name="Soft Edges", default=0.65, min=0.05, max=1.0, subtype="FACTOR", update=changed("heat_zone_softness"))
    heat_zone_variation: FloatProperty(name="Heat Zone Variation", default=0.15, min=0.0, max=1.0, subtype="FACTOR", update=changed("heat_zone_variation"))
    heat_zone_palette: EnumProperty(name="Heat Palette", items=(("TITANIUM", "Titanium", "Gold, violet, cobalt and cyan"), ("SOFT_GOLD", "Soft Gold", "A soft golden heat zone"), ("BLUE", "Blue Titanium", "Cobalt and cyan"), ("PURPLE", "Deep Purple", "Violet and blue")), default="TITANIUM", update=changed("heat_zone_palette"))
    bump_strength: FloatProperty(name="Micro Texture", default=0.18, min=0.0, max=1.0, subtype="FACTOR", update=changed("bump_strength"))
    use_emission: BoolProperty(name="Hot Metal Glow", default=False, update=changed("use_emission"))
    emission_color: FloatVectorProperty(name="Glow Color", subtype="COLOR", size=4, min=0.0, max=1.0, default=(1.0, 0.16, 0.025, 1.0), update=changed("emission_color"))
    emission_strength: FloatProperty(name="Glow Strength", default=1.5, min=0.0, max=50.0, soft_max=10.0, update=changed("emission_strength"))
    seam_samples: IntProperty(name="Path Samples", description="Sampling resolution of the original path", default=96, min=16, max=512, update=changed("seam_samples"))
    joint_threshold: FloatProperty(name="Joint Distance", description="Maximum surface distance for nearby joints; use a small value relative to the object", default=0.01, min=0.00001, max=10.0, soft_max=0.1, precision=4, unit="LENGTH", update=changed("joint_threshold"))
    path_smoothing: FloatProperty(name="Path Smoothing", description="Optional smoothing when detecting or refreshing a joint", default=0.0, min=0.0, max=1.0, subtype="FACTOR", update=changed("path_smoothing"))
    seam_selection: EnumProperty(name="Seams", items=(("ALL", "All Seams", "Create one weld per detected path"), ("LONGEST", "Longest Only", "Create only the longest detected path")), default="ALL", update=changed("seam_selection"))
    auto_parent: BoolProperty(name="Parent to Source", description="Keep the weld attached when its source object is transformed", default=True, update=changed("auto_parent"))
    auto_adjust: BoolProperty(name="Adjust After Create", description="After Generate or Draw, move the mouse to size the new welds, click to set roll, then click to finish", default=True)
    draw_scope: EnumProperty(name="Draw On", items=(("SELECTED", "Selected Meshes", "Paint on selected visible meshes, or the selected weld's mesh sources"), ("VISIBLE", "Visible Meshes", "Paint on any visible mesh in this viewport, excluding weld outputs")), default="SELECTED")
    draw_sampling: IntProperty(name="Stroke Spacing", description="Minimum distance between stroke samples in screen pixels; smaller values record more detail", default=6, min=2, max=32, subtype="PIXEL")
    draw_smoothing: FloatProperty(name="Stroke Smoothing", description="Smooth a drawn stroke before projecting its path back onto the same mesh", default=0.25, min=0.0, max=1.0, subtype="FACTOR")
    draw_close: BoolProperty(name="Closed Stroke", description="Start each new stroke as a loop; C toggles the active or last stroke", default=False)
    live_update: BoolProperty(name="Live Update", description="Update the active weld after a short pause while adjusting settings", default=True)
    auto_load: BoolProperty(name="Auto Load Settings", description="Load each weld's own settings when selecting it", default=True)
    preview_enabled: BoolProperty(name="Automatic Light Preview", description="Use a temporary draft mesh while editing, then restore final quality", default=True)
    preview_delay: FloatProperty(name="Final Quality Delay", default=0.45, min=0.15, max=2.0, subtype="TIME")
    preset_choice: EnumProperty(name="Saved Preset", items=preset_items)
    preset_name: StringProperty(name="Preset Name", default="My Weld", maxlen=80)
    preset_favorites_only: BoolProperty(name="Favorites Only", default=False)
    batch_mode: EnumProperty(name="Batch Mode", items=(("ABSOLUTE", "Copy Active Settings", "Copy selected setting groups to selected welds"), ("SCALE", "Relative Size", "Scale each selected weld from its own current size")), default="ABSOLUTE")
    batch_size: BoolProperty(name="Size", default=True)
    batch_material: BoolProperty(name="Material and Heat Zone", default=False)
    batch_density: BoolProperty(name="Density and Stitches", default=False)
    batch_orientation: BoolProperty(name="Orientation", default=False)
    batch_shape: BoolProperty(name="Style and Profile", default=False)
    batch_scale: FloatProperty(name="Size Multiplier", default=1.1, min=0.01, max=100.0, precision=3)
    bake_target: PointerProperty(name="Low-detail Target", type=Object, description="Mesh receiving the baked textures; the result is created as a separate object")
    bake_resolution: EnumProperty(name="Texture Size", items=(("512", "512", "512 by 512 pixels"), ("1024", "1024", "1024 by 1024 pixels"), ("2048", "2048", "2048 by 2048 pixels"), ("4096", "4096", "4096 by 4096 pixels")), default="1024")
    bake_samples: IntProperty(name="Bake Samples", default=16, min=1, max=256)
    bake_margin: IntProperty(name="UV Margin", default=8, min=0, max=64)
    bake_cage: FloatProperty(name="Ray Start Offset", description="Start bake rays this far above the low-detail target; it must enclose the weld", default=0.015, min=0.00001, soft_max=0.2, precision=4, unit="LENGTH")
    bake_auto_uv: BoolProperty(name="Generate UV if Missing", default=True, description="Create a new UV layout on the output copy if the target has no UV map")
    bake_target_ratio: FloatProperty(name="Target Geometry Ratio", default=1.0, min=0.02, max=1.0, subtype="FACTOR", description="Optional decimation when preparing a low-detail target from a source")
    bake_directory: StringProperty(name="Output Folder", subtype="DIR_PATH", default="//WeldForge_Bakes/")
    bake_asset_name: StringProperty(name="Asset Name", default="WeldForge_Asset")
    bake_last_output: StringProperty(name="Last Bake", default="")
    active_weld: PointerProperty(name="Active Weld", type=Object)
    status_text: StringProperty(default="Select a curve, two meshes, or edges in Edit Mode")
    status_error: BoolProperty(default=False)


def configure_style_property(items):
    """Bind loaded thumbnail icons before RNA registration on every version.

    Blender 2.82 rejects defaults on a callback-backed EnumProperty. The list
    of weld styles is fixed, so a static enum also gives a reliable TIG default
    for newly created scenes and Reset Settings on all supported versions.
    """
    PWS2_Properties.__annotations__["weld_style"] = EnumProperty(
        name="Weld Style", items=items, default="TIG", update=style_changed,
    )


CLASSES = (PWS2_Properties,)
