# SPDX-License-Identifier: GPL-3.0-or-later
"""Render an editable WeldForge titanium study using the actual add-on material.

Example::

    blender -b --factory-startup --threads 4 --python-exit-code 1 \
      --python tools/render_titanium_demo.py -- --samples 128

The reference photograph is not embedded. Pipe geometry, studio lighting and
materials are self-contained; every weld is created by runtime.create_weld.
"""

import argparse
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import padeel_weldforge as addon
from padeel_weldforge import runtime
from padeel_weldforge.constants import MATERIAL_PRESETS, SETTING_KEYS, STYLE_DEFAULTS
from padeel_weldforge.pathing import WeldPath


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=128)
    parser.add_argument("--size-percent", type=int, default=100)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "preview")
    parser.add_argument("--views", default="hero,detail")
    parser.add_argument("--save-only", action="store_true")
    parser.add_argument("--no-save", action="store_true")
    return parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])


ARGS = arguments()
ARGS.output_dir.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
addon.register()
assert "TITANIUM_HEAT" in MATERIAL_PRESETS, "Install the titanium material implementation before rendering."

scene = bpy.context.scene
scene.name = "Titanium Heat Tint | editable exhaust study"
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
scene.render.resolution_x, scene.render.resolution_y = 1400, 1080
scene.render.resolution_percentage = ARGS.size_percent
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.render.film_transparent = False
scene.view_settings.view_transform = "Filmic"
try:
    scene.view_settings.look = "Medium High Contrast"
except TypeError:
    scene.view_settings.look = "Filmic - Medium High Contrast"
scene.view_settings.exposure = -0.10
scene.world = bpy.data.worlds.new("Titanium studio | neutral environment")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.18, 0.18, 0.18, 1)
scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.45
scene["reference_note"] = "Material appearance study from a supplied photograph, not a measurement or reconstruction of its original mesh."


def collection(name):
    item = bpy.data.collections.new(name)
    scene.collection.children.link(item)
    return item


SURFACES = collection("01 | Pipe surface")
WELDS = collection("02 | Editable titanium welds")
SOURCES = collection("03 | Editable source curves")
STUDIO = collection("04 | Studio and cameras")
LABELS = collection("05 | Showcase labels")


def move_to(obj, target):
    for old in list(obj.users_collection):
        old.objects.unlink(obj)
    target.objects.link(obj)


def simple_material(name, color, metallic=0.0, roughness=0.5, emission=False):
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
        glow = tree.nodes.new("ShaderNodeEmission")
        glow.inputs["Color"].default_value = mat.diffuse_color
        glow.inputs["Strength"].default_value = 1
        tree.links.new(glow.outputs["Emission"], tree.nodes.get("Material Output").inputs["Surface"])
    return mat


PIPE_MAT = simple_material("Pipe | polished neutral metal", (0.60, 0.63, 0.66), 1.0, 0.17)
BACKGROUND = simple_material("Backdrop | charcoal", (0.019, 0.024, 0.031), emission=True)
TEXT = simple_material("Label | warm white", (0.82, 0.84, 0.87), emission=True)
MUTED = simple_material("Label | muted blue gray", (0.36, 0.43, 0.51), emission=True)
GOLD = simple_material("Label | subdued titanium gold", (0.66, 0.47, 0.22), emission=True)


