# SPDX-License-Identifier: GPL-3.0-or-later
"""User actions. All destructive changes are native Blender undoable operators."""

import json
import random

import bpy
from bpy.props import StringProperty
from bpy.types import Operator
from mathutils import Vector

from . import runtime
from .constants import SETTING_KEYS, STYLE_DEFAULTS
from .pathing import extract_curve_paths, extract_edge_paths, extract_joint_paths, path_length


def _report_error(operator, context, exc):
    message = str(exc) or type(exc).__name__
    runtime.set_status(context.scene.pws_props, message, True)
    operator.report({"WARNING"}, message)
    return {"CANCELLED"}


def _activate(context, objects):
    if context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    for obj in context.selected_objects:
        obj.select_set(False)
    for obj in objects:
        obj.select_set(True)
    context.view_layer.objects.active = objects[0] if objects else None


def _resolve_sources(context, props):
    selected = [obj for obj in context.selected_objects if not obj.get("pws_is_weld", False) and not obj.get("pws_is_heat_zone", False)]
    meshes = [obj for obj in selected if obj.type == "MESH"]
    curves = [obj for obj in selected if obj.type == "CURVE"]
    mode = props.source_mode
    if mode == "AUTO":
        if len(selected) == 1 and len(curves) == 1:
            mode = "CURVE"
        elif len(selected) == 2 and len(meshes) == 2:
            mode = "TWO_OBJECTS"
        elif len(selected) == 1 and len(meshes) == 1:
            mode = "SELECTED_EDGES"
        else:
            raise ValueError("Select one curve, exactly two mesh objects, or one mesh with selected edges.")
    if mode == "CURVE":
        if len(curves) != 1:
            raise ValueError("Select exactly one Curve object. It may contain multiple splines.")
        return [curves[0]], mode
    if mode == "TWO_OBJECTS":
        if len(meshes) != 2:
            raise ValueError("Select exactly two Mesh objects for a joint.")
        # Active mesh is a predictable source parent, independent of name sorting.
        if context.active_object in meshes:
            meshes.remove(context.active_object)
            meshes.insert(0, context.active_object)
        return meshes, mode
    if len(meshes) != 1 or meshes[0].mode != "EDIT":
        raise ValueError("Select edges on one mesh in Edit Mode, then click Generate.")
    return meshes, "SELECTED_EDGES"


def _extract(sources, mode, props, edge_keys=None):
    keys = []
    if mode == "CURVE":
        paths = extract_curve_paths(sources[0], props.seam_samples)
    elif mode == "TWO_OBJECTS":
        paths = extract_joint_paths(sources[0], sources[1], props.joint_threshold, props.seam_samples, props.path_smoothing)
    else:
        paths, keys = extract_edge_paths(sources[0], props.seam_samples, edge_keys=edge_keys)
    paths = [path for path in paths if len(path.points) >= 2 and path_length(path) > 1e-8]
    if not paths:
        raise ValueError("No usable weld path was found. Check the selected source.")
    if len(paths) > 64:
        raise ValueError("More than 64 separate paths were found. Select a smaller source region.")
    return paths, keys


def _match_source_path(obj, paths, sources, mode):
    if mode in {"CURVE", "SELECTED_EDGES"}:
        # Source names can change without changing the identity of a spline.
        tag = obj.get("pws_source_label", "").rsplit(" / ", 1)[-1]
        for index, path in enumerate(paths):
            if path.label.rsplit(" / ", 1)[-1] == tag:
                return index, path
        index = int(obj.get("pws_path_index", 0))
        if index >= len(paths):
            raise ValueError("The original path no longer exists. Select its new source and Generate again.")
        return index, paths[index]

    # Intersection components are sorted by length. Their order is not an ID:
    # changing one pipe's radius can move it from Seam 2 to Seam 1. Compare
    # source-local anchors instead, weighted by each source's world extent.
    anchors = []
    for index, source in enumerate(sources[:2]):
        key = "pws_anchor_" + ("a" if index == 0 else "b")
        if key not in obj:
            continue
        expected = source.matrix_world @ Vector(obj[key])
        bounds = [source.matrix_world @ Vector(point) for point in source.bound_box]
        extent = max((a - b).length for a in bounds for b in bounds)
        anchors.append((expected, max(extent, 1e-5)))
    if not anchors:
        previous = runtime.transform_path(runtime.read_path(obj), obj.matrix_world)
        anchors = [(sum(previous.points, Vector()) / len(previous.points), 1.0)]

    def score(index_path):
        _index, path = index_path
        center = sum(path.points, Vector()) / len(path.points)
        return sum((center - anchor).length_squared / (extent * extent) for anchor, extent in anchors)

    return min(enumerate(paths), key=score)


