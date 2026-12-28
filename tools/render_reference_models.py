# SPDX-License-Identifier: GPL-3.0-or-later
"""Build editable reference studies and render the two new WeldForge styles.

Run in Blender, for example::

    blender -b --factory-startup --threads 4 --python-exit-code 1 \
      --python tools/render_reference_models.py -- --samples 128

All welds are made through ``runtime.create_weld`` with stored settings and
editable curve sources. The screenshots are visual references, not source
meshes; these scenes are original reconstructions rather than exact copies.
No reference image is modified or embedded in the generated project.
"""

import argparse
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Quaternion, Vector


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import padeel_weldforge as addon
from padeel_weldforge import runtime
from padeel_weldforge.constants import MATERIAL_PRESETS, SETTING_KEYS, STYLE_DEFAULTS
from padeel_weldforge.pathing import WeldPath


STYLES = ("SMOOTH_BEAD", "STACKED_DIMES")
LABELS = {"SMOOTH_BEAD": "Smooth Bead", "STACKED_DIMES": "Stacked Dimes"}
RECORDS = []


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=128)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "preview")
    parser.add_argument("--views", default="smooth,stacked,comparison,clay,icons")
    parser.add_argument("--save-only", action="store_true")
    parser.add_argument("--no-save", action="store_true")
    parser.add_argument("--dimes-count", type=int, default=0,
                        help="Optional presentation density; zero uses the preset.")
    parser.add_argument("--size-percent", type=int, default=100)
    return parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])


ARGS = arguments()
ARGS.output_dir.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
addon.register()


def new_collection(scene, name):
    collection = bpy.data.collections.new(name)
    scene.collection.children.link(collection)
    return collection


def move_to(obj, collection):
    for owner in list(obj.users_collection):
        owner.objects.unlink(obj)
    collection.objects.link(obj)


def set_scene(scene):
    bpy.context.window.scene = scene
    return scene


def new_scene(name, resolution, exposure=0.0, world_strength=0.18):
    scene = bpy.data.scenes.new(name)
    set_scene(scene)
    scene.unit_settings.system = "METRIC"
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = ARGS.samples
    if hasattr(scene.cycles, "use_denoising"):
        scene.cycles.use_denoising = True
    elif hasattr(scene.view_layers[0].cycles, "use_denoising"):
        scene.view_layers[0].cycles.use_denoising = True
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 4
    scene.render.resolution_x, scene.render.resolution_y = resolution
    scene.render.resolution_percentage = ARGS.size_percent
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Filmic"
    try:
        scene.view_settings.look = "Medium High Contrast"
    except TypeError:
        # Blender 2.82 includes the view-transform prefix in the enum labels.
        scene.view_settings.look = "Filmic - Medium High Contrast"
    scene.view_settings.exposure = exposure
    scene.world = bpy.data.worlds.new(name + " | neutral world")
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes.get("Background")
    background.inputs["Color"].default_value = (0.22, 0.22, 0.22, 1)
    background.inputs["Strength"].default_value = world_strength
    scene["reference_note"] = "Original geometry reconstructed from two screenshots; dimensions and hidden surfaces are inferred."
    return scene


def material(name, color, metallic=0.0, roughness=0.5, emission=False):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = tuple(color) + (1,)
    mat.use_nodes = True
    tree = mat.node_tree
    bsdf = tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = mat.diffuse_color
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emission:
        tree.nodes.remove(bsdf)
        shader = tree.nodes.new("ShaderNodeEmission")
        shader.inputs["Color"].default_value = mat.diffuse_color
        shader.inputs["Strength"].default_value = 1
        tree.links.new(shader.outputs["Emission"], tree.nodes.get("Material Output").inputs["Surface"])
    return mat


PIPE_METAL = material("Reference pipe | neutral polished steel", (0.44, 0.44, 0.44), 1.0, 0.155)
BACKGROUND = material("Backdrop | neutral graphite", (0.055, 0.055, 0.055), emission=True)
CARD_BACK = material("Card | charcoal", (0.018, 0.018, 0.018), emission=True)
TEXT_WHITE = material("Type | white", (0.74, 0.74, 0.74), emission=True)
TEXT_GRAY = material("Type | muted", (0.36, 0.36, 0.36), emission=True)
CLAY = material("Shape study | matte neutral clay", (0.39, 0.39, 0.39), 0, 0.74)


