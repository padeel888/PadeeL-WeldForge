# SPDX-License-Identifier: GPL-3.0-or-later
"""Native combined-feature integration, full sidebar contracts and failure rollback."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace

import bpy
from mathutils import Vector

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT)); sys.path.insert(0,str(ROOT/'tests'))
import padeel_weldforge as addon
from padeel_weldforge import runtime, ui, edit_path, heat_zone, adaptive_preview, user_presets, batch_edit, game_bake
from padeel_weldforge.pathing import WeldPath
from padeel_weldforge.surface import store_draw_reference
from test_cross_version import activate, plane
from test_drawing_workflow import Context
def event(kind):
    return SimpleNamespace(type=kind,value='PRESS',mouse_x=150,mouse_y=140,alt=False,ctrl=False,shift=False)


class OperatorProperties:
    def __init__(self,rna): object.__setattr__(self,'_rna',rna)
    def __setattr__(self,key,value):
        assert key in self._rna.properties, 'Unknown operator property '+key
        object.__setattr__(self,key,value)


class StrictLayout:
    def __init__(self,records): self.records=records
    def row(self,**kwargs): return StrictLayout(self.records)
    def column(self,**kwargs): return StrictLayout(self.records)
    def box(self,**kwargs): return StrictLayout(self.records)
    def split(self,**kwargs): return StrictLayout(self.records)
    def separator(self,**kwargs): pass
    def _icon(self,kwargs):
        icon=kwargs.get('icon','NONE')
        assert icon in bpy.types.UILayout.bl_rna.functions['label'].parameters['icon'].enum_items, icon
    def prop(self,data,name,**kwargs):
        assert name in data.bl_rna.properties,name
        getattr(data,name); self._icon(kwargs); self.records['properties'].add(name)
    def template_icon_view(self,data,name,**kwargs): self.prop(data,name)
    def label(self,**kwargs): self._icon(kwargs)
    def operator(self,identifier,**kwargs):
        self._icon(kwargs)
        namespace,name=identifier.split('.',1)
        rna=getattr(getattr(bpy.ops,namespace),name).get_rna_type()
        self.records['operators'].add(identifier)
        return OperatorProperties(rna)


def test_sidebar_contracts():
    props=bpy.context.scene.pws_props
    records={'properties':set(),'operators':set(),'panels':set()}
    context=Context()
    for mode in ['COUNT','DISTANCE']:
        for batch in ['ABSOLUTE','SCALE']:
            with runtime.suspend_updates():
                props.density_mode=mode; props.batch_mode=batch; props.stitch_enabled=True
                props.heat_zone_enabled=True; props.use_bevel=True; props.material_preset='TITANIUM_HEAT'
            for cls in ui.CLASSES:
                panel=SimpleNamespace(layout=StrictLayout(records))
                cls.draw(panel,context)
                if 'draw_header' in cls.__dict__: cls.draw_header(panel,context)
                records['panels'].add(cls.bl_idname)
    required={'pws.edit_path','pws.preset_save','pws.preset_load','pws.preset_import','pws.preset_export',
              'pws.batch_edit','pws.prepare_bake_target','pws.bake_game_asset'}
    assert required<=records['operators'],required-records['operators']
    assert len(records['panels'])==len(ui.CLASSES)
    return {key:len(values) for key,values in records.items()}


def build_combined(source,label,y):
    props=bpy.context.scene.pws_props
    with runtime.suspend_updates():
        for key in runtime.SETTING_KEYS: props.property_unset(key)
        props.weld_style='TIG'; props.material_preset='TITANIUM_HEAT'; props.width=.014; props.thickness=.004
        props.density_mode='DISTANCE'; props.ripple_distance=.01; props.resolution='HIGH'
        props.stitch_enabled=True; props.stitch_length=.06; props.stitch_gap=.025; props.stitch_variation=.10
        props.heat_zone_enabled=True; props.heat_zone_width=.05; props.heat_zone_strength=.8
        props.seam_samples=32; props.auto_adjust=False; props.preview_enabled=True
    path=WeldPath([Vector((-.2,y,0)),Vector((0,y,0)),Vector((.2,y,0))],[Vector((0,0,1))]*3,False,label)
    obj=runtime.create_weld(bpy.context,path,props,[source],'DRAW')
    obj.name=label; store_draw_reference(obj,path,source)
    return obj


def test_edit_stitch_heat_preset_batch_and_sources(temp):
    source=plane('Combined Source')
    material=bpy.data.materials.new('User Source Material'); material.use_nodes=True
    source.data.materials.append(material)
    original_mesh=source.data; original_nodes=len(material.node_tree.nodes)
    first=build_combined(source,'Combined Weld A',-.15)
    second=build_combined(source,'Combined Weld B',.15)
    assert len(heat_zone.heat_zone_objects(first))==1
    assert first.data['pws_segment_count']>1
    activate(first); runtime.load_settings(first,bpy.context.scene.pws_props)
    context=Context()
    context.window_manager.event_timer_add=lambda *a,**k:object()
    context.window_manager.event_timer_remove=lambda *a,**k:None
    session=edit_path.PathEditSession(context,event('LEFTMOUSE'))
    session.model.move(1,(0,-.10,0),(0,0,1)); session.changed=session._dirty=True
    session.preview(force=True)
    assert adaptive_preview.is_preview(first)
    session.confirm()
    assert first.get('pws_manual_path') and first.data['pws_segment_count']>1
    assert len(heat_zone.heat_zone_objects(first))==1
    assert len(json.loads(first['pws_edit_controls'])['points'])==3
    # A source refresh keeps the edited y coordinate and clears stale controls.
    assert bpy.ops.pws.refresh_source()=={'FINISHED'}
    world=runtime.transform_path(runtime.read_path(first),first.matrix_world)
    assert max(p.y for p in world.points)>-.115
    assert 'pws_edit_controls' not in first
    props=bpy.context.scene.pws_props
    runtime.load_settings(first,props); props.preset_name='Titanium Stitch Workflow'
    assert bpy.ops.pws.preset_save()=={'FINISHED'}
    preset_id=props.preset_choice
    saved=user_presets.get_preset(preset_id)
    assert saved['settings']['stitch_enabled'] and saved['settings']['heat_zone_enabled']
    export=temp/'workflow_preset.json'; user_presets.export_presets(export,preset_id)
    assert export.exists()
    activate(first,second); runtime.load_settings(first,props)
    widths=[runtime.read_settings(obj)['width'] for obj in (first,second)]
    assert batch_edit.apply_batch(bpy.context,mode='SCALE',factor=1.25)==2
    assert all(abs(runtime.read_settings(obj)['width']-width*1.25)<1e-6 for obj,width in zip((first,second),widths))
    activate(first); runtime.load_settings(first,props); props.preset_choice=preset_id
    assert bpy.ops.pws.preset_load()=={'FINISHED'}
    assert abs(runtime.read_settings(first)['width']-widths[0])<1e-6
    assert source.data==original_mesh and source.data.materials[0]==material
    assert len(material.node_tree.nodes)==original_nodes
    assert bpy.ops.pws.prepare_bake_target()=={'FINISHED'}
    target=props.bake_target
    assert target.data!=source.data and target.hide_get() and target.hide_render
    sources=game_bake.collect_bake_sources(bpy.context,target)
    assert source in sources and first in sources and second in sources
    assert all(helper in sources for obj in (first,second) for helper in heat_zone.heat_zone_objects(obj))
    assert target not in sources
    return source,first,second


def test_heat_failure_rolls_back_weld(weld):
    activate(weld); runtime.load_settings(weld,bpy.context.scene.pws_props)
    mesh_name=weld.data.name; saved=weld['pws_settings']; path=weld['pws_path']
    metadata={key:weld[key] for key in weld.keys() if key.startswith('pws_') and isinstance(weld[key],(str,bool,int,float))}
    helpers=[helper.name for helper in heat_zone.heat_zone_objects(weld)]
    original=heat_zone.build_heat_material
    def failure(*args,**kwargs): raise RuntimeError('Injected heat-material creation failure')
    heat_zone.build_heat_material=failure
    changed=runtime.read_settings(weld); changed['width']*=1.4
    try:
        try: runtime.rebuild_weld(weld,changed)
        except RuntimeError as exc: assert 'Injected' in str(exc)
        else: raise AssertionError('Fault injection did not reach heat generation')
    finally: heat_zone.build_heat_material=original
    assert weld.data.name==mesh_name, 'Failed Heat Zone update changed the main weld mesh'
    assert weld['pws_settings']==saved and weld['pws_path']==path
    assert helpers==[helper.name for helper in heat_zone.heat_zone_objects(weld)]
    for key,value in metadata.items(): assert weld.get(key)==value,key


def test_save_reopen_finalizes_preview(temp,weld):
    activate(weld); props=bpy.context.scene.pws_props; runtime.load_settings(weld,props)
    settings=runtime.read_settings(weld); settings['width']*=1.1
    adaptive_preview.update(weld,settings,bpy.context.scene,force=True)
    assert adaptive_preview.is_preview(weld)
    name=weld.name; source_name=weld.pws_source_a.name
    path=temp/'v130_workflow.blend'
    bpy.ops.wm.save_as_mainfile(filepath=str(path))
    assert not adaptive_preview.is_preview(weld)
    assert abs(runtime.read_settings(weld)['width']-settings['width'])<1e-6
    bpy.ops.wm.open_mainfile(filepath=str(path))
    weld=bpy.data.objects[name]; source=bpy.data.objects[source_name]
    assert weld.pws_source_a==source and not weld.get('pws_preview')
    assert runtime.read_settings(weld)['stitch_enabled']
    assert runtime.read_settings(weld)['heat_zone_enabled']
    assert runtime.read_settings(weld)['density_mode']=='DISTANCE'
    assert len(heat_zone.heat_zone_objects(weld))==1
    assert weld.data['pws_segment_count']>1
    assert source.data.materials[0].name=='User Source Material'
    return weld


def test_native_save_settles_active_editor(temp,weld):
    activate(weld); runtime.load_settings(weld,bpy.context.scene.pws_props)
    context=Context()
    context.window_manager.event_timer_add=lambda *a,**k:object()
    context.window_manager.event_timer_remove=lambda *a,**k:None
    session=edit_path.PathEditSession(context,event('LEFTMOUSE'))
    index=len(session.model.path.points)//2
    point=session.model.path.points[index]+Vector((0,.025,0))
    session.model.move(index,point,(0,0,1)); session.changed=session._dirty=True
    session.preview(force=True)
    before=tuple(tuple(p) for p in session.model.path.points)
    save_event=event('S'); save_event.ctrl=True
    session.handle(context,save_event)
    assert before==tuple(tuple(p) for p in session.model.path.points), 'Ctrl+S must not smooth the path'
    bpy.ops.wm.save_as_mainfile(filepath=str(temp/'active_editor_valid.blend'))
    assert session.closed and session._result=={'FINISHED'}
    assert not edit_path.is_active() and not adaptive_preview.is_preview(weld)
    controls=json.loads(weld['pws_edit_controls'])
    world=weld.matrix_world@Vector(controls['points'][index])
    assert (world-point).length<1e-6
    assert weld.get('pws_manual_path') and len(heat_zone.heat_zone_objects(weld))==1
    return weld


def test_native_save_rolls_back_failed_editor(temp,weld):
    activate(weld); runtime.load_settings(weld,bpy.context.scene.pws_props)
    original_path=weld['pws_path']; original_controls=weld['pws_edit_controls']; original_mesh=weld.data
    original_settings=weld['pws_settings']
    original_helpers=[helper.name for helper in heat_zone.heat_zone_objects(weld)]
    context=Context()
    context.window_manager.event_timer_add=lambda *a,**k:object()
    context.window_manager.event_timer_remove=lambda *a,**k:None
    session=edit_path.PathEditSession(context,event('LEFTMOUSE'))
    index=len(session.model.path.points)//2
    session.model.move(index,session.model.path.points[index]+Vector((0,.02,0)),(0,0,1))
    session.changed=session._dirty=True; session.preview(force=True)
    saved_builder=heat_zone.build_heat_material
    def failure(*args,**kwargs): raise RuntimeError('Injected editor save material failure')
    heat_zone.build_heat_material=failure
    try:
        bpy.ops.wm.save_as_mainfile(filepath=str(temp/'active_editor_rollback.blend'))
    finally: heat_zone.build_heat_material=saved_builder
    assert session.closed and session._result=={'CANCELLED'}
    assert not edit_path.is_active() and not adaptive_preview.is_preview(weld)
    assert weld.data==original_mesh and weld['pws_path']==original_path
    assert weld['pws_edit_controls']==original_controls and weld['pws_settings']==original_settings
    assert [helper.name for helper in heat_zone.heat_zone_objects(weld)]==original_helpers
    # Confirm the actual saved file contains the restored transaction too.
    name=weld.name
    bpy.ops.wm.open_mainfile(filepath=str(temp/'active_editor_rollback.blend'))
    loaded=bpy.data.objects[name]
    assert loaded['pws_path']==original_path and loaded['pws_edit_controls']==original_controls
    assert loaded['pws_settings']==original_settings and len(heat_zone.heat_zone_objects(loaded))==1



bpy.ops.wm.read_factory_settings(use_empty=True)
checks=[]
original_storage=user_presets.storage_path
try:
    with tempfile.TemporaryDirectory(prefix='weldforge-workflow-') as directory:
        temp=Path(directory)
        user_presets.storage_path=lambda: temp/'private_presets.json'
        addon.register()
        try:
            sidebar=test_sidebar_contracts()
            checks.append('sidebar_properties_icons_operators'); print('PASS sidebar',json.dumps(sidebar),flush=True)
            source,first,second=test_edit_stitch_heat_preset_batch_and_sources(temp)
            checks.append('edit_stitch_heat_presets_batch_bake_sources'); print('PASS combined editing workflow',flush=True)
            first=test_save_reopen_finalizes_preview(temp,first)
            checks.append('save_reopen_final_quality_persistence'); print('PASS save/reopen final quality',flush=True)
            test_heat_failure_rolls_back_weld(first)
            checks.append('heat_failure_atomic_weld_rollback'); print('PASS heat-failure atomic rollback',flush=True)
            test_native_save_settles_active_editor(temp,first)
            checks.append('native_save_active_editor_commit'); print('PASS native save commits active editor',flush=True)
            test_native_save_rolls_back_failed_editor(temp,first)
            checks.append('native_save_failed_editor_rollback'); print('PASS native save rolls back failed editor',flush=True)
        finally:
            addon.unregister()
finally:
    user_presets.storage_path=original_storage
report={'blender':bpy.app.version_string,'passed':True,'checks':checks,'sidebar':sidebar}
(ROOT/'logs').mkdir(exist_ok=True)
(ROOT/'logs'/('v130_workflow_'+bpy.app.version_string.replace(' ','_')+'.json')).write_text(json.dumps(report,indent=2)+'\n')
print('V130_WORKFLOW_RESULT',json.dumps(report),flush=True)