class _ActiveWeld:
    @classmethod
    def poll(cls, context):
        obj = runtime.get_target_weld(context)
        return obj is not None and obj.mode == "OBJECT"


class PWS2_OT_GenerateWeld(Operator):
    bl_idname = "pws.generate_weld"
    bl_label = "Generate Weld"
    bl_description = "Create welds from the selected curve, joint, or mesh edges"
    bl_options = {"REGISTER", "UNDO", "BLOCKING"}

    def invoke(self, context, event):
        from . import interaction, draw_operator, edit_path, game_bake
        if interaction.is_active() or draw_operator.is_active() or edit_path.is_active() or game_bake.is_active():
            self.report({"WARNING"}, "Finish or cancel the current weld operation first")
            return {"CANCELLED"}
        self._selection = interaction.SelectionSnapshot(context)
        self._panel_start = runtime.settings_from_props(context.scene.pws_props)
        result = self.execute(context)
        if result != {"FINISHED"}:
            self._selection.restore(context)
            return result
        if not context.scene.pws_props.auto_adjust or context.area is None or context.area.type != "VIEW_3D":
            return result
        try:
            self._session = interaction.AdjustSession(context, event, self._created, created=True, selection=self._selection, panel_start=self._panel_start)
            context.window_manager.modal_handler_add(self)
            return {"RUNNING_MODAL"}
        except Exception as exc:
            for obj in self._created:
                if runtime.object_exists(obj):
                    runtime.remove_weld(obj)
            with runtime.suspend_updates():
                for key, value in self._panel_start.items():
                    setattr(context.scene.pws_props, key, value)
            self._selection.restore(context)
            return _report_error(self, context, exc)

    def modal(self, context, event):
        return self._session.handle(context, event)

    def cancel(self, context):
        if getattr(self, "_session", None):
            self._session.cancel(context)

    def execute(self, context):
        props = context.scene.pws_props
        created = []
        self._created = created
        try:
            sources, mode = _resolve_sources(context, props)
            paths, edge_keys = _extract(sources, mode, props)
            indexed_paths = list(enumerate(paths))
            if props.seam_selection == "LONGEST":
                indexed_paths = [max(indexed_paths, key=lambda item: path_length(item[1]))]
            if context.mode != "OBJECT":
                bpy.ops.object.mode_set(mode="OBJECT")
            for index, path in indexed_paths:
                obj = runtime.create_weld(context, path, props, sources, mode, edge_keys, index)
                if mode == "SELECTED_EDGES":
                    obj["pws_source_topology"] = [len(sources[0].data.vertices), len(sources[0].data.edges)]
                created.append(obj)
            _activate(context, created)
            runtime.load_settings(created[0], props)
            message = "Created {} {} weld{}".format(len(created), props.weld_style, "s" if len(created) != 1 else "")
            runtime.set_status(props, message)
            self.report({"INFO"}, message)
            return {"FINISHED"}
        except Exception as exc:
            for obj in created:
                if runtime.object_exists(obj):
                    runtime.remove_weld(obj)
            return _report_error(self, context, exc)


class PWS2_OT_UpdateWeld(_ActiveWeld, Operator):
    bl_idname = "pws.update_weld"
    bl_label = "Update Weld"
    bl_description = "Apply the panel settings to the active weld using its saved full path"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        obj = runtime.get_target_weld(context)
        props = context.scene.pws_props
        try:
            runtime._sync_target(props, context, ())
            runtime.cancel_pending(obj)
            runtime.rebuild_weld(obj, runtime.settings_from_props(props))
            runtime.load_settings(obj, props)
            runtime.set_status(props, "Updated " + obj.name)
            return {"FINISHED"}
        except Exception as exc:
            return _report_error(self, context, exc)


