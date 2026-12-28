# SPDX-License-Identifier: GPL-3.0-or-later
"""Build and bake a real, self-contained titanium pipe example with WeldForge.

Run in Blender (CPU Cycles), e.g.:
  blender --background --factory-startup --threads 2 --python-exit-code 1 \
      --python tools/build_game_bake_demo.py

Creates a fresh export folder and a ZIP under preview/. No downloaded assets,
texture painting, fabricated maps, or external Python packages are required.
"""
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
import zipfile
import zlib

import bpy
import bmesh
from mathutils import Vector

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import padeel_weldforge as addon
from padeel_weldforge import runtime, game_bake, heat_zone
from padeel_weldforge.constants import MATERIAL_PRESETS
from padeel_weldforge.pathing import WeldPath
from padeel_weldforge.surface import store_draw_reference

NAME='Titanium_Stitch_Pipe'
RADIUS=.065
INNER_RADIUS=.059
LENGTH=.28
SEGMENTS=64
RESOLUTION=1024
SAMPLES=16


def build_pipe():
    vertices=[]
    for radius,z in [(RADIUS,-LENGTH/2),(RADIUS,LENGTH/2),(INNER_RADIUS,-LENGTH/2),(INNER_RADIUS,LENGTH/2)]:
        vertices.extend([(radius*math.cos(i*math.tau/SEGMENTS),radius*math.sin(i*math.tau/SEGMENTS),z)
                         for i in range(SEGMENTS)])
    faces=[]; kinds=[]; uv_faces=[]; normals=[]
    def add(face,kind,uv):
        faces.append(face); kinds.append(kind); uv_faces.append(uv)
        for index in face:
            x,y,z=vertices[index]
            if kind=='outer': normal=Vector((x,y,0)).normalized()
            elif kind=='inner': normal=-Vector((x,y,0)).normalized()
            else: normal=Vector((0,0,1 if kind=='top' else -1))
            normals.append(tuple(normal))
    for i in range(SEGMENTS):
        n=(i+1)%SEGMENTS; u0=.02+.96*i/SEGMENTS; u1=.02+.96*(i+1)/SEGMENTS
        add((i,n,SEGMENTS+n,SEGMENTS+i),'outer',[(u0,.02),(u1,.02),(u1,.70),(u0,.70)])
        add((2*SEGMENTS+i,3*SEGMENTS+i,3*SEGMENTS+n,2*SEGMENTS+n),'inner',[(u0,.72),(u0,.86),(u1,.86),(u1,.72)])
        for kind,face,cx in [('top',(SEGMENTS+i,SEGMENTS+n,3*SEGMENTS+n,3*SEGMENTS+i),.20),
                             ('bottom',(i,2*SEGMENTS+i,2*SEGMENTS+n,n),.38)]:
            uv=[(cx+vertices[v][0]/RADIUS*.055,.935+vertices[v][1]/RADIUS*.055) for v in face]
            add(face,kind,uv)
    mesh=bpy.data.meshes.new('Titanium_Pipe_Source_Mesh')
    mesh.from_pydata(vertices,[],faces); mesh.update(calc_edges=True)
    layer=mesh.uv_layers.new(name='PipeUV')
    for polygon,kind,uvs in zip(mesh.polygons,kinds,uv_faces):
        polygon.use_smooth=kind in {'outer','inner'}
        for loop,uv in zip(polygon.loop_indices,uvs): layer.data[loop].uv=uv
    if hasattr(mesh,'use_auto_smooth'): mesh.use_auto_smooth=True
    if hasattr(mesh,'normals_split_custom_set'): mesh.normals_split_custom_set(normals)
    layer.active_render=True
    pipe=bpy.data.objects.new('Titanium_Pipe_Source',mesh)
    bpy.context.scene.collection.objects.link(pipe)
    material=bpy.data.materials.new('Demo_Titanium_Base'); material.use_nodes=True
    principled=material.node_tree.nodes.get('Principled BSDF')
    principled.inputs['Base Color'].default_value=(.36,.40,.44,1)
    principled.inputs['Metallic'].default_value=1.0
    principled.inputs['Roughness'].default_value=.28
    mesh.materials.append(material)
    bm=bmesh.new()
    try:
        bm.from_mesh(mesh)
        assert all(edge.is_manifold for edge in bm.edges), 'Pipe should be a closed hollow solid'
    finally: bm.free()
    bpy.context.view_layer.update()
    return pipe


