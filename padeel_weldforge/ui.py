# SPDX-License-Identifier: GPL-3.0-or-later
"""Compact artist-facing sidebar, grouped by the order of a welding workflow."""

import textwrap

from bpy.types import Panel


def _settings(context):
    return context.scene.pws_props


def _target(context):
    obj = context.active_object
    if obj is not None and obj.get("pws_is_weld", False):
        return obj
    return None


def _effective_source_mode(context, props):
    """Keep source-specific controls visible after Generate selects the weld."""
    weld = _target(context)
    if weld is not None and weld.get("pws_source_mode", "") == "DRAW":
        return "DRAW"
    if props.source_mode != "AUTO":
        return props.source_mode
    if weld is not None:
        recorded = weld.get("pws_source_mode", "")
        if recorded in {"CURVE", "TWO_OBJECTS", "SELECTED_EDGES", "DRAW"}:
            return recorded
    sources = [obj for obj in context.selected_objects if not obj.get("pws_is_weld", False) and not obj.get("pws_is_heat_zone", False)]
    if len(sources) == 2 and all(obj.type == "MESH" for obj in sources):
        return "TWO_OBJECTS"
    if len(sources) == 1 and sources[0].type == "CURVE":
        return "CURVE"
    if len(sources) == 1 and sources[0].type == "MESH" and sources[0].mode == "EDIT":
        return "SELECTED_EDGES"
    return "AUTO"


def _source_status(context, props):
    selected = [obj for obj in context.selected_objects if not obj.get("pws_is_weld", False) and not obj.get("pws_is_heat_zone", False)]
    weld = _target(context)
    if not selected and weld is not None and weld.get("pws_source_mode", "") == "DRAW":
        return "Drawn weld selected", "GREASEPENCIL", False
    meshes = [obj for obj in selected if obj.type == "MESH"]
    curves = [obj for obj in selected if obj.type == "CURVE"]
    edge_count = sum(getattr(obj.data, "total_edge_sel", 0) for obj in meshes if obj.mode == "EDIT")
    if len(selected) == 1 and len(meshes) == 1 and context.mode == "OBJECT":
        return "Mesh ready for Draw Weld", "GREASEPENCIL", True
    mode = props.source_mode
    if mode == "AUTO":
        if len(curves) == 1 and len(selected) == 1:
            return "Curve ready", "CURVE_DATA", True
        if len(meshes) == 2 and len(selected) == 2:
            return "Two meshes ready", "OUTLINER_OB_MESH", True
        if len(meshes) == 1 and context.mode == "EDIT_MESH":
            if edge_count:
                return str(edge_count) + " selected edges ready", "EDGESEL", True
            return "Edit Mode: select connected edges", "INFO", False
        return "Select a curve, two meshes, or edges", "INFO", False
    if mode == "CURVE":
        return ("Curve ready", "CURVE_DATA", True) if curves else ("Select a Curve object", "INFO", False)
    if mode == "TWO_OBJECTS":
        return ("Two meshes ready", "OUTLINER_OB_MESH", True) if len(meshes) == 2 else ("Select two Mesh objects", "INFO", False)
    if meshes and context.mode == "EDIT_MESH" and edge_count:
        return str(edge_count) + " selected edges ready", "EDGESEL", True
    return "Edit Mode: select connected edges", "INFO", False


def _note(layout, text, icon="INFO", width=38):
    lines = textwrap.wrap(text, width=width) or [""]
    col = layout.column(align=True)
    for index, line in enumerate(lines):
        col.label(text=line, icon=icon if index == 0 else "NONE")


def _form(layout):
    layout.use_property_split = True
    layout.use_property_decorate = False
    return layout.column(align=True)


class _Sidebar:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "PadeeL-WeldForge"

    @classmethod
    def poll(cls, context):
        return context.scene is not None and hasattr(context.scene, "pws_props")


