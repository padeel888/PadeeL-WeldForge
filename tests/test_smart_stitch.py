# SPDX-License-Identifier: GPL-3.0-or-later
"""Native mesh, physical arc-length, topology and legacy-regression checks."""
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import sys
from types import SimpleNamespace

import bpy
import bmesh
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import padeel_weldforge as addon
from padeel_weldforge import geometry, runtime
from padeel_weldforge.pathing import WeldPath, path_length
from padeel_weldforge.constants import STYLE_INFO


def props(**extra):
    values = runtime.settings_from_props(bpy.context.scene.pws_props)
    values.update(pattern_count=8, spacing=1.0, resolution='DRAFT', randomness=0.0)
    values.update(extra)
    return SimpleNamespace(**values)


def line(length=0.2):
    return WeldPath([Vector((0,0,0)), Vector((length,0,0))], [Vector((0,0,1))]*2)


def circle():
    points=[Vector((.1*math.cos(i*math.tau/64),.1*math.sin(i*math.tau/64),0)) for i in range(64)]
    return WeldPath(points, [Vector((0,0,1))]*len(points), True)


def signature(mesh):
    result = ([tuple(v.co) for v in mesh.vertices], [tuple(p.vertices) for p in mesh.polygons],
              [[tuple(v.uv) for v in layer.data] for layer in mesh.uv_layers],
              [p.use_smooth for p in mesh.polygons])
    return hashlib.sha256(repr(result).encode()).hexdigest()


def manifold(mesh):
    bm=bmesh.new()
    try:
        bm.from_mesh(mesh)
        assert all(len(e.link_faces)==2 for e in bm.edges)
        assert all(f.calc_area()>1e-16 for f in bm.faces)
    finally: bm.free()


def components(mesh):
    graph={v.index:[] for v in mesh.vertices}
    for edge in mesh.edges:
        a,b=edge.vertices
        graph[a].append(b); graph[b].append(a)
    remaining=set(graph); result=[]
    while remaining:
        stack=[remaining.pop()]; part=[]
        while stack:
            v=stack.pop(); part.append(v)
            for n in graph[v]:
                if n in remaining: remaining.remove(n); stack.append(n)
        result.append(part)
    return result


def test_legacy_geometry():
    baseline=ROOT/'tests/_legacy_geometry_v120.py'
    spec=importlib.util.spec_from_file_location('weldforge_previous_geometry',baseline)
    previous=importlib.util.module_from_spec(spec); spec.loader.exec_module(previous)
    expected={}
    for style, *_ in STYLE_INFO:
        for shape,path in [('open',line()),('loop',circle())]:
            settings=props(weld_style=style,density_mode='COUNT',stitch_enabled=False)
            key=style+'_'+shape
            new=geometry.generate_weld_mesh(path,settings,metric_matrix=Matrix.Diagonal((2,3,4,1)))
            if previous:
                old=previous.generate_weld_mesh(path,settings)
                expected[key]=signature(old); bpy.data.meshes.remove(old)
            assert signature(new)==expected[key],key
            bpy.data.meshes.remove(new)


def test_physical_distance_and_scale():
    settings=props(density_mode='DISTANCE',ripple_distance=.012,density_fit_loop=True)
    assert abs(geometry.pattern_cycles(line(.2),settings)-.2/.012)<1e-5
    world=Matrix.Diagonal((3,2,.5,1))
    assert abs(geometry.pattern_cycles(line(.2),settings,world)-.6/.012)<1e-4
    bent=WeldPath([Vector((0,0,0)),Vector((.1,0,0)),Vector((.1,.1,0))])
    assert abs(geometry.metric_path_length(bent,world)-.5)<1e-6
    data=geometry._path_data(bent,world)
    points,_=geometry._sample_data(*data,[0,.2,.4,.6,.8,1])
    intervals=[(world.to_3x3()@(b-a)).length for a,b in zip(points,points[1:])]
    assert all(abs(v-.1)<1e-6 for v in intervals),intervals
    mesh=geometry.generate_weld_mesh(line(.2),settings,metric_matrix=world)
    assert abs(mesh['pws_effective_spacing']-.012)<1e-6
    manifold(mesh); bpy.data.meshes.remove(mesh)
    # Very short paths keep a fractional pattern instead of silently changing pitch.
    sparse=props(density_mode='DISTANCE',ripple_distance=20.0)
    assert abs(geometry.pattern_cycles(line(.2),sparse)-.01)<1e-7
    mesh=geometry.generate_weld_mesh(line(.2),sparse)
    assert abs(mesh['pws_effective_spacing']-20.0)<1e-5
    bpy.data.meshes.remove(mesh)
    assert geometry.pattern_cycles(circle(),sparse)==1


def test_closed_loop_spacing():
    settings=props(density_mode='DISTANCE',ripple_distance=.021,density_fit_loop=True)
    path=circle()
    cycles=geometry.pattern_cycles(path,settings)
    assert isinstance(cycles,int)
    mesh=geometry.generate_weld_mesh(path,settings)
    assert mesh['pws_segment_count']==1
    assert abs(mesh['pws_effective_spacing']-path_length(path)/cycles)<1e-6
    manifold(mesh); bpy.data.meshes.remove(mesh)


