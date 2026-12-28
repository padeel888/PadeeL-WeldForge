"""Native Blender checks for the two image-inspired continuous weld skins.

Run with Blender's --background --factory-startup --python-exit-code 1.
Optional: -- --legacy /path/to/v1.0.1/padeel_weldforge/geometry.py
The optional comparison checks exact vertices, topology, UVs and smoothing
for all eight earlier styles.  This is not a claim of exact photo matching.
"""

import argparse
import importlib.util
import json
import math
import sys
from pathlib import Path
from types import SimpleNamespace

import bpy
import bmesh
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from padeel_weldforge import geometry
from padeel_weldforge.constants import STYLE_DEFAULTS
from padeel_weldforge.pathing import WeldPath


def settings(style, **changes):
    values = dict(
        weld_style=style, width=0.06, thickness=0.018, pattern_count=8,
        spacing=1.0, randomness=0.15, seed=42, radial_segments=16,
        resolution="DRAFT", bead_profile=0.75 if style == "STACKED_DIMES" else 0.30,
        normal_mode="SURFACE", normal_offset=0.0, roll=0.0, flip_normal=False,
        taper_start=0.04, taper_end=0.04, use_smooth=True,
    )
    values.update(changes)
    return SimpleNamespace(**values)


def straight():
    return WeldPath([Vector((0, 0, 0)), Vector((1, 0, 0))], [Vector((0, 0, 1))] * 2)


def circle():
    points = [Vector((0, math.cos(math.tau * i / 256), math.sin(math.tau * i / 256))) for i in range(256)]
    return WeldPath(points, [p.normalized() for p in points], True)


def signature(mesh):
    return (
        tuple(tuple(v.co) for v in mesh.vertices),
        tuple(tuple(p.vertices) for p in mesh.polygons),
        tuple((layer.name, tuple(tuple(loop.uv) for loop in layer.data)) for layer in mesh.uv_layers),
        tuple(p.use_smooth for p in mesh.polygons),
    )


def check_mesh(mesh, label):
    assert 0 < len(mesh.vertices) <= 180000, (label, "vertex budget", len(mesh.vertices))
    assert all(math.isfinite(c) for v in mesh.vertices for c in v.co), (label, "non-finite coordinate")
    assert {uv.name for uv in mesh.uv_layers} == {"UVMap", "PWS_Heat"}, (label, "UV names")
    assert all(-1.0e-6 <= c <= 1.000001 for uv in mesh.uv_layers for loop in uv.data for c in loop.uv), (label, "UV range")
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        bm.verts.ensure_lookup_table()
        assert all(e.is_manifold for e in bm.edges), (label, "open or non-manifold edge")
        assert all(f.calc_area() > 1.0e-14 for f in bm.faces), (label, "degenerate face")
        # Blender 2.82's BMesh uses the opposite sign convention.  Evaluate
        # the actual triangles with one formula on every supported version.
        mesh.calc_loop_triangles()
        volume = sum(
            mesh.vertices[t.vertices[0]].co.dot(
                mesh.vertices[t.vertices[1]].co.cross(mesh.vertices[t.vertices[2]].co)
            ) / 6.0
            for t in mesh.loop_triangles
        )
        assert volume > 0, (label, "inward or zero-volume skin")
        visited = {bm.verts[0]}
        pending = [bm.verts[0]]
        while pending:
            vertex = pending.pop()
            for edge in vertex.link_edges:
                other = edge.other_vert(vertex)
                if other not in visited:
                    visited.add(other)
                    pending.append(other)
        assert len(visited) == len(bm.verts), (label, "disconnected skin")
    finally:
        bm.free()
    assert not mesh.validate(verbose=False), (label, "Blender needed to repair the mesh")


def coordinates(path, props):
    mesh = geometry.generate_weld_mesh(path, props)
    result = [v.co.copy() for v in mesh.vertices]
    bpy.data.meshes.remove(mesh)
    return result


def controls(style):
    path = straight()
    base = coordinates(path, settings(style, randomness=0.0))
    wider = coordinates(path, settings(style, randomness=0.0, width=0.12))
    taller = coordinates(path, settings(style, randomness=0.0, thickness=0.036))
    offset = coordinates(path, settings(style, randomness=0.0, normal_offset=0.03))
    flipped = coordinates(path, settings(style, randomness=0.0, flip_normal=True))
    rolled = coordinates(path, settings(style, randomness=0.0, roll=math.pi / 2))
    for a, wide, tall, shifted, flip, roll in zip(base, wider, taller, offset, flipped, rolled):
        assert abs(wide.y - a.y * 2) < 2e-7 and abs(wide.z - a.z) < 2e-7, (style, "width")
        assert abs(tall.z - a.z * 2) < 2e-7 and abs(tall.y - a.y) < 2e-7, (style, "height")
        assert (shifted - a - Vector((0, 0, 0.03))).length < 2e-7, (style, "offset")
        assert abs(flip.y + a.y) < 2e-7 and abs(flip.z + a.z) < 2e-7, (style, "flip")
        assert abs(roll.y + a.z) < 2e-7 and abs(roll.z - a.y) < 2e-7, (style, "roll")
    untapered = coordinates(path, settings(style, randomness=0.0, taper_start=0.0, taper_end=0.0))
    radial, _length = geometry._reference_quality(settings(style), 8, style, 2, False)
    assert max(abs(v.y) for v in base[:radial]) < max(abs(v.y) for v in untapered[:radial]), (style, "start taper")
    assert len(coordinates(path, settings(style, spacing=0.5))) > len(base), (style, "spacing")
    assert len(coordinates(path, settings(style, pattern_count=16))) > len(base), (style, "count")
    random_a = coordinates(path, settings(style, seed=8, randomness=0.5))
    random_b = coordinates(path, settings(style, seed=8, randomness=0.5))
    random_c = coordinates(path, settings(style, seed=9, randomness=0.5))
    assert random_a == random_b and random_a != random_c, (style, "seeded variation")
    assert coordinates(path, settings(style, bead_profile=0.0)) != coordinates(path, settings(style, bead_profile=1.0)), (style, "profile")