class PWS2_PT_MainPanel(_Sidebar, Panel):
    bl_label = "PadeeL-WeldForge"
    bl_idname = "PWS2_PT_main_panel"
    bl_order = 0

    def draw(self, context):
        layout = self.layout
        props = _settings(context)
        weld = _target(context)

        # The native icon browser gives one large active preview and a compact
        # style popup without permanently occupying the entire sidebar height.
        browser = layout.box()
        row = browser.row()
        row.alignment = "CENTER"
        row.template_icon_view(props, "weld_style", show_labels=True, scale=6.2, scale_popup=5.0)
        row = browser.row()
        row.alignment = "CENTER"
        row.prop(props, "weld_style", text="")
        if props.weld_style in {"SMOOTH_BEAD", "STACKED_DIMES"}:
            _note(browser, "Pilihan finish di Material: Polished Steel atau Titanium Heat Tint.", "MATERIAL")

        status, icon, _ready = _source_status(context, props)
        _note(layout, status, icon)

        row = layout.row(align=True)
        row.scale_y = 1.45
        row.operator("pws.generate_weld", text="Generate", icon="ADD")
        row.operator("pws.draw_weld", text="Draw Weld", icon="GREASEPENCIL")

        row = layout.row(align=True)
        row.prop(props, "auto_adjust", text="Auto Adjust: Size / Roll", toggle=True)

        row = layout.row(align=True)
        row.enabled = weld is not None
        row.operator("pws.update_weld", text="Update", icon="FILE_REFRESH")
        row.operator("pws.adjust_weld", text="Adjust", icon="ORIENTATION_VIEW")
        row.prop(props, "live_update", text="", icon="FILE_REFRESH", toggle=True)

        if weld is not None:
            row = layout.row(align=True)
            row.label(text=weld.name, icon="MESH_DATA")
            row.operator("pws.load_settings", text="", icon="IMPORT")

        if props.status_text:
            box = layout.box()
            box.alert = props.status_error
            _note(box, props.status_text, "ERROR" if props.status_error else "CHECKMARK")


class PWS2_PT_Source(_Sidebar, Panel):
    bl_label = "01  Source"
    bl_idname = "PWS2_PT_source"
    bl_parent_id = "PWS2_PT_main_panel"
    bl_order = 1

    def draw(self, context):
        props = _settings(context)
        col = _form(self.layout)
        col.prop(props, "source_mode", text="Generate From")
        col.prop(props, "seam_selection", text="Seams")

        mode = _effective_source_mode(context, props)
        if mode == "TWO_OBJECTS":
            col.prop(props, "joint_threshold", text="Joint Distance")
            _note(self.layout, "Gunakan jarak kecil untuk memilih sambungan yang tepat.")
        elif mode == "SELECTED_EDGES":
            _note(self.layout, "Pilih edge di Edit Mode. Loop tertutup dan jalur terpisah didukung.")
        elif mode == "CURVE":
            _note(self.layout, "Setiap spline menjadi jalur las. Curve boleh terbuka atau tertutup.")
        elif mode == "DRAW":
            _note(self.layout, "Jalur digambar pada permukaan. Refresh memproyeksikan ulang ke sumber yang sama.")

        row = self.layout.row(align=True)
        row.enabled = _target(context) is not None
        row.operator("pws.refresh_source", text="Refresh Source", icon="FILE_REFRESH")
        row.operator("pws.select_sources", text="", icon="RESTRICT_SELECT_OFF")
        row = self.layout.row()
        row.enabled = _target(context) is not None
        row.operator("pws.edit_path", text="Edit Path", icon="EDITMODE_HLT")


class PWS2_PT_Draw(_Sidebar, Panel):
    bl_label = "Draw Settings"
    bl_idname = "PWS2_PT_draw"
    bl_parent_id = "PWS2_PT_source"
    bl_options = {"DEFAULT_CLOSED"}
    bl_order = 2

    def draw(self, context):
        props = _settings(context)
        col = _form(self.layout)
        col.prop(props, "draw_scope", text="Draw On")
        col.prop(props, "draw_sampling", text="Sample Spacing")
        col.prop(props, "draw_smoothing", text="Stroke Smoothing", slider=True)
        col.prop(props, "draw_close", text="Closed Loop")
        _note(self.layout, "Drag klik kiri pada mesh. Enter membuat las; Esc membatalkan.", "GREASEPENCIL")
        _note(self.layout, "MMB: putar tampilan. Shift+MMB: geser. Roda / Ctrl+MMB: zoom.")
        _note(self.layout, "Lepas navigasi, lalu drag klik kiri lagi untuk melanjutkan. Backspace: hapus stroke. C: loop.")