def look_at(obj, target, roll=0.0):
    orientation = (Vector(target) - obj.location).to_track_quat("-Z", "Y")
    if roll:
        orientation = orientation @ Quaternion((0, 0, 1), roll)
    obj.rotation_euler = orientation.to_euler()


def camera(scene, collection, location, target, scale, roll=0.0):
    obj = bpy.data.objects.new(scene.name + " | camera", bpy.data.cameras.new(scene.name + " | camera"))
    collection.objects.link(obj)
    obj.location = location
    look_at(obj, target, roll)
    obj.data.type = "ORTHO"
    obj.data.ortho_scale = scale
    obj.data.lens = 70
    obj.data.clip_start = 0.01
    obj.data.clip_end = 200
    scene.camera = obj
    return obj


def area(collection, name, location, target, energy, size, size_y=None):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy
    data.color = (1, 1, 1)
    data.shape = "RECTANGLE" if size_y is not None else "DISK"
    data.size = size
    if size_y is not None:
        data.size_y = size_y
    obj = bpy.data.objects.new(name, data)
    collection.objects.link(obj)
    obj.location = location
    look_at(obj, target)
    return obj


def block(collection, name, location, dimensions, mat, bevel=0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    obj = bpy.context.object
    obj.name = name
    for vertex in obj.data.vertices:
        vertex.co.x *= dimensions[0]
        vertex.co.y *= dimensions[1]
        vertex.co.z *= dimensions[2]
    obj.data.materials.append(mat)
    if bevel:
        modifier = obj.modifiers.new("Machined edges", "BEVEL")
        modifier.width, modifier.segments = bevel, 3
    move_to(obj, collection)
    return obj


def pipe(collection, name, center=(0, 0, 0), radius=1.0, length=7.0, mat=PIPE_METAL):
    bpy.ops.mesh.primitive_cylinder_add(vertices=256, radius=radius, depth=length,
                                      end_fill_type="NGON", location=center,
                                      rotation=(0, math.pi / 2, 0))
    obj = bpy.context.object
    obj.name = name
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    obj.data.materials.append(mat)
    for face in obj.data.polygons:
        face.use_smooth = len(face.vertices) == 4
    bevel = obj.modifiers.new("Pipe edge bevel", "BEVEL")
    bevel.width, bevel.segments, bevel.limit_method = 0.006 * radius, 3, "ANGLE"
    move_to(obj, collection)
    return obj


def curve_source(collection, name, points, closed):
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    spline = curve.splines.new("POLY")
    spline.points.add(len(points) - 1)
    for point, position in zip(spline.points, points):
        point.co = tuple(position) + (1,)
    spline.use_cyclic_u = closed
    obj = bpy.data.objects.new(name, curve)
    collection.objects.link(obj)
    obj.hide_render = True
    obj.display_type = "WIRE"
    return obj


def style_settings(scene, style, width, height, count=None, taper=0):
    props = scene.pws_props
    with runtime.suspend_updates():
        for key in SETTING_KEYS:
            props.property_unset(key)
        props.live_update = False
        props.auto_load = False
        props.auto_parent = True
        props.auto_adjust = False
        props.weld_style = style
        for key, value in STYLE_DEFAULTS[style].items():
            setattr(props, key, value)
        props.source_mode = "CURVE"
        props.width = width
        props.thickness = height
        props.resolution = "HIGH"
        props.radial_segments = 32
        props.seam_samples = 512
        props.subdivisions = 0
        props.use_smooth = True
        props.use_bevel = False
        props.normal_mode = "SURFACE"
        props.normal_offset = 0
        props.taper_start = taper
        props.taper_end = taper
        props.seed = 42
        props.material_preset = "POLISHED_STEEL"
        finish = MATERIAL_PRESETS["POLISHED_STEEL"]
        props.weld_color = finish["color"]
        for key in ("metallic", "roughness", "heat_tint", "bump_strength", "use_emission"):
            setattr(props, key, finish[key])
        if count is not None:
            props.pattern_count = count
        elif style == "STACKED_DIMES" and ARGS.dimes_count:
            props.pattern_count = ARGS.dimes_count
    return props


def weld(scene, collection, style, points, normals, closed, width, height, count=None, suffix=""):
    label = LABELS[style] + (" | " + suffix if suffix else "")
    source = curve_source(collection, label + " | editable path", points, closed)
    bpy.context.view_layer.update()
    props = style_settings(scene, style, width, height, count, taper=0 if closed else 0.06)
    path = WeldPath(list(points), list(normals), closed, label)
    obj = runtime.create_weld(bpy.context, path, props, [source], "CURVE")
    move_to(obj, collection)
    obj.name = label + " | editable weld"
    obj["reference_study"] = "Screenshot-inspired reconstruction; original geometry is not available."
    source.hide_set(True)
    RECORDS.append({"scene": scene.name, "object": obj.name, "style": style,
                    "width": width, "height": height,
                    "pattern_count": props.pattern_count, "spacing": props.spacing,
                    "vertices": len(obj.data.vertices), "polygons": len(obj.data.polygons),
                    "material_preset": props.material_preset,
                    "source": source.name})
    return obj, source


def ring_weld(scene, collection, style, center=(0, 0, 0), radius=1,
              width=0.06, height=0.018, count=None, suffix=""):
    center = Vector(center)
    normals = [Vector((0, math.sin(math.tau * index / 512),
                       math.cos(math.tau * index / 512))) for index in range(512)]
    points = [center + normal * radius for normal in normals]
    return weld(scene, collection, style, points, normals, True, width, height, count, suffix)


def backdrop(collection, camera_obj, target, mat, dimensions=(40, 40, 0.02)):
    # A camera-facing, uniform gray background matches a modeling viewport.
    forward = camera_obj.rotation_euler.to_quaternion() @ Vector((0, 0, -1))
    obj = block(collection, "Neutral backdrop", Vector(target) + forward * 7, dimensions, mat)
    obj.rotation_euler = camera_obj.rotation_euler
    return obj


def reference_scene(style):
    smooth = style == "SMOOTH_BEAD"
    scene = new_scene(("01" if smooth else "02") + " | " + LABELS[style] + " | reference", (700, 1050) if smooth else (420, 1050),
                      exposure=-0.3, world_strength=0.28)
    surfaces = new_collection(scene, "Surfaces | " + LABELS[style])
    editable = new_collection(scene, "Editable weld | " + LABELS[style])
    studio = new_collection(scene, "Lighting | " + LABELS[style])
    pipe(surfaces, "Neutral steel pipe | " + LABELS[style])
    obj, source = ring_weld(scene, editable, style, height=0.018 if smooth else 0.020)
    target = (-0.56, 0, 0.13) if smooth else (-0.13, 0, 0.08)
    location = Vector(target) + Vector((2.0, -10.0, 0.2))
    cam = camera(scene, studio, location, target, 2.68,
                 0 if smooth else math.radians(9))
    backdrop(studio, cam, target, BACKGROUND)
    area(studio, "Broad white strip reflection", (0.0, -4.2, 0.55), (0, 0, 0.55), 2400, 12.0, 2.8)
    scene["reference_image"] = "contoh1.webp" if smooth else "contoh2.webp"
    scene["preset_count"] = scene.pws_props.pattern_count
    scene["recommended_use"] = "Select the weld and open N > PadeeL-WeldForge to adjust dimensions, density, and finish."
    return scene


def text_object(collection, camera_obj, name, body, x, y, size, mat, depth=0):
    data = bpy.data.curves.new(name, "FONT")
    data.body = body
    data.size = size
    data.align_x = "LEFT"
    data.space_character = 1.1
    data.extrude = 0
    obj = bpy.data.objects.new(name, data)
    collection.objects.link(obj)
    rotation = camera_obj.rotation_euler.to_quaternion()
    obj.rotation_euler = camera_obj.rotation_euler
    target = Vector((0, 0, 0))
    obj.location = target + rotation @ Vector((x, y, depth))
    data.materials.append(mat)
    return obj


def comparison_scene(clay=False):
    scene = new_scene("04 | Shape comparison | clay" if clay else "03 | Style comparison | polished steel",
                      (1440, 900), exposure=-0.05 if clay else -0.3,
                      world_strength=0.26 if clay else 0.28)
    surfaces = new_collection(scene, "Comparison | surfaces" + (" | clay" if clay else ""))
    editable = new_collection(scene, "Comparison | editable welds" + (" | clay" if clay else ""))
    studio = new_collection(scene, "Comparison | studio" + (" | clay" if clay else ""))
    labels = new_collection(scene, "Comparison | typography" + (" | clay" if clay else ""))
    cam = camera(scene, studio, (2.0, -15.0, 2.2), (0, 0, 0), 6.35)
    backdrop(studio, cam, (0, 0, 0), CARD_BACK)
    for index, style in enumerate(STYLES):
        center = (-1.55 + index * 3.1, 0, -0.08)
        pipe(surfaces, LABELS[style] + " | comparison pipe", center=center,
             radius=0.75, length=2.65, mat=CLAY if clay else PIPE_METAL)
        obj, source = ring_weld(scene, editable, style, center=center, radius=0.75,
                                width=0.066, height=0.020, suffix="clay" if clay else "comparison")
        if clay:
            # The metal preset remains stored; this scene deliberately assigns
            # matte clay to reveal the mesh independently of metal reflections.
            obj.data.materials.clear()
            obj.data.materials.append(CLAY)
        x = -2.88 + index * 3.1
        text_object(labels, cam, LABELS[style] + " | label", LABELS[style], x, -1.16, 0.19, TEXT_WHITE, 2.2)
        count = STYLE_DEFAULTS[style]["pattern_count"]
        if style == "STACKED_DIMES" and ARGS.dimes_count:
            count = ARGS.dimes_count
        note = "Lobus membulat dengan transisi lembut" if index == 0 else "Susunan riak berbentuk sabit yang rapat"
        text_object(labels, cam, LABELS[style] + " | descriptor", note, x, -1.38, 0.105, TEXT_GRAY, 2.2)
    heading = "PadeeL / WeldForge"
    subheading = "DUA GAYA LAS BARU  /  STUDI BENTUK" if clay else "DUA GAYA LAS BARU  /  LOGAM POLES"
    text_object(labels, cam, "Brand", heading, -2.88, 1.54, 0.18, TEXT_WHITE, 2.2)
    text_object(labels, cam, "Study", subheading, -2.88, 1.25, 0.105, TEXT_GRAY, 2.2)
    text_object(labels, cam, "Method note", "Render geometri add-on yang dapat diedit. Rekonstruksi dari referensi gambar.",
                -2.88, -1.66, 0.085, TEXT_GRAY, 2.2)
    if clay:
        area(studio, "Clay key", (-3, -5, 5), (0, 0, 0), 520, 5.0, 4.0)
        area(studio, "Clay fill", (4, -1, 2), (0, 0, 0), 130, 5.0, 4.0)
    else:
        area(studio, "Comparison strip", (0, -4.5, 0.55), (0, 0, 0.55), 2400, 12.0, 2.8)
    return scene


def icon_scene(style):
    scene = new_scene("Icon | " + LABELS[style], (320, 320), exposure=-0.35, world_strength=0.23)
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.18, 0.22, 0.30, 1)
    surfaces = new_collection(scene, "Icon plates | " + style)
    editable = new_collection(scene, "Icon weld | " + style)
    studio = new_collection(scene, "Icon studio | " + style)
    plate_mat = material("Icon plate | " + style, (0.10, 0.12, 0.16), 0.75, 0.38)
    ground_mat = material("Icon ground | " + style, (0.022, 0.030, 0.046), 0.1, 0.60)
    block(surfaces, "Plate A", (0, 0.027, -0.01), (0.245, 0.052, 0.02), plate_mat, 0.0012)
    block(surfaces, "Plate B", (0, -0.027, -0.01), (0.245, 0.052, 0.02), plate_mat, 0.0012)
    block(studio, "Studio floor", (0, 0, -0.022), (200, 200, 0.01), ground_mat)
    points = [Vector((-0.105 + 0.21 * index / 64,
                      0.005 * math.sin(math.pi * index / 64), 0.0003)) for index in range(65)]
    normals = [Vector((0, 0, 1)) for _ in points]
    # The shorter plate demonstration uses fewer repeats at comparable pitch
    # to width ratios. These presentation settings do not alter style defaults.
    count = 5 if style == "SMOOTH_BEAD" else 14
    weld(scene, editable, style, points, normals, False, 0.024, 0.0072,
         count=count, suffix="thumbnail")
    cam = camera(scene, studio, (0.17, -0.24, 0.32), (0, 0, 0), 0.275)
    key = area(studio, "Icon key", (0.05, -0.20, 0.45), (0, 0, 0), 10, 0.38)
    key.data.color = (0.82, 0.90, 1.0)
    rim = area(studio, "Icon rim", (-0.20, 0.24, 0.28), (0, 0, 0), 7, 0.25)
    rim.data.color = (1.0, 0.86, 0.69)
    fill = area(studio, "Icon fill", (0.30, 0.20, 0.20), (0, 0, 0), 5, 0.25)
    fill.data.color = (0.80, 0.88, 1.0)
    return scene