def test_stitches_have_real_gaps_caps_and_scale():
    settings=props(stitch_enabled=True,stitch_length=.03,stitch_gap=.02,stitch_offset=0,stitch_variation=0,stitch_taper=.12)
    spans=geometry.stitch_paths(line(.2),settings)
    assert len(spans)==4
    for index,span in enumerate(spans):
        assert not span.closed
        assert abs(path_length(span)-.03)<1e-6
        assert abs(span.points[0].x-index*.05)<1e-6
    mesh=geometry.generate_weld_mesh(line(.2),settings)
    parts=components(mesh)
    assert len(parts)==4
    manifold(mesh)
    bounds=sorted((min(mesh.vertices[v].co.x for v in part),max(mesh.vertices[v].co.x for v in part)) for part in parts)
    assert all(abs(bounds[i+1][0]-bounds[i][1]-.02)<1e-6 for i in range(3))
    assert len(mesh.vertices)<=180000
    bpy.data.meshes.remove(mesh)
    scaled=geometry.stitch_paths(line(.1),settings,Matrix.Diagonal((2,1,1,1)))
    assert len(scaled)==4
    assert abs(path_length(scaled[0])-.015)<1e-6


def test_scaled_discrete_stitches_keep_requested_gaps():
    matrix=Matrix.Diagonal((2,3,.5,1))
    for style in ('SPOT','BEAD'):
        settings=props(weld_style=style,stitch_enabled=True,stitch_length=.03,stitch_gap=.02,
                       density_mode='DISTANCE',ripple_distance=.01,randomness=.4,width=.02,bead_profile=1.0)
        spans=geometry.stitch_paths(line(.1),settings,matrix)
        ranges=[(p.points[0].x*2,p.points[-1].x*2) for p in spans]
        mesh=geometry.generate_weld_mesh(line(.1),settings,metric_matrix=matrix)
        for vertex in mesh.vertices:
            x=(matrix@vertex.co).x
            assert any(left-1e-7<=x<=right+1e-7 for left,right in ranges),(style,x,ranges)
        manifold(mesh); bpy.data.meshes.remove(mesh)


def test_closed_stitch_join_and_determinism():
    path=circle(); total=path_length(path)
    settings=props(stitch_enabled=True,stitch_length=.10,stitch_gap=.025,stitch_offset=.03,stitch_variation=0,stitch_taper=.12)
    spans=geometry.stitch_paths(path,settings)
    mesh=geometry.generate_weld_mesh(path,settings)
    assert len(components(mesh))==len(spans)
    assert all(not p.closed for p in spans)
    manifold(mesh); bpy.data.meshes.remove(mesh)
    varied=props(stitch_enabled=True,stitch_length=.03,stitch_gap=.02,stitch_offset=.006,stitch_variation=.3,seed=17)
    a=geometry.stitch_paths(line(.4),varied); b=geometry.stitch_paths(line(.4),varied)
    assert [[tuple(p) for p in x.points] for x in a]==[[tuple(p) for p in x.points] for x in b]
    varied.stitch_gap=0
    assert geometry.stitch_paths(path,varied)[0] is path


def test_budget_and_invalid_values():
    for settings in [props(density_mode='DISTANCE',ripple_distance=0),
                     props(density_mode='DISTANCE',ripple_distance=1e-8),
                     props(stitch_enabled=True,stitch_length=0),
                     props(stitch_enabled=True,stitch_length=.0001,stitch_gap=.0001)]:
        try: geometry.generate_weld_mesh(line(),settings)
        except ValueError: pass
        else: raise AssertionError('Invalid or excessive geometry accepted')
    for style in ['MIG','STACKED_DIMES','BEAD']:
        settings=props(weld_style=style,stitch_enabled=True,stitch_length=.03,stitch_gap=.02,density_mode='DISTANCE',ripple_distance=.003,resolution='HIGH')
        mesh=geometry.generate_weld_mesh(line(.4),settings)
        assert len(mesh.vertices)<=180000
        manifold(mesh); bpy.data.meshes.remove(mesh)


addon.register()
checks=[]
try:
    for test in [test_legacy_geometry,test_physical_distance_and_scale,test_closed_loop_spacing,
                 test_stitches_have_real_gaps_caps_and_scale,test_scaled_discrete_stitches_keep_requested_gaps,test_closed_stitch_join_and_determinism,test_budget_and_invalid_values]:
        test(); checks.append(test.__name__); print('PASS',test.__name__,flush=True)
finally: addon.unregister()
report={'blender':bpy.app.version_string,'passed':True,'checks':checks}
(ROOT/'logs').mkdir(exist_ok=True)
(ROOT/'logs'/('smart_stitch_'+bpy.app.version_string.replace(' ','_')+'.json')).write_text(json.dumps(report,indent=2)+'\n')
print('SMART_STITCH_RESULT',json.dumps(report),flush=True)
