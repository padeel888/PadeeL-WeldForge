# SPDX-License-Identifier: GPL-3.0-or-later
"""Real Cycles bake regressions: maps, source isolation, output rollback and UI actions."""
import json
import math
from pathlib import Path
import struct
import sys
import tempfile
import traceback
import zlib

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import padeel_weldforge as addon
from padeel_weldforge import runtime, game_bake, heat_zone
from padeel_weldforge.pathing import WeldPath

RESULTS = []
EVIDENCE = {}


def select(*objects):
    for obj in bpy.context.view_layer.objects:
        obj.select_set(False)
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0] if objects else None


def plane(name, uv=True):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(-1,-1,0), (1,-1,0), (1,1,0), (-1,1,0)], [], [(0,1,2,3)])
    mesh.update()
    if uv:
        layer = mesh.uv_layers.new(name="SourceUV")
        for item, coords in zip(layer.data, ((.05,.05),(.95,.05),(.95,.95),(.05,.95))):
            item.uv = coords
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def graph_signature(material):
    return (tuple((node.name,node.bl_idname,tuple((socket.name, str(getattr(socket,"default_value",""))) for socket in node.inputs)) for node in material.node_tree.nodes),
            tuple((link.from_node.name,link.from_socket.name,link.to_node.name,link.to_socket.name) for link in material.node_tree.links))


def counts():
    return tuple(len(collection) for collection in (bpy.data.objects,bpy.data.meshes,bpy.data.materials,bpy.data.images,bpy.data.node_groups,bpy.data.collections))


def pixels(image):
    return list(image.pixels[:])


def color_at(image, x, y):
    size = image.size[0]
    ix = min(size-1,max(0,int((.05+(x+1)*.45)*size)))
    iy = min(size-1,max(0,int((.05+(y+1)*.45)*size)))
    start = (iy*size+ix)*4
    return tuple(image.pixels[start:start+3])


def png_snapshots(folder, manifest):
    """Read exported bytes, independent of Blender's display/image color cache."""
    result = {}
    for channel, filename in manifest["maps"].items():
        data = (Path(folder) / filename).read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        index = 8; payloads = []
        while index < len(data):
            size = struct.unpack(">I", data[index:index+4])[0]
            kind = data[index+4:index+8]
            payload = data[index+8:index+8+size]
            checksum = struct.unpack(">I", data[index+8+size:index+12+size])[0]
            assert checksum == zlib.crc32(kind+payload) & 0xffffffff
            if kind == b"IHDR":
                width,height,depth,color,compress,filtering,interlace = struct.unpack(">IIBBBBB", payload)
                assert (depth,color,compress,filtering,interlace) == (8,2,0,0,0)
            elif kind == b"IDAT":
                payloads.append(payload)
            index += size+12
            if kind == b"IEND":
                break
        raw = zlib.decompress(b"".join(payloads))
        stride = width*3+1
        assert len(raw) == stride*height
        assert all(raw[row*stride] == 0 for row in range(height))
        result[channel] = (width,height,raw)
    return result


def png_linear_at(snapshot, channel, x, y):
    width,height,raw = snapshot[channel]
    column = min(width-1,max(0,int((.05+(x+1)*.45)*width)))
    row = height-1-min(height-1,max(0,int((.05+(y+1)*.45)*height)))
    start = row*(width*3+1)+1+column*3
    values = [v/255.0 for v in raw[start:start+3]]
    if channel == "COLOR":
        values = [v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4 for v in values]
    return tuple(values)