smooth = reference_scene("SMOOTH_BEAD")
stacked = reference_scene("STACKED_DIMES")
comparison = comparison_scene(False)
clay = comparison_scene(True)
icon_smooth = icon_scene("SMOOTH_BEAD")
icon_stacked = icon_scene("STACKED_DIMES")

render_jobs = {
    "smooth": [(smooth, ARGS.output_dir / "Smooth_Bead_reference.png")],
    "stacked": [(stacked, ARGS.output_dir / "Stacked_Dimes_reference.png")],
    "comparison": [(comparison, ARGS.output_dir / "PadeeL-WeldForge_Two_New_Styles.png")],
    "clay": [(clay, ARGS.output_dir / "PadeeL-WeldForge_Shape_Study.png")],
    "icons": [(icon_smooth, ROOT / "padeel_weldforge" / "icons" / "SMOOTH_BEAD.png"),
              (icon_stacked, ROOT / "padeel_weldforge" / "icons" / "STACKED_DIMES.png")],
}

set_scene(comparison)
for scene in bpy.data.scenes:
    scene.pws_props.auto_load = True
    scene.pws_props.live_update = True
    for area_item in (bpy.context.screen.areas if bpy.context.screen else []):
        if area_item.type == "VIEW_3D":
            area_item.spaces.active.region_3d.view_perspective = "CAMERA"