def configure(stitched):
    props=bpy.context.scene.pws_props
    finish=MATERIAL_PRESETS['TITANIUM_HEAT']
    with runtime.suspend_updates():
        for key in runtime.SETTING_KEYS: props.property_unset(key)
        props.live_update=False; props.auto_load=False; props.auto_adjust=False
        props.weld_style='STACKED_DIMES'; props.width=.006; props.thickness=.0018
        props.bead_profile=.75; props.randomness=.025; props.seed=117
        props.resolution='BALANCED'; props.radial_segments=16; props.seam_samples=192
        props.density_mode='DISTANCE'; props.ripple_distance=.0025; props.density_fit_loop=True
        props.stitch_enabled=stitched; props.stitch_length=.050; props.stitch_gap=.022
        props.stitch_offset=.012; props.stitch_variation=.08; props.stitch_taper=.12
        props.material_preset='TITANIUM_HEAT'; props.weld_color=finish['color']
        props.metallic=1; props.roughness=.20; props.heat_tint=.92
        props.bump_strength=.025; props.titanium_variation=.12; props.titanium_band_width=1.0
        props.heat_zone_enabled=True; props.heat_zone_width=.018; props.heat_zone_strength=.86
        props.heat_zone_softness=.4; props.heat_zone_variation=.10
    return props


def add_ring(pipe,z,stitched):
    points=[Vector((RADIUS*math.cos(i*math.tau/SEGMENTS),RADIUS*math.sin(i*math.tau/SEGMENTS),z)) for i in range(SEGMENTS)]
    normals=[Vector((p.x,p.y,0)).normalized() for p in points]
    path=WeldPath(points,normals,True,'Stitched ring' if stitched else 'Continuous ring')
    weld=runtime.create_weld(bpy.context,path,configure(stitched),[pipe],'DRAW')
    weld.name='Weld_Stitched_Ring' if stitched else 'Weld_Continuous_Ring'
    store_draw_reference(weld,path,pipe)
    assert heat_zone.heat_zone_objects(weld)
    return weld


def read_png(path):
    data=Path(path).read_bytes(); assert data[:8]==b'\x89PNG\r\n\x1a\n'
    position=8; compressed=[]; chunks=[]; width=height=0
    while position<len(data):
        length=struct.unpack('>I',data[position:position+4])[0]
        kind=data[position+4:position+8]; payload=data[position+8:position+8+length]
        crc=struct.unpack('>I',data[position+8+length:position+12+length])[0]
        assert crc==(zlib.crc32(kind+payload)&0xffffffff)
        chunks.append(kind)
        if kind==b'IHDR':
            width,height,depth,color,compression,filtering,interlace=struct.unpack('>IIBBBBB',payload)
            assert (depth,color,compression,filtering,interlace)==(8,2,0,0,0)
        elif kind==b'IDAT': compressed.append(payload)
        position+=length+12
        if kind==b'IEND': break
    raw=zlib.decompress(b''.join(compressed)); stride=width*3+1
    assert len(raw)==stride*height
    rows=[]
    for y in range(height):
        row=raw[y*stride:(y+1)*stride]; assert row[0]==0
        rows.append(row[1:])
    return width,height,rows,chunks


def at_uv(decoded,u,v):
    width,height,rows,_chunks=decoded
    x=min(width-1,max(0,int(u*width)))
    y=height-1-min(height-1,max(0,int(v*height)))
    return tuple(rows[y][x*3:x*3+3])