def check_heat_compositing(context, target, sources, weld, directory, folder, manifest):
    """An alpha feather reveals the source; half strength blends in linear space."""
    full = png_snapshots(folder,manifest)
    channels = ("COLOR","ROUGHNESS","METALNESS")
    edge_errors = {}
    for channel in channels:
        errors = [max(abs(a-b) for a,b in zip(png_linear_at(full,channel,x,y),
                                             png_linear_at(full,channel,x,.65)))
                  for x in (-.4,0,.4) for y in (-.33,.33)]
        edge_errors[channel] = max(errors)
        assert max(errors) < .04, ("Black heat fringe",channel,errors)
    EVIDENCE["heat_edge_max_linear_deviation"] = edge_errors
    RESULTS.append("heat_feather_returns_to_source_without_black_fringe")

    helper = heat_zone.heat_zone_objects(weld)[0]
    material = helper.data.materials[0]
    before = graph_signature(material)
    strength = material.node_tree.nodes["Heat Zone strength"].inputs[1]
    original = strength.default_value
    snapshots = {}
    try:
        # Keep the actual ribbon present at zero strength. This exercises an
        # entirely transparent helper, not merely removal of its geometry.
        for label,value in (("HeatZero",0.0),("HeatHalf",original*.5)):
            strength.default_value = value
            context.view_layer.update()
            _,output,info = game_bake.bake_asset(context,target,sources,directory,label,64,4,2,.15,False)
            snapshots[label] = png_snapshots(output,info)
    finally:
        strength.default_value = original
        context.view_layer.update()
    assert graph_signature(material) == before
    zero = snapshots["HeatZero"]; half = snapshots["HeatHalf"]
    errors = {channel:[] for channel in channels}
    signals = {channel:[] for channel in channels}
    for x in (-.4,0,.4):
        for y in (-.22,.22):
            for channel in channels:
                absent = png_linear_at(zero,channel,x,y)
                base = png_linear_at(zero,channel,x,.65)
                complete = png_linear_at(full,channel,x,y)
                partial = png_linear_at(half,channel,x,y)
                assert max(abs(a-b) for a,b in zip(absent,base)) < .008, ("Zero alpha obscures source",channel,absent,base)
                expected = tuple((a+b)*.5 for a,b in zip(absent,complete))
                error = max(abs(a-b) for a,b in zip(partial,expected))
                errors[channel].append(error)
                signals[channel].append(max(abs(a-b) for a,b in zip(absent,complete)))
                assert error < .015, ("Heat strength is not linear",channel,partial,expected,error)
    assert max(signals["COLOR"]) > .035,signals
    assert max(signals["ROUGHNESS"]) > .02,signals
    assert max(signals["METALNESS"]) > .02,signals
    # The raised weld occludes the heat ribbon. Compositing may tint its source
    # surface, but must not paint the lower ribbon over the bead itself.
    for channel in ("COLOR","NORMAL","ROUGHNESS","METALNESS"):
        for x in (-.4,0,.4):
            reference = png_linear_at(zero,channel,x,0)
            for snapshot in (half,full):
                actual = png_linear_at(snapshot,channel,x,0)
                assert max(abs(a-b) for a,b in zip(actual,reference)) < .012, ("Heat painted over weld",channel,actual,reference)
    EVIDENCE["half_heat_strength_max_linear_error"] = {key:max(values) for key,values in errors.items()}
    EVIDENCE["full_heat_strength_signal"] = {key:max(values) for key,values in signals.items()}
    RESULTS.append("heat_strength_zero_half_and_weld_occlusion")