class PWS2_OT_RefreshSource(_ActiveWeld, Operator):
    bl_idname = "pws.refresh_source"
    bl_label = "Refresh Source"
    bl_description = "Read the source geometry again after moving or editing the source"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        obj = runtime.get_target_weld(context)
        props = context.scene.pws_props
        try:
            runtime._sync_target(props, context, ())
            sources = [o for o in (obj.pws_source_a, obj.pws_source_b) if runtime.object_exists(o)]
            mode = obj.get("pws_source_mode", "")
            required = 2 if mode == "TWO_OBJECTS" else 1
            if not mode or len(sources) < required:
                raise ValueError("The original source is unavailable. Select a source and Generate a new weld.")
            edge_keys = json.loads(obj.get("pws_edge_keys", "[]")) if mode == "SELECTED_EDGES" else None
            if mode == "SELECTED_EDGES":
                topology = list(obj.get("pws_source_topology", []))
                if topology and topology != [len(sources[0].data.vertices), len(sources[0].data.edges)]:
                    raise ValueError("The source topology changed. Select its edges again and Generate a new weld.")
            if obj.get("pws_manual_path") and sources[0].type != "MESH":
                raise ValueError("Use Edit Path for this manually edited curve path.")
            if mode == "DRAW" or obj.get("pws_manual_path"):
                from .surface import refresh_draw_path
                path = refresh_draw_path(obj, sources[0], context.evaluated_depsgraph_get())
                index = int(obj.get("pws_path_index", 0))
            else:
                paths, _keys = _extract(sources, mode, props, edge_keys)
                index, path = _match_source_path(obj, paths, sources, mode)
            local_path = runtime.transform_path(path, obj.matrix_world.inverted_safe())
            old_path = runtime.read_path(obj)
            runtime.cancel_pending(obj)
            runtime.store_path(obj, local_path)
            try:
                runtime.rebuild_weld(obj, runtime.settings_from_props(props))
            except Exception:
                runtime.store_path(obj, old_path)
                raise
            runtime.store_source_identity(obj, path, sources, index)
            if "pws_edit_controls" in obj:
                del obj["pws_edit_controls"]
            runtime.set_status(props, "Source refreshed for " + obj.name)
            self.report({"INFO"}, "Source path refreshed")
            return {"FINISHED"}
        except Exception as exc:
            return _report_error(self, context, exc)


class PWS2_OT_LoadSettings(_ActiveWeld, Operator):
    bl_idname = "pws.load_settings"
    bl_label = "Load Settings"
    bl_description = "Restore the selected weld's saved settings to the panel"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        try:
            obj = runtime.get_target_weld(context)
            runtime.cancel_pending(obj)
            runtime.load_settings(obj, context.scene.pws_props)
            return {"FINISHED"}
        except Exception as exc:
            return _report_error(self, context, exc)


class PWS2_OT_RandomizePattern(Operator):
    bl_idname = "pws.randomize_pattern"
    bl_label = "Randomize Pattern"
    bl_description = "Choose a new random seed for a fresh variation"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        props = context.scene.pws_props
        props.seed = random.randint(0, 99999)
        if runtime.get_target_weld(context) and not props.live_update:
            return bpy.ops.pws.update_weld()
        return {"FINISHED"}


class PWS2_OT_ResetSettings(Operator):
    bl_idname = "pws.reset_settings"
    bl_label = "Reset Settings"
    bl_description = "Restore the default TIG shape and stainless steel finish"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        props = context.scene.pws_props
        obj = runtime.get_target_weld(context)
        try:
            runtime.cancel_pending(obj)
            with runtime.suspend_updates():
                for key in SETTING_KEYS:
                    props.property_unset(key)
            if obj:
                runtime.rebuild_weld(obj, runtime.settings_from_props(props))
                runtime.load_settings(obj, props)
            runtime.set_status(props, "Default TIG settings restored")
            return {"FINISHED"}
        except Exception as exc:
            return _report_error(self, context, exc)


class PWS2_OT_ApplyStyle(Operator):
    bl_idname = "pws.apply_style"
    bl_label = "Use Weld Style"
    bl_description = "Choose a weld style while keeping the current size"
    bl_options = {"REGISTER", "UNDO"}
    style: StringProperty(default="TIG")

    def execute(self, context):
        if self.style not in STYLE_DEFAULTS:
            return {"CANCELLED"}
        context.scene.pws_props.weld_style = self.style
        return {"FINISHED"}


class PWS2_OT_SelectSources(_ActiveWeld, Operator):
    bl_idname = "pws.select_sources"
    bl_label = "Select Sources"
    bl_description = "Select the original source objects of this weld"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        obj = runtime.get_target_weld(context)
        sources = [o for o in (obj.pws_source_a, obj.pws_source_b) if runtime.object_exists(o) and o.name in context.view_layer.objects]
        if not sources:
            return _report_error(self, context, ValueError("The source objects are no longer available in this view layer."))
        for source in sources:
            source.hide_set(False)
        _activate(context, sources)
        runtime.set_status(context.scene.pws_props, "Source objects selected")
        return {"FINISHED"}


class PWS2_OT_ExportPath(_ActiveWeld, Operator):
    bl_idname = "pws.export_path"
    bl_label = "Path to Curve"
    bl_description = "Create an editable guide curve from the full saved path"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        obj = runtime.get_target_weld(context)
        try:
            path = runtime.read_path(obj)
            data = bpy.data.curves.new(obj.name + "_Guide", "CURVE")
            data.dimensions = "3D"
            spline = data.splines.new("POLY")
            spline.points.add(len(path.points) - 1)
            for point, co in zip(spline.points, path.points):
                point.co = (*co, 1.0)
            spline.use_cyclic_u = path.closed
            guide = bpy.data.objects.new(data.name, data)
            runtime.get_collection(context.scene).objects.link(guide)
            guide.matrix_world = obj.matrix_world.copy()
            _activate(context, [guide])
            runtime.set_status(context.scene.pws_props, "Guide curve created — edit it, then Generate")
            return {"FINISHED"}
        except Exception as exc:
            return _report_error(self, context, exc)


