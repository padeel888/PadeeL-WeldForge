# SPDX-License-Identifier: GPL-3.0-or-later
"""Control-point actions and modal transactions using actual Blender meshes.

Screen coordinates and native navigation event streams are controlled test
inputs. Surface ray casts, mesh updates, rollback and serialization are native.
"""
import json
import math
from pathlib import Path
import sys
from types import MethodType, SimpleNamespace

import bpy
from mathutils import Vector

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT)); sys.path.insert(0,str(ROOT/'tests'))
import padeel_weldforge as addon
from padeel_weldforge import edit_path, runtime, adaptive_preview
from padeel_weldforge.pathing import WeldPath, resample_path
from padeel_weldforge.surface import SurfaceCache, store_draw_reference
from test_drawing_workflow import Context, activate, plane


def event(kind,x=50,y=100,value='PRESS',**extra):
    values=dict(type=kind,value=value,mouse_x=x+50,mouse_y=y+40,alt=False,ctrl=False,shift=False)
    values.update(extra); return SimpleNamespace(**values)


def coords(path):
    return tuple(tuple(p) for p in path.points)


def start(source, points=None, normals=None):
    props=bpy.context.scene.pws_props
    points=points or [(0.5,1,0),(1.5,1,0),(2.5,1,0)]
    with runtime.suspend_updates():
        props.weld_style='TIG'; props.resolution='HIGH'; props.pattern_count=5
        props.spacing=1; props.seam_samples=32; props.width=.03; props.thickness=.01
        props.auto_adjust=False; props.live_update=True; props.auto_load=True
        props.preview_enabled=True; props.stitch_enabled=False; props.heat_zone_enabled=False
        props.density_mode='COUNT'
    world=WeldPath([Vector(p) for p in points],[Vector(n) for n in normals] if normals else [Vector((0,0,1))]*len(points),False,'Editor Test')
    obj=runtime.create_weld(bpy.context,world,props,[source],'DRAW')
    store_draw_reference(obj,world,source)
    activate(obj); runtime.load_settings(obj,props)
    context=Context()
    context.window_manager.event_timer_add=lambda *a,**k: object()
    context.window_manager.event_timer_remove=lambda *a,**k: None
    session=edit_path.PathEditSession(context,event('LEFTMOUSE'))
    def project(self,point): return Vector((point.x*100,point.y*100))
    def point_at(self,screen,anchor):
        hit=self.cache.ray_cast(Vector((screen.x/100,screen.y/100,10)),Vector((0,0,-1)),source=self.sources[0])
        return (hit.location.copy(),hit.normal.copy()) if hit else (None,None)
    session._project=MethodType(project,session)
    session.point_at=MethodType(point_at,session)
    return session,context,obj


def send(session,context,kind,x=50,y=100,value='PRESS',**extra):
    return session.handle(context,event(kind,x,y,value,**extra))


def cleanup(obj):
    if runtime.object_exists(obj): runtime.remove_weld(obj)
    assert not edit_path.is_active()
    assert not adaptive_preview.is_preview(obj)


def test_model_operations_and_guardrails(source):
    path=WeldPath([Vector((0,0,0)),Vector((1,.5,0)),Vector((2,0,0))],[Vector((0,0,1))]*3)
    model=edit_path.PathEditModel(path)
    original=coords(model.path); model.checkpoint()
    model.move(1,(1,.2,0)); assert abs(model.path.points[1].y-.2)<1e-6
    assert model.undo() and coords(model.path)==original
    index=model.insert(0,(.5,.2,0)); assert index==1 and len(model.path.points)==4
    model.delete(index); assert coords(model.path)==original
    model.append(0,(-1,0,0)); assert model.path.points[0].x==-1
    model.append(len(model.path.points)-1,(3,0,0)); assert model.path.points[-1].x==3
    model.smooth([2]); assert model.path.points[2].y < .5
    before=coords(model.path)
    try: model.move(1,model.path.points[0])
    except ValueError: pass
    else: raise AssertionError('Coincident neighboring point accepted')
    assert coords(model.path)==before
    short=edit_path.PathEditModel(WeldPath([Vector((0,0,0)),Vector((1,0,0))]))
    try: short.delete(0)
    except ValueError: pass
    else: raise AssertionError('One-point path accepted')
    try: short.toggle_closed()
    except ValueError: pass
    else: raise AssertionError('Two-point loop accepted')


def test_resnap_uses_real_surface(source):
    model=edit_path.PathEditModel(WeldPath([Vector((.5,.5,.2)),Vector((1,1,.3)),Vector((2,1,.2))],[Vector((0,0,1))]*3))
    cache=SurfaceCache([source],bpy.context.evaluated_depsgraph_get())
    model.resnap(cache,[source])
    assert all(abs(p.z)<1e-7 for p in model.path.points)
    assert all(n.z>.99 for n in model.path.normals)


def test_drag_cancel_restores_exact_mesh_and_metadata(source):
    session,context,obj=start(source)
    original=obj.data; baseline=obj['pws_path']; settings=obj['pws_settings']; source_vertices=coords(SimpleNamespace(points=[v.co for v in source.data.vertices]))
    send(session,context,'LEFTMOUSE',150,100)
    send(session,context,'MOUSEMOVE',150,150)
    send(session,context,'LEFTMOUSE',150,150,value='RELEASE')
    assert adaptive_preview.is_preview(obj)
    assert obj.data!=original and len(obj.data.vertices)<len(original.vertices)
    assert session.model.path.points[1].y>1.4
    assert send(session,context,'ESC')=={'CANCELLED'}
    assert obj.data==original and obj['pws_path']==baseline and obj['pws_settings']==settings
    assert not obj.data.use_fake_user
    assert props_flags()==(True,True)
    assert source_vertices==coords(SimpleNamespace(points=[v.co for v in source.data.vertices]))
    assert context.area.header is None and context.workspace.status is None and context.window.cursor is None
    cleanup(obj)