def reference_cases():
    results = []
    for style in ("SMOOTH_BEAD", "STACKED_DIMES"):
        for path, suffix in ((straight(), "open"), (circle(), "closed")):
            props = settings(style)
            mesh = geometry.generate_weld_mesh(path, props)
            check_mesh(mesh, style + " " + suffix)
            if path.closed:
                radial, longitudinal = geometry._reference_quality(props, 8, style, len(path.points), True)
                # The wrap uses the same single vertex ring as the start; UVs
                # independently end at 1.0 instead of stretching across 0.0.
                assert len(mesh.vertices) == radial * longitudinal
                seams = [p for p in mesh.polygons if any(v < radial for v in p.vertices) and any(v >= radial * (longitudinal - 1) for v in p.vertices)]
                assert len(seams) == radial, (style, "missing wrap faces")
                for face in seams:
                    values = [mesh.uv_layers["UVMap"].data[i].uv.x for i in face.loop_indices]
                    assert min(values) > 0.90 and max(values) == 1.0, (style, "wrap UV")
            results.append({"style": style, "case": suffix, "vertices": len(mesh.vertices), "faces": len(mesh.polygons)})
            bpy.data.meshes.remove(mesh)
        controls(style)
        defaults = dict(STYLE_DEFAULTS[style])
        defaults["resolution"] = "BALANCED"
        for path, suffix in ((straight(), "open"), (circle(), "closed")):
            mesh = geometry.generate_weld_mesh(path, settings(style, **defaults))
            check_mesh(mesh, style + " reference preset " + suffix)
            results.append({"style": style, "case": "reference preset " + suffix,
                            "quality": "BALANCED", "pattern_count": defaults["pattern_count"],
                            "vertices": len(mesh.vertices), "faces": len(mesh.polygons)})
            bpy.data.meshes.remove(mesh)
        mesh = geometry.generate_weld_mesh(circle(), settings(style, resolution="HIGH", radial_segments=48, pattern_count=400, spacing=0.10, randomness=1.0))
        check_mesh(mesh, style + " budget stress")
        results.append({"style": style, "case": "budget stress", "vertices": len(mesh.vertices), "faces": len(mesh.polygons)})
        bpy.data.meshes.remove(mesh)
    for phase in (-2.7, -1.0, -0.03, 0.0, 0.14, 0.50, 0.80, 0.999):
        assert abs(geometry._dime_ridge(phase) - geometry._dime_ridge(phase + 3.0)) < 1e-12
    assert abs(geometry._dime_ridge(0.14) - geometry._dime_ridge(0.86)) > 0.35
    return results


def legacy_comparison(filename):
    spec = importlib.util.spec_from_file_location("weldforge_geometry_v101", filename)
    baseline = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(baseline)
    results = []
    for style in ("MIG", "TIG", "STICK", "SPOT", "SEAM", "ROPE", "ZIGZAG", "BEAD"):
        for path, suffix in ((straight(), "open"), (circle(), "closed")):
            props = settings(style, randomness=0.37, bead_profile=0.62, pattern_count=9, roll=0.17, normal_offset=0.002)
            old_mesh = baseline.generate_weld_mesh(path, props)
            new_mesh = geometry.generate_weld_mesh(path, props)
            assert signature(old_mesh) == signature(new_mesh), (style, suffix, "legacy geometry changed")
            bpy.data.meshes.remove(old_mesh)
            bpy.data.meshes.remove(new_mesh)
            results.append(style + ":" + suffix)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--legacy")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    output = {"blender": bpy.app.version_string, "new_geometry": reference_cases()}
    output["legacy_exact"] = legacy_comparison(args.legacy) if args.legacy else "not requested"
    output["default_presets_balanced"] = [case for case in output["new_geometry"] if case["case"].startswith("reference preset")]
    output["controls"] = ["SMOOTH_BEAD", "STACKED_DIMES"]
    output["periodic_profile"] = True
    output["counts"] = {"mesh_cases": len(output["new_geometry"]), "controls_groups": 2,
                        "periodic_profile_groups": 1,
                        "legacy_exact_cases": len(output["legacy_exact"]) if args.legacy else 0}
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n", encoding="utf8")
    print("REFERENCE_GEOMETRY_PASS " + json.dumps(output, sort_keys=True))