def run():
    addon.register()
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj,do_unlink=True)
    props = bpy.context.scene.pws_props
    with runtime.suspend_updates():
        props.live_update=False; props.auto_load=False; props.auto_adjust=False
        props.width=.20; props.thickness=.065; props.pattern_count=10; props.spacing=1
        props.resolution="DRAFT"; props.radial_segments=12; props.seam_samples=32
        props.material_preset="TITANIUM_HEAT"; props.heat_tint=.85
        props.heat_zone_enabled=True; props.heat_zone_width=.70; props.heat_zone_strength=.9
    source=plane("Source metal")
    material=bpy.data.materials.new("User material"); material.use_nodes=True
    bsdf=material.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value=(.30,.32,.34,1)
    bsdf.inputs["Metallic"].default_value=.8
    bsdf.inputs["Roughness"].default_value=.42
    source.data.materials.append(material)
    path=WeldPath([Vector((-.8,0,0)),Vector((0,0,0)),Vector((.8,0,0))],[Vector((0,0,1))]*3,False,"Bake test")
    weld=runtime.create_weld(bpy.context,path,props,[source],"DRAW")
    target=plane("Low-detail target")
    select(weld)
    sources=game_bake.collect_bake_sources(bpy.context,target)
    assert source in sources and weld in sources and len(heat_zone.heat_zone_objects(weld))==1
    assert heat_zone.heat_zone_objects(weld)[0] in sources
    before_graph=graph_signature(material)
    before_source=[tuple(v.co) for v in source.data.vertices]
    before_uv=[tuple(p.uv) for p in target.data.uv_layers.active.data]
    assert game_bake._safe_name("../../bad/name") == "bad_name"
    RESULTS.append("source_collection_and_safe_paths")
    state=(bpy.context.scene.render.engine,game_bake._rna_snapshot(bpy.context.scene.render.bake),
           bpy.context.scene.cycles.samples,bpy.context.scene.cycles.device)
    with tempfile.TemporaryDirectory(prefix="wf-v130-bake-") as directory:
        result,folder,manifest=game_bake.bake_asset(bpy.context,target,sources,directory,"TestAsset",64,4,2,.15,True)
        folder=Path(folder)
        assert manifest["triangles"]==2 and manifest["uv_sets"]==1
        assert manifest["normal_format"]=="OpenGL tangent space (+Y)"
        assert len(list(folder.glob("*.png")))==4
        assert (folder/"TestAsset.obj").is_file() and (folder/"TestAsset.mtl").is_file()
        assert all(len(poly.vertices)==3 for poly in result.data.polygons)
        assert result.hide_get() and result.hide_render
        assert len(result.data.uv_layers)==1
        textures={node.name:node.image for node in result.data.materials[0].node_tree.nodes if node.type=="TEX_IMAGE"}
        for label in ("BaseColor","Normal","Roughness","Metalness"):
            image=textures[label]
            assert tuple(image.size)==(64,64)
            assert all(math.isfinite(v) for v in pixels(image))
            assert image.colorspace_settings.name==("sRGB" if label=="BaseColor" else "Non-Color")
            assert Path(image.filepath).is_file()
        base=textures["BaseColor"]
        plain=color_at(base,0,.65); halo=color_at(base,0,.22)
        assert sum(abs(a-b) for a,b in zip(plain,halo))>.035, (plain,halo)
        normal_values=pixels(textures["Normal"])
        green=[normal_values[i+1] for i in range(0,len(normal_values),4) if normal_values[i+2]>.2]
        assert max(green)-min(green)>.10, (min(green),max(green))
        assert abs(color_at(textures["Roughness"],0,.65)[0]-.42)<.05, ("roughness", color_at(textures["Roughness"],0,.65))
        assert abs(color_at(textures["Metalness"],0,.65)[0]-.8)<.05, ("metalness", color_at(textures["Metalness"],0,.65))
        assert graph_signature(material)==before_graph
        assert [tuple(v.co) for v in source.data.vertices]==before_source
        assert [tuple(p.uv) for p in target.data.uv_layers.active.data]==before_uv
        assert set(bpy.context.selected_objects)=={weld} and bpy.context.active_object==weld
        assert bpy.context.scene.render.engine==state[0]
        assert game_bake._rna_snapshot(bpy.context.scene.render.bake)==state[1]
        assert (bpy.context.scene.cycles.samples,bpy.context.scene.cycles.device)==state[2:]
        RESULTS.append("actual_four_channel_cycles_bake_and_heat_mask")
        RESULTS.append("original_material_geometry_uv_and_scene_state_preserved")
        check_heat_compositing(bpy.context,target,sources,weld,directory,folder,manifest)
        props.bake_last_output=str(folder)
        assert bpy.ops.pws.show_bake_result()=={"FINISHED"}
        assert not result.hide_get() and source.hide_get() and weld.hide_get()
        assert bpy.ops.pws.show_bake_sources()=={"FINISHED"}
        assert result.hide_get() and not source.hide_get() and not weld.hide_get()
        select(weld)
        RESULTS.append("baked_result_and_source_visibility_actions")
        before_counts=counts(); before_files=sorted(p.name for p in Path(directory).iterdir())
        original_export=game_bake._export_obj
        def fail_export(*args,**kwargs):
            raise OSError("Injected output failure")
        game_bake._export_obj=fail_export
        try:
            try:
                game_bake.bake_asset(bpy.context,target,sources,directory,"TestAsset",16,1,1,.15,True)
                raise AssertionError("Expected export failure")
            except OSError as exc:
                assert "Injected" in str(exc)
        finally:
            game_bake._export_obj=original_export
        assert counts()==before_counts, (counts(),before_counts)
        assert sorted(p.name for p in Path(directory).iterdir())==before_files
        assert not game_bake.is_active()
        assert graph_signature(material)==before_graph
        RESULTS.append("failed_export_rolls_back_files_and_all_temporary_data")
        # Repeat same asset name: preserve every previous exported byte.
        snapshot={p.name:p.read_bytes() for p in folder.iterdir() if p.is_file()}
        repeated,repeated_folder,_=game_bake.bake_asset(bpy.context,target,sources,directory,"TestAsset",16,1,1,.15,True)
        assert Path(repeated_folder).name=="TestAsset_001"
        assert {p.name:p.read_bytes() for p in folder.iterdir() if p.is_file()}==snapshot
        RESULTS.append("repeat_export_uses_new_folder_without_overwrite")
        no_uv=plane("No UV target",False)
        before_counts=counts()
        try:
            game_bake.bake_asset(bpy.context,no_uv,sources,directory,"NoUV",16,1,1,.15,False)
            raise AssertionError("Expected UV validation error")
        except ValueError as exc:
            assert "UV" in str(exc)
        assert counts()==before_counts
        assert not no_uv.data.uv_layers
        generated,_,_=game_bake.bake_asset(bpy.context,no_uv,sources,directory,"AutoUV",16,1,1,.15,True)
        assert len(generated.data.uv_layers)==1 and not no_uv.data.uv_layers
        RESULTS.append("missing_uv_rejection_and_isolated_auto_unwrap")
        # Real simplification, rather than decimating a single quad.
        grid_mesh=bpy.data.meshes.new("Reduction grid")
        grid_mesh.from_pydata([(x/8,y/8,0) for y in range(9) for x in range(9)],[],[(y*9+x,y*9+x+1,(y+1)*9+x+1,(y+1)*9+x) for y in range(8) for x in range(8)])
        grid_mesh.update()
        grid=bpy.data.objects.new("Reduction source",grid_mesh)
        bpy.context.scene.collection.objects.link(grid)
        prepared=game_bake.prepare_target(bpy.context,grid,.25)
        assert len(prepared.data.polygons)<len(grid.data.polygons)
        assert prepared!=source and prepared.data!=source.data and prepared.get("pws_bake_target")
        assert prepared.hide_get() and prepared.hide_render and props.bake_target==prepared
        assert graph_signature(material)==before_graph
        RESULTS.append("prepare_low_detail_target_preserves_source")
        outer=bpy.data.node_groups.new("Original outer", "ShaderNodeTree")
        inner=bpy.data.node_groups.new("Original inner", "ShaderNodeTree")
        outer.nodes.new("ShaderNodeGroup").node_tree=inner
        inner.nodes.new("ShaderNodeBsdfPrincipled")
        grouped=bpy.data.materials.new("Grouped source"); grouped.use_nodes=True
        grouped.node_tree.nodes.new("ShaderNodeGroup").node_tree=outer
        original_count=len(bpy.data.node_groups)
        mats=[]; groups=[]
        clone=game_bake._material_for_channel(grouped,"METALNESS",mats,groups)
        assert len(groups)==2 and inner.nodes.get("Principled BSDF") is not None
        for mat in mats: bpy.data.materials.remove(mat)
        for group in groups:
            assert group.users==0
            bpy.data.node_groups.remove(group)
        assert len(bpy.data.node_groups)==original_count
        RESULTS.append("nested_shader_group_isolation_and_cleanup")
    addon.unregister()


if __name__=="__main__":
    report={"blender":bpy.app.version_string,"suite":"game_bake","checks":RESULTS,"evidence":EVIDENCE}
    try:
        run(); report["status"]="passed"
    except Exception:
        report["status"]="failed"; report["error"]=traceback.format_exc(); traceback.print_exc()
    (ROOT/"logs").mkdir(exist_ok=True)
    (ROOT/"logs"/("game_bake_"+bpy.app.version_string.replace(" ","_")+".json")).write_text(json.dumps(report,indent=2)+"\n")
    print("GAME_BAKE_RESULT",json.dumps(report),flush=True)
    if report["status"]!="passed":
        raise SystemExit(1)