def validate_maps(folder,manifest):
    decoded={channel:read_png(folder/name) for channel,name in manifest['maps'].items()}
    assert all(value[:2]==(RESOLUTION,RESOLUTION) for value in decoded.values())
    assert b'sRGB' in decoded['COLOR'][3]
    assert all(b'sRGB' not in decoded[c][3] for c in ['NORMAL','ROUGHNESS','METALNESS'])
    plain={channel:at_uv(value,.45,.12) for channel,value in decoded.items()}
    assert all(abs(a-b)<=2 for a,b in zip(plain['NORMAL'],(128,128,255))),plain
    assert all(abs(v-71)<=1 for v in plain['ROUGHNESS']),plain
    assert plain['METALNESS']==(255,255,255),plain
    base=decoded['COLOR']; normal=decoded['NORMAL']; rough=decoded['ROUGHNESS']
    # Sample both band regions using raw bytes, not Blender's image/color display.
    ring_v=[.02+(z+LENGTH/2)/LENGTH*.68 for z in (-.055,.045)]
    color_samples=[]; normal_samples=[]; rough_samples=[]
    for center in ring_v:
        for yi in range(45):
            v=center-.035+yi*.070/44
            for xi in range(240):
                u=.04+xi*.92/239
                color_samples.append(at_uv(base,u,v)); normal_samples.append(at_uv(normal,u,v)); rough_samples.append(at_uv(rough,u,v)[0])
    color_variation=max(max(rgb)-min(rgb) for rgb in color_samples)
    normal_span=[max(rgb[i] for rgb in normal_samples)-min(rgb[i] for rgb in normal_samples) for i in range(3)]
    assert color_variation>50,color_variation
    assert max(normal_span[:2])>50,normal_span
    assert max(rough_samples)-min(rough_samples)>10,(min(rough_samples),max(rough_samples))
    # A transparent heat edge must reveal the underlying pipe. An emission-only
    # bake of the overlay would otherwise multiply by alpha and turn this border
    # black, even though the center still looks correctly tinted.
    feather_samples={channel:[] for channel in decoded}
    for offset in (-.0088,.0088):
        v=.02+(-.055+offset+LENGTH/2)/LENGTH*.68
        for u in (.10,.20,.30,.45,.60,.80):
            for channel,value in decoded.items():
                feather_samples[channel].append(at_uv(value,u,v))
    feather_deviation={channel:max(abs(rgb[i]-plain[channel][i])
                                  for rgb in values for i in range(3))
                       for channel,values in feather_samples.items()}
    assert feather_deviation['COLOR']<25,('Heat Zone black-fringe/compositing check',feather_deviation)
    assert feather_deviation['ROUGHNESS']<8,('Heat Zone roughness compositing check',feather_deviation)
    assert feather_deviation['METALNESS']<3,('Heat Zone metalness compositing check',feather_deviation)
    # Follow the blue heat band beside the stitched bead. Its actual bead center
    # is intentionally champagne colored, so a saturation test there would miss
    # correctly baked welds. Gaps in this adjacent row must return to bare metal.
    center=ring_v[1]+.005/LENGTH*.68
    centers=[at_uv(base,.04+i*.92/319,center) for i in range(320)]
    bare=plain['COLOR']
    bare_count=sum(sum(abs(a-b) for a,b in zip(rgb,bare))<14 for rgb in centers)
    tinted_count=sum(max(rgb)-min(rgb)>40 for rgb in centers)
    assert bare_count>20 and tinted_count>20,(bare_count,tinted_count)
    return {'plain_pipe_rgb':plain,'max_band_color_channel_difference':color_variation,
            'normal_band_channel_ranges':normal_span,'roughness_band_range':[min(rough_samples),max(rough_samples)],
            'stitch_heat_row_samples':len(centers),'bare_gap_samples':bare_count,'colored_weld_samples':tinted_count,
            'heat_feather_max_channel_deviation_from_bare_pipe':feather_deviation,
            'png_crc_and_headers_valid':True,'correct_color_space_tags':True}