class PWS2_OT_ApplyWeld(_ActiveWeld, Operator):
    bl_idname = "pws.apply_weld"
    bl_label = "Apply as Static Mesh"
    bl_description = "Bake the evaluated geometry and remove procedural weld controls; Undo restores them"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        obj = runtime.get_target_weld(context)
        try:
            # Finish a queued edit before evaluating the final geometry.
            job = runtime._pending.pop(runtime.token_for(obj), None)
            if job:
                runtime.rebuild_weld(obj, job["settings"])
            from . import adaptive_preview, heat_zone
            adaptive_preview.finish(obj)
            depsgraph = context.evaluated_depsgraph_get()
            evaluated = obj.evaluated_get(depsgraph)
            mesh = bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=True, depsgraph=depsgraph)
            if mesh is None or not mesh.vertices:
                if mesh:
                    bpy.data.meshes.remove(mesh)
                raise ValueError("Unable to bake an empty weld.")
            old_mesh = obj.data
            obj.data = mesh
            obj.modifiers.clear()
            heat_zone.freeze_heat_zone(obj)
            for key in list(obj.keys()):
                if key.startswith("pws_"):
                    del obj[key]
            obj.pws_source_a = None
            obj.pws_source_b = None
            context.scene.pws_props.active_weld = None
            if old_mesh.users == 0:
                bpy.data.meshes.remove(old_mesh)
            runtime.set_status(context.scene.pws_props, "Applied " + obj.name + " as a static mesh")
            return {"FINISHED"}
        except Exception as exc:
            return _report_error(self, context, exc)


class PWS2_OT_RemoveWeld(_ActiveWeld, Operator):
    bl_idname = "pws.remove_weld"
    bl_label = "Remove Weld"
    bl_description = "Remove the selected weld objects and keep their source geometry"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        targets = [o for o in context.selected_objects if o.type == "MESH" and o.get("pws_is_weld")]
        if not targets:
            return {"CANCELLED"}
        count = len(targets)
        for obj in targets:
            runtime.remove_weld(obj)
        context.scene.pws_props.active_weld = None
        runtime.set_status(context.scene.pws_props, "Removed {} weld{}".format(count, "s" if count != 1 else ""))
        return {"FINISHED"}


class PWS2_OT_AdjustWeld(_ActiveWeld, Operator):
    bl_idname = "pws.adjust_weld"
    bl_label = "Adjust in Viewport"
    bl_description = "Move the mouse to set size; click to set roll; click again to finish; Esc cancels"
    bl_options = {"REGISTER", "UNDO", "BLOCKING"}

    @classmethod
    def poll(cls, context):
        return _ActiveWeld.poll(context) and context.area is not None and context.area.type == "VIEW_3D"

    def invoke(self, context, event):
        from . import interaction, draw_operator, edit_path, game_bake
        if interaction.is_active() or draw_operator.is_active() or edit_path.is_active() or game_bake.is_active():
            self.report({"WARNING"}, "Finish or cancel the current weld operation first")
            return {"CANCELLED"}
        obj = runtime.get_target_weld(context)
        if obj is None:
            return {"CANCELLED"}
        try:
            runtime._sync_target(context.scene.pws_props, context, ())
            self._session = interaction.AdjustSession(context, event, [obj])
            context.window_manager.modal_handler_add(self)
            return {"RUNNING_MODAL"}
        except Exception as exc:
            if getattr(self, "_session", None):
                self._session.cancel(context)
            return _report_error(self, context, exc)

    def modal(self, context, event):
        return self._session.handle(context, event)

    def cancel(self, context):
        if getattr(self, "_session", None):
            self._session.cancel(context)


from .draw_operator import PWS2_OT_DrawWeld


CLASSES = (
    PWS2_OT_GenerateWeld, PWS2_OT_DrawWeld, PWS2_OT_UpdateWeld, PWS2_OT_RefreshSource,
    PWS2_OT_LoadSettings, PWS2_OT_RandomizePattern, PWS2_OT_ResetSettings,
    PWS2_OT_ApplyStyle, PWS2_OT_SelectSources, PWS2_OT_ExportPath,
    PWS2_OT_ApplyWeld, PWS2_OT_RemoveWeld, PWS2_OT_AdjustWeld,
)