class PWS2_PT_Shape(_Sidebar, Panel):
    bl_label = "02  Shape"
    bl_idname = "PWS2_PT_shape"
    bl_parent_id = "PWS2_PT_main_panel"
    bl_order = 2

    def draw(self, context):
        props = _settings(context)
        col = _form(self.layout)
        col.prop(props, "width", text="Width")
        col.prop(props, "thickness", text="Height")
        col.prop(props, "length_scale", text="Length", slider=True)
        col.prop(props, "density_mode", text="Density")
        if props.density_mode == "DISTANCE":
            col.prop(props, "ripple_distance", text="Ripple Distance")
            col.prop(props, "density_fit_loop", text="Fit Closed Loop")
        else:
            col.prop(props, "pattern_count", text="Ripples")
            col.prop(props, "spacing", text="Spacing")
        col.prop(props, "bead_profile", text="Profile", slider=True)

        self.layout.separator(factor=0.5)
        col = _form(self.layout)
        col.prop(props, "normal_offset", text="Surface Offset")
        col.prop(props, "roll", text="Roll")
        col.prop(props, "normal_mode", text="Orientation")
        col.prop(props, "flip_normal", text="Flip Direction")


class PWS2_PT_Pattern(_Sidebar, Panel):
    bl_label = "Pattern & Ends"
    bl_idname = "PWS2_PT_pattern"
    bl_parent_id = "PWS2_PT_shape"
    bl_options = {"DEFAULT_CLOSED"}
    bl_order = 3

    def draw(self, context):
        props = _settings(context)
        col = _form(self.layout)
        col.prop(props, "randomness", text="Variation", slider=True)
        row = col.row(align=True)
        row.prop(props, "seed")
        row.operator("pws.randomize_pattern", text="", icon="FILE_REFRESH")
        col.separator(factor=0.5)
        col.prop(props, "taper_start", text="Start Taper", slider=True)
        col.prop(props, "taper_end", text="End Taper", slider=True)
        _note(self.layout, "Taper berlaku pada ujung jalur terbuka.")


class PWS2_PT_Material(_Sidebar, Panel):
    bl_label = "03  Material"
    bl_idname = "PWS2_PT_material"
    bl_parent_id = "PWS2_PT_main_panel"
    bl_options = {"DEFAULT_CLOSED"}
    bl_order = 4

    def draw(self, context):
        props = _settings(context)
        col = _form(self.layout)
        col.prop(props, "material_preset", text="Finish")
        col.prop(props, "weld_color", text="Base Color")
        col.prop(props, "metallic", slider=True)
        col.prop(props, "roughness", slider=True)
        col.prop(props, "heat_tint", text="Heat Tint", slider=True)
        if props.material_preset == "TITANIUM_HEAT":
            col.prop(props, "titanium_band_width", text="Band Width", slider=True)
            col.prop(props, "titanium_variation", text="Color Variation", slider=True)
        col.prop(props, "bump_strength", text="Micro Detail", slider=True)
        col.separator(factor=0.5)
        col.prop(props, "use_emission", text="Hot Metal Glow")
        if props.use_emission:
            col.prop(props, "emission_color", text="Glow Color")
            col.prop(props, "emission_strength", text="Strength")
        _note(self.layout, "Lihat material di Material Preview atau Rendered.", "MATERIAL")


