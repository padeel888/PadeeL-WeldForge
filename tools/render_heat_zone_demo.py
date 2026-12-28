# SPDX-License-Identifier: GPL-3.0-or-later
"""Render a truthful before/after heat-zone study using actual add-on geometry.

Run with Blender --background --factory-startup --threads 2
--python-exit-code 1 --python tools/render_heat_zone_demo.py
-- --samples 64 --output-dir /path/to/preview.
"""

import argparse
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import padeel_weldforge as addon
from padeel_weldforge import heat_zone, runtime
from padeel_weldforge.constants import MATERIAL_PRESETS
from padeel_weldforge.pathing import WeldPath

parser = argparse.ArgumentParser()
parser.add_argument("--samples", type=int, default=64)
parser.add_argument("--output-dir", type=Path, default=ROOT / "preview")
parser.add_argument("--save-only", action="store_true")
args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
args.output_dir.mkdir(parents=True, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
addon.register()
scene = bpy.context.scene
scene.name = "WeldForge 1.3.0 | Heat Zone surface study"
scene.unit_settings.system = "METRIC"
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = args.samples
if hasattr(scene.cycles, "use_denoising"):
    scene.cycles.use_denoising = True
scene.render.resolution_x = 1200
scene.render.resolution_y = 1000
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.render.film_transparent = False
scene.view_settings.view_transform = "Filmic"
try:
    scene.view_settings.look = "Medium High Contrast"
except TypeError:
    scene.view_settings.look = "Filmic - Medium High Contrast"
scene.view_settings.exposure = 0.0
scene.world = bpy.data.worlds.new("Heat Zone studio world")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.14, 0.17, 0.21, 1)
scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.55


def material(name, color, metal=0.0, roughness=0.5, emission=False):
    result = bpy.data.materials.new(name)
    result.use_nodes = True
    result.diffuse_color = tuple(color) + (1,)
    bsdf = result.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = result.diffuse_color
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Roughness"].default_value = roughness
    if emission:
        tree = result.node_tree
        tree.nodes.remove(bsdf)
        node = tree.nodes.new("ShaderNodeEmission")
        node.inputs["Color"].default_value = result.diffuse_color
        node.inputs["Strength"].default_value = 1.0
        tree.links.new(node.outputs[0], tree.nodes["Material Output"].inputs["Surface"])
    return result


pipe_material = material("Pipe surface | preserved polished steel", (0.58, 0.62, 0.66), 1.0, 0.19)
background = material("Backdrop", (0.012, 0.017, 0.026), emission=True)
label = material("Labels", (0.78, 0.84, 0.92), emission=True)
muted = material("Labels muted", (0.34, 0.44, 0.56), emission=True)
accent = material("Labels accent", (0.62, 0.46, 0.17), emission=True)


def pipe(center_x):
    count, radius, inner, half_length = 192, 0.115, 0.110, 0.325
    vertices = []
    for z, r in ((-half_length, radius), (half_length, radius), (-half_length, inner), (half_length, inner)):
        vertices.extend((center_x + r * math.cos(i * math.tau / count), r * math.sin(i * math.tau / count), z) for i in range(count))
    faces = []
    for i in range(count):
        j = (i + 1) % count
        faces.extend(((i, j, count + j, count + i),
                      (2 * count + j, 2 * count + i, 3 * count + i, 3 * count + j),
                      (j, i, 2 * count + i, 2 * count + j),
                      (count + i, count + j, 3 * count + j, 3 * count + i)))
    mesh = bpy.data.meshes.new("Comparison pipe")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    for polygon in mesh.polygons:
        polygon.use_smooth = polygon.index % 4 < 2
    if hasattr(mesh, "use_auto_smooth"):
        mesh.use_auto_smooth = True
        mesh.auto_smooth_angle = math.radians(30.0)
    mesh.materials.append(pipe_material)
    obj = bpy.data.objects.new("Pipe | " + ("Heat Zone" if center_x > 0 else "Weld only"), mesh)
    scene.collection.objects.link(obj)
    return obj