def props_flags():
    p=bpy.context.scene.pws_props; return p.live_update,p.auto_load


def test_insert_extend_delete_undo_confirm(source):
    session,context,obj=start(source)
    send(session,context,'LEFTMOUSE',100,110,ctrl=True)
    assert len(session.model.path.points)==4
    send(session,context,'LEFTMOUSE',250,100)
    send(session,context,'LEFTMOUSE',250,100,value='RELEASE')
    send(session,context,'LEFTMOUSE',280,125,shift=True)
    assert len(session.model.path.points)==5 and session.model.path.points[-1].x>2.7
    send(session,context,'X')
    assert len(session.model.path.points)==4
    send(session,context,'Z',ctrl=True)
    assert len(session.model.path.points)==5
    send(session,context,'S',shift=True)
    assert send(session,context,'RET')=={'FINISHED'}
    assert obj.get('pws_manual_path')
    controls=json.loads(obj['pws_edit_controls']); assert len(controls['points'])==5
    assert len(runtime.read_path(obj).points)>=5
    assert not adaptive_preview.is_preview(obj)
    reference=json.loads(obj['pws_draw_reference'])
    assert len(reference['points'])>=5
    # Reopening edits the five controls, not the dense generated surface path.
    again=edit_path.PathEditSession(context,event('LEFTMOUSE'))
    assert len(again.model.path.points)==5
    again.cancel(); cleanup(obj)


def test_edited_curve_is_reprojected_to_pipe_surface(source):
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=1, depth=2)
    pipe=bpy.context.active_object
    pipe.name='Editor Curved Source'
    points=[(math.cos(a),math.sin(a),.2) for a in (0,.25,.5)]
    normals=[(x,y,0) for x,y,z in points]
    session,context,obj=start(pipe,points,normals)
    changed=Vector((math.cos(.4),math.sin(.4),.2))
    session.model.move(1,changed,Vector((changed.x,changed.y,0)))
    straight=resample_path(session.model.path,32)
    assert min(Vector((p.x,p.y)).length for p in straight.points)<.99
    projected=session.surface_path()
    assert min(Vector((p.x,p.y)).length for p in projected.points)>.997
    session.changed=session._dirty=True
    session.confirm()
    world=runtime.transform_path(runtime.read_path(obj),obj.matrix_world)
    assert min(Vector((p.x,p.y)).length for p in world.points)>.997
    assert len(json.loads(obj['pws_edit_controls'])['points'])==3
    cleanup(obj)
    mesh=pipe.data; bpy.data.objects.remove(pipe,do_unlink=True)
    if mesh.users==0: bpy.data.meshes.remove(mesh)


def test_navigation_release_handoff_and_sidebar(source):
    session,context,obj=start(source)
    send(session,context,'LEFTMOUSE',150,100)
    send(session,context,'MOUSEMOVE',150,120)
    before=coords(session.model.path)
    assert send(session,context,'MIDDLEMOUSE',shift=True)=={'PASS_THROUGH'}
    assert send(session,context,'MOUSEMOVE',220,250,shift=True)=={'PASS_THROUGH'}
    # Native navigation swallowed release. New plain LMB must select only.
    send(session,context,'LEFTMOUSE',50,100)
    assert not session._navigating and coords(session.model.path)==before
    send(session,context,'MOUSEMOVE',60,100)
    assert session.model.path.points[0].x>.59
    assert send(session,context,'WHEELUPMOUSE')=={'PASS_THROUGH'}
    before=coords(session.model.path)
    send(session,context,'MOUSEMOVE',200,220)
    send(session,context,'LEFTMOUSE',800,200,ctrl=True)
    assert coords(session.model.path)==before
    session.cancel(); cleanup(obj)


def test_history_cancel_and_invalid_point_transaction(source):
    session,context,obj=start(source)
    original=obj.data; before=obj['pws_path']
    send(session,context,'LEFTMOUSE',50,100)
    send(session,context,'MOUSEMOVE',70,120)
    edit_path.cancel_all(context)
    assert obj.data==original and obj['pws_path']==before
    assert not edit_path.is_active() and props_flags()==(True,True)
    cleanup(obj)


bpy.ops.wm.read_factory_settings(use_empty=True)
addon.register(); checks=[]
try:
    source=plane('Editor Source')
    for test in [test_model_operations_and_guardrails,test_resnap_uses_real_surface,
                 test_drag_cancel_restores_exact_mesh_and_metadata,test_insert_extend_delete_undo_confirm,
                 test_edited_curve_is_reprojected_to_pipe_surface,test_navigation_release_handoff_and_sidebar,test_history_cancel_and_invalid_point_transaction]:
        test(source); checks.append(test.__name__); print('PASS',test.__name__,flush=True)
finally: addon.unregister()
report={'blender':bpy.app.version_string,'passed':True,'checks':checks,'input_scope':'Controlled event streams; native surface, geometry and rollback'}
(ROOT/'logs').mkdir(exist_ok=True)
(ROOT/'logs'/('edit_path_'+bpy.app.version_string.replace(' ','_')+'.json')).write_text(json.dumps(report,indent=2)+'\n')
print('EDIT_PATH_RESULT',json.dumps(report),flush=True)