class PWS2_PT_Finish(_Sidebar, Panel):
    bl_label = "04  Quality & Finish"
    bl_idname = "PWS2_PT_finish"
    bl_parent_id = "PWS2_PT_main_panel"
    bl_options = {"DEFAULT_CLOSED"}
    bl_order = 5

    def draw(self, context):
        props = _settings(context)
        col = _form(self.layout)
        col.prop(props, "resolution", text="Quality")
        col.prop(props, "radial_segments", text="Profile Segments")
        col.prop(props, "subdivisions", text="Subdivision")
        col.prop(props, "use_smooth", text="Smooth Shading")
        col.prop(props, "use_bevel", text="Bevel")
        if props.use_bevel:
            col.prop(props, "bevel_width", text="Bevel Width")
        self.layout.separator()
        from .adaptive_preview import draw_quality_status
        draw_quality_status(self.layout, context)


class PWS2_PT_Advanced(_Sidebar, Panel):
    bl_label = "Advanced"
    bl_idname = "PWS2_PT_advanced"
    bl_parent_id = "PWS2_PT_finish"
    bl_options = {"DEFAULT_CLOSED"}
    bl_order = 6

    def draw(self, context):
        props = _settings(context)
        col = _form(self.layout)
        col.prop(props, "seam_samples", text="Path Samples")
        col.prop(props, "path_smoothing", text="Path Smoothing", slider=True)
        col.prop(props, "auto_parent", text="Parent New Welds")
        col.prop(props, "auto_load", text="Auto-load Settings")
        _note(self.layout, "Setelah bentuk sumber berubah, gunakan Refresh Source.")


class PWS2_PT_Manage(_Sidebar, Panel):
    bl_label = "05  Manage Weld"
    bl_idname = "PWS2_PT_manage"
    bl_parent_id = "PWS2_PT_main_panel"
    bl_options = {"DEFAULT_CLOSED"}
    bl_order = 7

    def draw(self, context):
        layout = self.layout
        weld = _target(context)
        if weld is not None:
            layout.label(text=weld.name, icon="MESH_DATA")
        else:
            _note(layout, "Pilih objek las untuk mengedit atau menerapkannya.")
        action = layout.column(align=True)
        action.enabled = weld is not None
        row = action.row(align=True)
        row.operator("pws.load_settings", text="Load Settings", icon="IMPORT")
        row.operator("pws.export_path", text="Path to Curve", icon="CURVE_DATA")
        action.operator("pws.edit_path", text="Edit Path", icon="EDITMODE_HLT")
        action.operator("pws.apply_weld", text="Apply as Static Mesh", icon="CHECKMARK")
        action.operator("pws.remove_weld", text="Remove Weld", icon="TRASH")
        layout.separator(factor=0.5)
        layout.operator("pws.reset_settings", text="Reset Settings", icon="LOOP_BACK")


class PWS2_PT_UserPresets(_Sidebar, Panel):
    bl_label = "Preset Library"
    bl_idname = "PWS2_PT_user_presets"
    bl_parent_id = "PWS2_PT_main_panel"
    bl_options = {"DEFAULT_CLOSED"}
    bl_order = 0

    def draw(self, context):
        from .user_presets import draw_presets
        draw_presets(self.layout, context)
        _note(self.layout, "Simpan kombinasi bentuk dan material. Bagikan preset lewat file JSON.")


class PWS2_PT_Stitch(_Sidebar, Panel):
    bl_label = "Stitch Weld"
    bl_idname = "PWS2_PT_stitch"
    bl_parent_id = "PWS2_PT_shape"
    bl_options = {"DEFAULT_CLOSED"}
    bl_order = 4

    def draw_header(self, context):
        self.layout.prop(_settings(context), "stitch_enabled", text="")

    def draw(self, context):
        props = _settings(context)
        col = _form(self.layout)
        col.enabled = props.stitch_enabled
        col.prop(props, "stitch_length", text="Weld Length")
        col.prop(props, "stitch_gap", text="Gap Length")
        col.prop(props, "stitch_offset", text="Start Offset")
        col.prop(props, "stitch_variation", text="Variation", slider=True)
        col.prop(props, "stitch_taper", text="End Taper", slider=True)
        _note(self.layout, "Bagian las dan jeda mengikuti ukuran jalur. Jeda tidak memiliki mesh penghubung.")