def look_at(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def camera(name, location, target, scale):
    obj = bpy.data.objects.new(name, bpy.data.cameras.new(name))
    STUDIO.objects.link(obj)
    obj.location = location
    look_at(obj, target)
    obj.data.type = "ORTHO"
    obj.data.ortho_scale = scale
    obj.data.lens = 70
    obj.data.clip_start, obj.data.clip_end = 0.01, 100
    return obj


def area(name, location, target, energy, width, height):
    light = bpy.data.lights.new(name, "AREA")
    light.energy = energy
    light.color = (1.0, 1.0, 1.0)
    light.shape = "RECTANGLE"
    light.size, light.size_y = width, height
    obj = bpy.data.objects.new(name, light)
    STUDIO.objects.link(obj)
    obj.location = location
    look_at(obj, target)
    return obj


RADIUS = 0.58
BEND_RADIUS = 1.85
BEND_ANGLE = math.radians(67)
BASE_Z = -0.65
BASE_LENGTH = 2.05
TOP_LENGTH = 0.90
CIRCUMFERENCE_SAMPLES = 192


def center_frame(angle):
    center = Vector((BEND_RADIUS * (1 - math.cos(angle)), 0.0,
                     BASE_Z + BEND_RADIUS * math.sin(angle)))
    axis = Vector((math.sin(angle), 0.0, math.cos(angle)))
    radial = Vector((math.cos(angle), 0.0, -math.sin(angle)))
    return center, axis, radial, Vector((0, 1, 0))


def pipe_surface():
    rows = []
    for index in range(13):
        center = Vector((0, 0, BASE_Z - BASE_LENGTH + BASE_LENGTH * index / 12))
        rows.append((center, Vector((1, 0, 0)), Vector((0, 1, 0))))
    for index in range(1, 49):
        center, axis, radial, other = center_frame(BEND_ANGLE * index / 48)
        rows.append((center, radial, other))
    center, axis, radial, other = center_frame(BEND_ANGLE)
    for index in range(1, 9):
        rows.append((center + axis * TOP_LENGTH * index / 8, radial, other))
    vertices, faces, uvs = [], [], []
    row_count = len(rows)
    for radius in (RADIUS, RADIUS - 0.035):
        for center, radial, other in rows:
            for index in range(CIRCUMFERENCE_SAMPLES):
                angle = math.tau * index / CIRCUMFERENCE_SAMPLES
                vertices.append(center + radius * (radial * math.cos(angle) + other * math.sin(angle)))
    layer_size = row_count * CIRCUMFERENCE_SAMPLES
    for inner in (False, True):
        offset = layer_size if inner else 0
        for row in range(row_count - 1):
            for side in range(CIRCUMFERENCE_SAMPLES):
                following = (side + 1) % CIRCUMFERENCE_SAMPLES
                face = (offset + row * CIRCUMFERENCE_SAMPLES + side,
                        offset + row * CIRCUMFERENCE_SAMPLES + following,
                        offset + (row + 1) * CIRCUMFERENCE_SAMPLES + following,
                        offset + (row + 1) * CIRCUMFERENCE_SAMPLES + side)
                uv = ((side / CIRCUMFERENCE_SAMPLES, row / (row_count - 1)),
                      ((side + 1) / CIRCUMFERENCE_SAMPLES, row / (row_count - 1)),
                      ((side + 1) / CIRCUMFERENCE_SAMPLES, (row + 1) / (row_count - 1)),
                      (side / CIRCUMFERENCE_SAMPLES, (row + 1) / (row_count - 1)))
                faces.append(tuple(reversed(face)) if inner else face)
                uvs.append(tuple(reversed(uv)) if inner else uv)
    for row in (0, row_count - 1):
        for side in range(CIRCUMFERENCE_SAMPLES):
            following = (side + 1) % CIRCUMFERENCE_SAMPLES
            outer_a, outer_b = row * CIRCUMFERENCE_SAMPLES + side, row * CIRCUMFERENCE_SAMPLES + following
            face = (outer_a, outer_b, outer_b + layer_size, outer_a + layer_size)
            faces.append(tuple(reversed(face)) if row == 0 else face)
            uvs.append(((0, 0), (1, 0), (1, 1), (0, 1)))
    mesh = bpy.data.meshes.new("Exhaust pipe | hollow swept mesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    uv = mesh.uv_layers.new(name="PipeUV")
    for polygon, corners in zip(mesh.polygons, uvs):
        polygon.use_smooth = polygon.index < 2 * (row_count - 1) * CIRCUMFERENCE_SAMPLES
        for loop, coordinate in zip(polygon.loop_indices, corners):
            uv.data[loop].uv = coordinate
    obj = bpy.data.objects.new("Exhaust pipe | reference surface", mesh)
    SURFACES.objects.link(obj)
    obj.data.materials.append(PIPE_MAT)
    return obj


PIPE = pipe_surface()
RECORDS = []
WELD_OBJECTS = []


def curve_source(name, points):
    data = bpy.data.curves.new(name, "CURVE")
    data.dimensions = "3D"
    spline = data.splines.new("POLY")
    spline.points.add(len(points) - 1)
    for point, co in zip(spline.points, points):
        point.co = tuple(co) + (1,)
    spline.use_cyclic_u = True
    obj = bpy.data.objects.new(name, data)
    SOURCES.objects.link(obj)
    obj.hide_render = True
    obj.hide_set(True)
    return obj


def titanium_settings():
    props = scene.pws_props
    with runtime.suspend_updates():
        for key in SETTING_KEYS:
            props.property_unset(key)
        props.live_update = False
        props.auto_load = False
        props.auto_adjust = False
        props.auto_parent = True
        props.source_mode = "CURVE"
        props.weld_style = "STACKED_DIMES"
        for key, value in STYLE_DEFAULTS["STACKED_DIMES"].items():
            setattr(props, key, value)
        props.width = 0.090
        props.thickness = 0.015
        props.resolution = "BALANCED"
        props.radial_segments = 24
        props.seam_samples = 384
        props.subdivisions = 0
        props.use_bevel = False
        props.normal_mode = "SURFACE"
        props.taper_start, props.taper_end = 0, 0
        props.material_preset = "TITANIUM_HEAT"
        for key, value in MATERIAL_PRESETS["TITANIUM_HEAT"].items():
            if key != "name":
                setattr(props, "weld_color" if key == "color" else key, value)
    return props


for index, degrees in enumerate((3, 23, 43, 63)):
    center, axis, radial, other = center_frame(math.radians(degrees))
    normals = [radial * math.cos(math.tau * i / 384) + other * math.sin(math.tau * i / 384) for i in range(384)]
    points = [center + normal * (RADIUS + 0.0005) for normal in normals]
    guide = curve_source("Titanium ring %02d | editable path" % (index + 1), points)
    bpy.context.view_layer.update()
    props = titanium_settings()
    path = WeldPath(points, normals, True, "Titanium ring %02d" % (index + 1))
    obj = runtime.create_weld(bpy.context, path, props, [guide, PIPE], "CURVE")
    obj.name = "Titanium ring %02d | editable weld" % (index + 1)
    move_to(obj, WELDS)
    WELD_OBJECTS.append(obj)
    RECORDS.append({"object": obj.name, "style": props.weld_style, "material_preset": props.material_preset,
                    "width": props.width, "height": props.thickness, "pattern_count": props.pattern_count,
                    "heat_tint": props.heat_tint, "titanium_band_width": props.titanium_band_width,
                    "titanium_variation": props.titanium_variation, "vertices": len(obj.data.vertices),
                    "source_curve": guide.name, "source_pipe": PIPE.name})


HERO = camera("Camera | titanium showcase", (5.6, -12.0, 4.2), (-0.70, 0, -0.35), 7.1)
DETAIL = camera("Camera | titanium close-up", (3.0, -7.0, 2.6), (0.22, 0, 0.15), 1.85)
scene.camera = HERO


def camera_card(camera_obj, target):
    bpy.ops.mesh.primitive_plane_add(size=40)
    obj = bpy.context.object
    obj.name = "Neutral background card"
    move_to(obj, STUDIO)
    forward = camera_obj.rotation_euler.to_quaternion() @ Vector((0, 0, -1))
    obj.location = Vector(target) + forward * 9
    obj.rotation_euler = camera_obj.rotation_euler
    obj.data.materials.append(BACKGROUND)
    return obj


camera_card(HERO, (-0.70, 0, -0.35))
area("White strip | left", (-3.6, -4.0, 2.4), (0.4, 0, 0), 800, 1.6, 7.0)
area("White strip | right", (4.4, -2.0, 2.7), (0.5, 0, 0.3), 700, 1.1, 6.5)
area("Soft top light", (1.0, 0.5, 6.5), (0.3, 0, 0), 500, 4.0, 3.0)
area("Soft front fill", (-3.0, -6.0, -0.5), (0.3, 0, -0.5), 200, 4.0, 5.0)


def label(name, body, x, y, size, material):
    data = bpy.data.curves.new(name, "FONT")
    data.body = body
    data.size = size
    data.space_character = 1.05
    data.align_x = "LEFT"
    obj = bpy.data.objects.new(name, data)
    LABELS.objects.link(obj)
    rotation = HERO.rotation_euler.to_quaternion()
    obj.rotation_euler = HERO.rotation_euler
    obj.location = Vector((-0.70, 0, -0.35)) + rotation @ Vector((x, y, 4))
    data.materials.append(material)
    return obj


label("Brand", "PadeeL / WeldForge", -3.12, 2.25, 0.18, TEXT)
label("Version", "v1.2.0  /  MATERIAL BARU", -3.12, 1.95, 0.10, MUTED)
label("Heading", "TITANIUM\nHEAT TINT", -3.12, 0.95, 0.30, TEXT)
label("Palette", "EMAS  /  UNGU  /  BIRU", -3.12, 0.30, 0.095, GOLD)
label("Description", "Warna bekas panas pada las.\nMaterial prosedural yang bisa diatur.", -3.12, -0.15, 0.105, MUTED)
label("Method", "Dirender dari mesh dan material\nPadeeL-WeldForge di Blender.", -3.12, -1.98, 0.09, MUTED)

for obj in bpy.context.selected_objects:
    obj.select_set(False)
WELD_OBJECTS[1].select_set(True)
bpy.context.view_layer.objects.active = WELD_OBJECTS[1]
runtime.load_settings(WELD_OBJECTS[1], scene.pws_props)
scene.pws_props.auto_load = True
scene.pws_props.live_update = True
for screen in bpy.data.screens:
    for area_item in screen.areas:
        if area_item.type == "VIEW_3D":
            space = area_item.spaces.active
            space.region_3d.view_perspective = "CAMERA"
            space.shading.type = "MATERIAL"
            if hasattr(space.shading, "use_scene_lights"):
                space.shading.use_scene_lights = True
            if hasattr(space.shading, "use_scene_world"):
                space.shading.use_scene_world = True

notes = bpy.data.texts.new("MULAI DI SINI | Titanium Heat Tint")
notes.write("""PadeeL-WeldForge 1.2.0 — studi material titanium
================================================

Pasang PadeeL-WeldForge 1.2.0 sebelum mengedit parameter.
Pilih salah satu objek 'editable weld', lalu buka N > PadeeL-WeldForge.
Finish yang dipakai adalah Titanium Heat Tint dari add-on.

Keempat las memiliki Curve sumber, normal jalur, dan pengaturan tersimpan.
Width, Height, Ripples, Heat Tint, Titanium Band Width, serta Titanium
Variation dapat diubah tanpa menyusun material dari awal.

Camera showcase dan Camera close-up tersimpan dalam scene yang sama.
Collection label dapat disembunyikan untuk render tanpa tulisan.
Tidak ada foto referensi, HDRI, atau texture eksternal yang disertakan.

Scene adalah studi tampilan material dari foto. Bentuk pipa dan setting
pencahayaan dibuat untuk demo; bukan hasil pengukuran pipa asli.
""")

version = "%d.%d" % bpy.app.version[:2]
if not ARGS.no_save:
    bpy.context.preferences.filepaths.save_version = 0
    destination = ARGS.output_dir / ("PadeeL-WeldForge_Titanium_Blender_" + version + ".blend")
    bpy.ops.wm.save_as_mainfile(filepath=str(destination), compress=True)
    print("TITANIUM_DEMO_SAVED", destination, flush=True)

jobs = {"hero": (HERO, (1400, 1080), "PadeeL-WeldForge_Titanium_Preview.png", False),
        "detail": (DETAIL, (1100, 1100), "PadeeL-WeldForge_Titanium_Detail.png", True)}
if not ARGS.save_only:
    for name in ARGS.views.split(","):
        camera_obj, size, filename, hide_labels = jobs[name.strip()]
        scene.camera = camera_obj
        scene.render.resolution_x, scene.render.resolution_y = size
        LABELS.hide_render = hide_labels
        scene.render.filepath = str(ARGS.output_dir / filename)
        bpy.ops.render.render(write_still=True)
        print("TITANIUM_RENDER_SAVED", filename, flush=True)
    LABELS.hide_render = False
    scene.camera = HERO

metadata = {"blender": bpy.app.version_string, "samples": ARGS.samples,
            "renderer": "Cycles CPU", "size_percent": ARGS.size_percent,
            "external_images_used": False, "welds": RECORDS}
(ARGS.output_dir / ("titanium_render_metadata_" + version + ".json")).write_text(json.dumps(metadata, indent=2), encoding="utf-8")
print("TITANIUM_STUDY_COMPLETE", len(RECORDS), flush=True)