for obj in bpy.context.selected_objects:
    obj.select_set(False)
target_weld = next(obj for obj in comparison.objects if obj.get("pws_style") == "SMOOTH_BEAD")
target_weld.select_set(True)
bpy.context.view_layer.objects.active = target_weld
runtime.load_settings(target_weld, comparison.pws_props)

notes = bpy.data.texts.new("START_HERE — editable reference study")
notes.write("""PadeeL-WeldForge — two new style studies
========================================

Smooth Bead: soft rounded lobes, inspired by contoh1.webp.
Stacked Dimes: closely repeated crescent ridges, inspired by contoh2.webp.

The screenshot references do not contain original dimensions, topology, or
lighting. These are original visual reconstructions, not exact mesh copies.

Install PadeeL-WeldForge 1.1.0 or newer before editing the weld parameters.
Select an object ending in 'editable weld', then open N > PadeeL-WeldForge.
Every weld retains its source curve, path normals, settings, and material.
Expand the matching Editable collection to unhide a source curve.

Scenes 01 and 02 reproduce the neutral cylinder/strip-reflection setup.
Scene 03 is the polished-metal comparison. Scene 04 uses matte clay only
as a visual geometry check; its stored Finish remains Polished Steel.
The two Icon scenes use the existing thumbnail composition and shorter
seams, so their repeat counts are scaled to the available path length.

No external HDRI, external texture, or user reference image is required.
""")

version = "%d.%d" % bpy.app.version[:2]
if not ARGS.no_save:
    bpy.context.preferences.filepaths.save_version = 0
    destination = ARGS.output_dir / ("PadeeL-WeldForge_New_Styles_Blender_" + version + ".blend")
    bpy.ops.wm.save_as_mainfile(filepath=str(destination), compress=True)
    print("SAVED_EDITABLE_DEMO", destination, flush=True)

if not ARGS.save_only:
    for name in ARGS.views.split(","):
        for scene, destination in render_jobs[name.strip()]:
            set_scene(scene)
            destination.parent.mkdir(parents=True, exist_ok=True)
            scene.render.filepath = str(destination)
            print("RENDERING", scene.name, destination, flush=True)
            bpy.ops.render.render(write_still=True)

metadata = {"blender": bpy.app.version_string, "samples": ARGS.samples,
            "reconstruction": True,
            "note": "Original geometry reconstructed from screenshots; not guaranteed identical.",
            "welds": RECORDS}
(ARGS.output_dir / ("render_metadata_" + version + ".json")).write_text(json.dumps(metadata, indent=2), encoding="utf-8")
print("REFERENCE_STUDY_COMPLETE", json.dumps({"blender": version, "welds": len(RECORDS)}), flush=True)
