"""Install a built ZIP with Blender's native preferences/extension operator.

Run Blender with isolated BLENDER_USER_CONFIG and BLENDER_USER_SCRIPTS, then:
--background --factory-startup --python-exit-code 1
--python tests/test_install_zip.py -- /absolute/path/to/addon.zip

Add --extension after the ZIP path to use Extensions on Blender 4.2+.

This intentionally imports the installed copy, without adding the source tree
to sys.path. It creates a weld, disables the add-on, then removes the copy.
"""

import importlib
import json
import os
from pathlib import Path
import platform
import sys

import addon_utils
import bpy


MODULE = "padeel_weldforge"
ROOT = Path(__file__).resolve().parents[1]


def main():
    archive = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    scripts = Path(os.environ["BLENDER_USER_SCRIPTS"]).resolve()
    assert scripts != ROOT and ROOT / MODULE != scripts / "addons" / MODULE
    extension = "--extension" in sys.argv[sys.argv.index("--") + 2:]
    repo = None
    if extension:
        assert bpy.app.version >= (4, 2, 0)
        destination = scripts.parent / "extensions"
        destination.mkdir(parents=True, exist_ok=True)
        repo = bpy.context.preferences.extensions.repos.new(
            name="Isolated WeldForge test", module="padeel_test",
            custom_directory=str(destination),
        )
        result = bpy.ops.extensions.package_install_files(
            filepath=str(archive), repo=repo.module, enable_on_install=True,
        )
        assert result == {"FINISHED"}, result
        module_name = "bl_ext." + repo.module + "." + MODULE
        module = importlib.import_module(module_name)
    else:
        destination = scripts
        module_name = MODULE
        result = bpy.ops.preferences.addon_install(filepath=str(archive), overwrite=True)
        assert result == {"FINISHED"}, result
        addon_utils.modules_refresh()
        module = addon_utils.enable(module_name, default_set=True, persistent=True)
        assert module is not None
    installed = Path(module.__file__).resolve()
    assert destination in installed.parents, (destination, installed)
    if extension:
        import tomllib
        manifest = tomllib.loads((installed.parent / "blender_manifest.toml").read_text(encoding="utf8"))
        assert manifest["version"] == "1.3.0"
        assert manifest["maintainer"] == "PadeeL"
        assert manifest["blender_version_min"] == "4.2.0"
        assert "bl_info" not in vars(module)
    else:
        assert module.bl_info["version"] == (1, 3, 0)
        assert module.bl_info["author"] == "PadeeL"
        assert module.bl_info["blender"] == (2, 82, 0)
    assert hasattr(bpy.types.Scene, "pws_props")
    assert bpy.context.scene.pws_props.weld_style == "TIG"
    assert len(module.previews.style_items()) == 10
    assert len(module.constants.MATERIAL_ITEMS) == 7
    assert module.constants.MATERIAL_ITEMS[-1][0] == "TITANIUM_HEAT"
    for identifier in ("SMOOTH_BEAD", "STACKED_DIMES"):
        icon = installed.parent / "icons" / (identifier + ".png")
        assert icon.is_file(), icon
        image = bpy.data.images.load(str(icon), check_existing=False)
        assert min(image.size) >= 256, (identifier, tuple(image.size))
        bpy.data.images.remove(image)

    curve = bpy.data.curves.new("Installed ZIP path", "CURVE")
    curve.dimensions = "3D"
    spline = curve.splines.new("POLY")
    spline.points.add(1)
    spline.points[0].co = (0, 0, 0, 1)
    spline.points[1].co = (0.6, 0, 0, 1)
    source = bpy.data.objects.new("Installed ZIP path", curve)
    bpy.context.scene.collection.objects.link(source)
    for obj in bpy.context.selected_objects:
        obj.select_set(False)
    source.select_set(True)
    bpy.context.view_layer.objects.active = source
    bpy.context.view_layer.update()
    props = bpy.context.scene.pws_props
    props.source_mode = "CURVE"
    props.resolution = "DRAFT"
    props.live_update = False
    for identifier, finish in (("TIG", "STAINLESS_STEEL"), ("SMOOTH_BEAD", "POLISHED_STEEL"), ("STACKED_DIMES", "POLISHED_STEEL"), ("STACKED_DIMES", "TITANIUM_HEAT")):
        for obj in bpy.context.selected_objects:
            obj.select_set(False)
        source.select_set(True)
        bpy.context.view_layer.objects.active = source
        props.weld_style = identifier
        props.material_preset = finish
        assert bpy.ops.pws.generate_weld() == {"FINISHED"}
        weld = bpy.context.active_object
        assert weld.get("pws_is_weld") and len(weld.data.vertices) > 20
        assert module.runtime.read_settings(weld)["weld_style"] == identifier
        assert module.runtime.read_settings(weld)["material_preset"] == finish
        if finish == "TITANIUM_HEAT":
            assert hasattr(props, "titanium_band_width") and hasattr(props, "titanium_variation")
            assert weld.data.materials[0]["pws_material_preset"] == "TITANIUM_HEAT"

    for operator in ("edit_path", "preset_save", "preset_load", "batch_edit", "prepare_bake_target", "bake_game_asset"):
        assert getattr(bpy.ops.pws, operator).get_rna_type()
    for field in ("density_mode", "ripple_distance", "stitch_enabled", "heat_zone_enabled", "preview_enabled", "preset_choice", "bake_target"):
        assert hasattr(props, field), field
    if extension:
        assert "files" in manifest.get("permissions", {})
    with module.runtime.suspend_updates():
        props.density_mode = "DISTANCE"
        props.ripple_distance = .03
        props.stitch_enabled = True
        props.stitch_length = .10
        props.stitch_gap = .04
        props.preset_name = "Installed package test"
    assert bpy.ops.pws.update_weld() == {"FINISHED"}
    assert module.runtime.read_settings(weld)["stitch_enabled"]
    assert bpy.ops.pws.preset_save() == {"FINISHED"}
    with module.runtime.suspend_updates():
        props.width *= 1.2
    assert bpy.ops.pws.preset_load() == {"FINISHED"}
    assert module.runtime.read_settings(weld)["density_mode"] == "DISTANCE"
    preview = importlib.import_module(module_name + ".adaptive_preview")
    values = module.runtime.read_settings(weld)
    values["width"] *= 1.1
    preview.update(weld, values, bpy.context.scene, force=True)
    assert preview.is_preview(weld)
    module.runtime._finalize_before_output()
    assert not preview.is_preview(weld) and not weld.get("pws_preview")

    addon_utils.disable(module_name, default_set=True)
    assert not hasattr(bpy.types.Scene, "pws_props")
    if extension:
        assert bpy.ops.extensions.package_uninstall(repo_directory=repo.directory, pkg_id=MODULE) == {"FINISHED"}
        bpy.context.preferences.extensions.repos.remove(repo)
    else:
        # Blender's built-in legacy removal operator redraws context.area
        # unconditionally, even in background mode. Supply a real area from
        # its startup screen; this is not a simulated user-interface test.
        window = bpy.context.window_manager.windows[0]
        area = window.screen.areas[0]
        if hasattr(bpy.context, "temp_override"):
            with bpy.context.temp_override(window=window, area=area):
                removed = bpy.ops.preferences.addon_remove(module=MODULE)
        else:
            removed = bpy.ops.preferences.addon_remove(
                {"window": window, "screen": window.screen, "area": area},
                module=MODULE,
            )
        assert removed == {"FINISHED"}
    assert not installed.exists()
    record = {
        "blender": bpy.app.version_string,
        "blender_build": bpy.app.build_hash.decode("ascii"),
        "platform": sys.platform,
        "machine": platform.machine(),
        "python": sys.version,
        "archive": archive.name,
        "installed_module": str(installed),
        "package_type": "extension" if extension else "legacy",
        "tests": ["native_zip_install", "enable", "metadata_and_new_thumbnails", "generate_legacy_styles_and_titanium", "new_feature_registration", "saved_preset_roundtrip", "physical_stitch_and_preview_finalize", "disable", "remove"],
        "status": "passed",
    }
    kind = "extension_" if extension else "legacy_"
    output = ROOT / "logs" / ("matrix_install_" + kind + bpy.app.version_string.replace(" ", "_") + ".json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(record, indent=2), encoding="utf8")
    print("ZIP_INSTALL_RESULT", kind, bpy.app.version_string, "9 checks passed", flush=True)


if __name__ == "__main__":
    main()