class PWS2_PT_HeatZone(_Sidebar, Panel):
    bl_label = "Heat Zone on Source"
    bl_idname = "PWS2_PT_heat_zone"
    bl_parent_id = "PWS2_PT_material"
    bl_options = {"DEFAULT_CLOSED"}
    bl_order = 1

    def draw_header(self, context):
        self.layout.prop(_settings(context), "heat_zone_enabled", text="")

    def draw(self, context):
        props = _settings(context)
        col = _form(self.layout)
        col.enabled = props.heat_zone_enabled
        col.prop(props, "heat_zone_palette", text="Palette")
        col.prop(props, "heat_zone_width", text="Total Width")
        col.prop(props, "heat_zone_strength", text="Strength", slider=True)
        col.prop(props, "heat_zone_softness", text="Soft Edges", slider=True)
        col.prop(props, "heat_zone_variation", text="Variation", slider=True)
        weld = _target(context)
        if weld is not None and props.heat_zone_enabled:
            _note(self.layout, weld.get("pws_heat_status", "Update the weld to project its heat zone"))
        _note(self.layout, "Lapisan warna mengikuti mesh sumber. Tampilkan di Material Preview atau Rendered.")


class PWS2_PT_Batch(_Sidebar, Panel):
    bl_label = "Edit Selected Welds"
    bl_idname = "PWS2_PT_batch"
    bl_parent_id = "PWS2_PT_manage"
    bl_options = {"DEFAULT_CLOSED"}
    bl_order = 1

    def draw(self, context):
        from .batch_edit import draw_batch
        draw_batch(self.layout, context)
        _note(self.layout, "Pilih beberapa las. Copy memakai pengaturan las aktif; Relative Size mengalikan ukuran masing-masing.")


class PWS2_PT_GameBake(_Sidebar, Panel):
    bl_label = "06  Game Assets / Roblox"
    bl_idname = "PWS2_PT_game_bake"
    bl_parent_id = "PWS2_PT_main_panel"
    bl_options = {"DEFAULT_CLOSED"}
    bl_order = 8

    def draw(self, context):
        layout = self.layout
        props = _settings(context)
        col = _form(layout)
        col.prop(props, "bake_target", text="Low-detail Target")
        col.prop(props, "bake_target_ratio", text="Target Geometry", slider=True)
        layout.operator("pws.prepare_bake_target", text="Prepare Target from Source", icon="DUPLICATE")
        col = _form(layout)
        col.prop(props, "bake_resolution", text="Texture Size")
        col.prop(props, "bake_samples", text="Samples")
        col.prop(props, "bake_margin", text="UV Margin")
        col.prop(props, "bake_cage", text="Ray Start Offset")
        col.prop(props, "bake_auto_uv", text="Generate Missing UV")
        col.prop(props, "bake_asset_name", text="Asset Name")
        col.prop(props, "bake_directory", text="Output Folder")
        action = layout.row()
        action.scale_y = 1.3
        action.enabled = props.bake_target is not None
        action.operator("pws.bake_game_asset", text="Bake + Export OBJ / PNG", icon="RENDER_STILL")
        _note(layout, "Pilih sumber atau las detail, lalu bake ke target. Setiap ekspor memakai folder baru.")
        _note(layout, "Normal map menambah detail tampilan; tonjolan pada siluet tetap memerlukan geometri.")
        if props.bake_last_output:
            _note(layout, "Tersimpan: " + props.bake_last_output, "FILE_FOLDER")
            row = layout.row(align=True)
            row.operator("pws.show_bake_result", text="Show Result", icon="HIDE_OFF")
            row.operator("pws.show_bake_sources", text="Show Sources", icon="MESH_DATA")


CLASSES = (
    PWS2_PT_MainPanel,
    PWS2_PT_UserPresets,
    PWS2_PT_Source,
    PWS2_PT_Draw,
    PWS2_PT_Shape,
    PWS2_PT_Pattern,
    PWS2_PT_Stitch,
    PWS2_PT_Material,
    PWS2_PT_HeatZone,
    PWS2_PT_Finish,
    PWS2_PT_Advanced,
    PWS2_PT_Manage,
    PWS2_PT_Batch,
    PWS2_PT_GameBake,
)