for center_x, enabled in ((-0.175, False), (0.175, True)):
    source = pipe(center_x)
    for ring_index, height in enumerate((-0.19, 0.0, 0.19)):
        p = scene.pws_props
        with runtime.suspend_updates():
            p.live_update = False
            p.auto_load = False
            p.auto_adjust = False
            p.weld_style = "STACKED_DIMES"
            p.width = 0.007
            p.thickness = 0.0015
            p.pattern_count = 160
            p.spacing = 1.0
            p.randomness = 0.025
            p.bead_profile = 0.75
            p.resolution = "HIGH"
            p.radial_segments = 20
            p.material_preset = "TITANIUM_HEAT"
            for key, value in MATERIAL_PRESETS["TITANIUM_HEAT"].items():
                if key != "name":
                    setattr(p, "weld_color" if key == "color" else key, value)
            p.roughness = 0.20
            p.heat_zone_enabled = enabled
            p.heat_zone_width = 0.040
            p.heat_zone_strength = 0.93
            p.heat_zone_softness = 0.45
            p.heat_zone_variation = 0.16
            p.heat_zone_palette = "TITANIUM"
        points = [Vector((center_x + 0.115 * math.cos(i * math.tau / 192), 0.115 * math.sin(i * math.tau / 192), height)) for i in range(192)]
        normals = [Vector((point.x - center_x, point.y, 0)).normalized() for point in points]
        weld = runtime.create_weld(bpy.context, WeldPath(points, normals, True, "Comparison ring"), p, [source], "DRAW")
        weld.name = ("Heat Zone" if enabled else "Weld only") + " | ring " + str(ring_index + 1)
        heat_zone.sync_heat_zone(weld, runtime.read_settings(weld))


def area(name, position, energy, size, size_y, target):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy
    data.shape = "RECTANGLE"
    data.size = size
    data.size_y = size_y
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = position
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


area("Softbox left", (-0.7, -0.7, 0.45), 48, 0.42, 1.3, (0, 0, 0))
area("Narrow rim", (0.6, 0.15, 0.35), 65, 0.12, 1.0, (0, 0, 0))
area("Front reflection", (0.05, -0.85, 0.1), 30, 0.24, 0.95, (0, 0, 0))
area("Top softbox", (0.1, -0.1, 1.1), 35, 0.6, 0.4, (0, 0, 0))

camera_data = bpy.data.cameras.new("Comparison camera")
camera = bpy.data.objects.new("Comparison camera", camera_data)
scene.collection.objects.link(camera)
camera.location = (0.0, -3.0, 0.72)
target = Vector((0, 0, 0.02))
camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
camera_data.type = "ORTHO"
camera_data.ortho_scale = 1.02
scene.camera = camera

bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 2, 0), rotation=(math.pi / 2, 0, 0))
bpy.context.object.name = "Backdrop"
bpy.context.object.data.materials.append(background)


def text(body, location, size, text_material, align="CENTER"):
    data = bpy.data.curves.new(body, "FONT")
    data.body = body
    data.align_x = align
    data.size = size
    obj = bpy.data.objects.new(body, data)
    scene.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = camera.rotation_euler
    data.materials.append(text_material)


text("PadeeL-WeldForge 1.3.0", (0, -0.13, 0.43), 0.026, label)
text("HEAT ZONE  /  SURFACE COLOR", (0, -0.13, 0.395), 0.011, accent)
text("Weld only", (-0.175, -0.13, -0.36), 0.018, muted)
text("Weld + Heat Zone", (0.175, -0.13, -0.36), 0.018, label)
scene["showcase_note"] = "Actual add-on output. Heat Zone is a source-projected feathered companion; source materials are unchanged. No reference image is embedded."

for obj in bpy.context.selected_objects:
    obj.select_set(False)
selected = next(obj for obj in bpy.data.objects if obj.get("pws_is_weld") and obj.name.startswith("Heat Zone"))
selected.select_set(True)
bpy.context.view_layer.objects.active = selected
runtime.load_settings(selected, scene.pws_props)
scene.pws_props.live_update = True
scene.pws_props.auto_load = True
bpy.context.view_layer.update()
scene.render.filepath = str(args.output_dir / "PadeeL-WeldForge_v1.3.0_Heat_Zone_Preview.png")
bpy.ops.wm.save_as_mainfile(filepath=str(args.output_dir / "PadeeL-WeldForge_v1.3.0_Heat_Zone_Demo.blend"), compress=True)
if not args.save_only:
    bpy.ops.render.render(write_still=True)
print("HEAT_ZONE_DEMO", scene.render.filepath, flush=True)