def zip_folder(folder,archive):
    with zipfile.ZipFile(str(archive),'x',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as zipped:
        for file in sorted(folder.rglob('*')):
            if not file.is_file(): continue
            info=zipfile.ZipInfo(NAME+'/'+file.relative_to(folder).as_posix(),(2026,12,29,0,0,0))
            info.compress_type=zipfile.ZIP_DEFLATED; info.external_attr=0o644<<16
            zipped.writestr(info,file.read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    with zipfile.ZipFile(str(archive)) as zipped: assert zipped.testzip() is None


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon.register()
    try:
        scene=bpy.context.scene
        scene.unit_settings.system='METRIC'; scene.unit_settings.scale_length=1.0
        pipe=build_pipe()
        welds=[add_ring(pipe,-.055,False),add_ring(pipe,.045,True)]
        for obj in bpy.context.view_layer.objects: obj.select_set(False)
        for weld in welds: weld.select_set(True)
        bpy.context.view_layer.objects.active=welds[0]
        target=game_bake.prepare_target(bpy.context,pipe,ratio=1.0)
        sources=game_bake.collect_bake_sources(bpy.context,target)
        source_vertices=sum(len(obj.data.vertices) for obj in sources)
        export_root=ROOT/'preview/game_bake_example'
        export_root.mkdir(parents=True,exist_ok=True)
        result,folder,manifest=game_bake.bake_asset(bpy.context,target,sources,export_root,NAME,
                                                 resolution=RESOLUTION,samples=SAMPLES,margin=8,cage=.010,auto_uv=False)
        folder=Path(folder)
        validation=validate_maps(folder,manifest)
        assert manifest['triangles']==512 and manifest['uv_sets']==1
        validation.update(blender=bpy.app.version_string,resolution=RESOLUTION,samples=SAMPLES,
                          source_vertices=source_vertices,output_vertices=len(result.data.vertices),
                          output_triangles=manifest['triangles'],uv_sets=1,model_units='meters',
                          outer_diameter_m=2*RADIUS,inner_diameter_m=2*INNER_RADIUS,length_m=LENGTH)
        (folder/'VALIDASI_CONTOH.json').write_text(json.dumps(validation,indent=2)+'\n',encoding='utf8')
        (folder/'README_CONTOH_ID.md').write_text('''# Contoh aset game — Titanium Stitch Pipe

Contoh ini dibuat langsung dengan PadeeL-WeldForge v1.3.0 dan dibake memakai Cycles. Semua geometri dan material dibuat secara procedural; tidak memakai aset dari luar.

Pipa berongga ini memiliki diameter luar 13 cm, diameter dalam 11,8 cm, dan panjang 28 cm. Bagian bawah memakai cincin las Stacked Dimes yang menyambung. Bagian atas memakai Stitch Weld, dengan jeda di antara bagian las. Kedua cincin memakai Physical Spacing 2,5 mm, Titanium Heat Tint, dan Heat Zone yang mengikuti permukaan.

## Isi paket

- `Titanium_Stitch_Pipe.obj`: mesh hasil, 256 vertex dan 512 triangle, sumbu Y ke atas.
- `Titanium_Stitch_Pipe.mtl`: referensi material untuk aplikasi yang mendukungnya.
- Empat PNG berukuran 1024 × 1024: BaseColor, Normal, Roughness, dan Metalness.
- `manifest.json`: pengaturan bake dan daftar sumber.
- `VALIDASI_CONTOH.json`: pemeriksaan byte PNG, area polos, warna titanium, normal, roughness, dan celah stitch.
- `PANDUAN_ROBLOX.md`: cara memasangkan hasil di Roblox Studio.

## Cara mencoba di Roblox Studio

1. Impor OBJ menggunakan alat impor mesh yang tersedia di Studio.
2. Tambahkan `SurfaceAppearance` pada MeshPart hasil impor.
3. Pasangkan BaseColor ke `ColorMap`, Normal ke `NormalMap`, Roughness ke `RoughnessMap`, dan Metalness ke `MetalnessMap`.
4. Periksa ukuran, arah, dan pencahayaan objek setelah impor. Nilai panjang dari Blender memakai meter; sesuaikan skala dengan kebutuhan scene Roblox.

Normal map memakai OpenGL tangent space (+Y). BaseColor memakai sRGB. Normal, Roughness, dan Metalness merupakan data linear. File MTL tidak menjamin semua peta otomatis terpasang di setiap aplikasi; periksa kembali `SurfaceAppearance`.

## Hal yang perlu dipahami

Detail sisik dan warna panas sudah masuk ke tekstur. Mesh hasil tetap mempertahankan bentuk pipa berongga, sedangkan tonjolan las tidak menambah siluet. Untuk close-up dari sisi yang menuntut tonjolan fisik, gunakan weld geometri dari add-on.

Bagian Metalness yang terpakai berwarna putih karena material contoh ini merupakan logam. Area hitam di luar pulau UV tidak digunakan oleh mesh. Bagian kosong Stitch Weld memang kembali ke permukaan pipa polos.

## Membuat ulang

Jalankan `tools/build_game_bake_demo.py` dari source PadeeL-WeldForge dengan Blender. Script membangun pipa dan weld, memakai `prepare_target` dan `bake_asset` asli add-on, lalu membuat paket baru. Bake contoh menggunakan 16 samples pada CPU. Tampilan akhir bergantung pada pencahayaan dan pengaturan material di aplikasi tujuan.

Dibuat untuk contoh PadeeL-WeldForge oleh PadeeL.
''',encoding='utf8')
        archive=ROOT/'preview/PadeeL-WeldForge_v1.3.0_Game_Bake_Example.zip'
        index=1
        while archive.exists():
            archive=ROOT/'preview'/('PadeeL-WeldForge_v1.3.0_Game_Bake_Example_'+str(index).zfill(3)+'.zip'); index+=1
        zip_folder(folder,archive)
        report={'archive':str(archive),'folder':str(folder),'bytes':archive.stat().st_size,
                'sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'validation':validation}
        (ROOT/'preview/game_bake_example_result.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
        print('GAME_BAKE_EXAMPLE_RESULT',json.dumps(report),flush=True)
    finally:
        addon.unregister()


if __name__=='__main__': main()
