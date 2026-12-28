# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify exported PNG bytes independently of Blender's Image.save color behavior.

Known canonical values are constants; this test does not duplicate the sRGB
transfer implementation. Actual Blender image buffers are written and decoded
as PNG chunks/scanlines, including CRC and vertical orientation checks.
"""
import json
import math
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import zlib

import bpy

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from padeel_weldforge import game_bake


def decode_rgb_png(path):
    data=Path(path).read_bytes()
    assert data[:8]==b'\x89PNG\r\n\x1a\n'
    index=8; chunks=[]; compressed=[]; width=height=None
    while index<len(data):
        size=struct.unpack('>I',data[index:index+4])[0]
        kind=data[index+4:index+8]; payload=data[index+8:index+8+size]
        crc=struct.unpack('>I',data[index+8+size:index+12+size])[0]
        assert crc==(zlib.crc32(kind+payload)&0xffffffff),kind
        chunks.append(kind)
        if kind==b'IHDR':
            width,height,depth,color,compress,filtering,interlace=struct.unpack('>IIBBBBB',payload)
            assert (depth,color,compress,filtering,interlace)==(8,2,0,0,0)
        elif kind==b'IDAT': compressed.append(payload)
        index+=size+12
        if kind==b'IEND': break
    assert chunks[0]==b'IHDR' and chunks[-1]==b'IEND' and index==len(data)
    raw=zlib.decompress(b''.join(compressed))
    stride=1+width*3
    assert len(raw)==height*stride
    rows=[]
    for row in range(height):
        scanline=raw[row*stride:(row+1)*stride]
        assert scanline[0]==0,'Writer should emit unfiltered canonical rows'
        rows.append([tuple(scanline[i:i+3]) for i in range(1,len(scanline),3)])
    return (width,height),rows,chunks


def image(name,width,height,rgba,data=True):
    result=bpy.data.images.new(name,width=width,height=height,alpha=False,float_buffer=True,is_data=data)
    result.pixels[:]=rgba
    result.update()
    return result


def test_known_color_and_data_values(folder):
    source=image('CanonicalColor',1,1,[.5,.5,.5,1],False)
    try:
        filename=folder/'color.png'; game_bake._save_png(source,filename,color=True)
        size,rows,chunks=decode_rgb_png(filename)
        assert size==(1,1) and rows==[[(188,188,188)]],rows
        assert b'sRGB' in chunks and source.colorspace_settings.name=='sRGB'
    finally: bpy.data.images.remove(source)
    source=image('CanonicalData',1,1,[.5,.5,.5,1])
    try:
        filename=folder/'data.png'; game_bake._save_png(source,filename,color=False)
        size,rows,chunks=decode_rgb_png(filename)
        assert rows==[[(128,128,128)]],rows
        assert b'sRGB' not in chunks and source.colorspace_settings.name=='Non-Color'
        assert abs(source.pixels[0]-128/255)<1e-5
    finally: bpy.data.images.remove(source)


def test_flat_normal(folder):
    source=image('FlatNormal',1,1,[.5,.5,1,1])
    try:
        filename=folder/'normal.png'; game_bake._save_png(source,filename,color=False)
        assert decode_rgb_png(filename)[1]==[[(128,128,255)]]
        assert abs(source.pixels[1]-128/255)<1e-5 and source.pixels[2]>.999
    finally: bpy.data.images.remove(source)


def test_top_to_bottom_rows_and_rgb_order(folder):
    # Blender buffer: bottom red/green row, then top blue/white row.
    rgba=[1,0,0,1, 0,1,0,1, 0,0,1,1, 1,1,1,1]
    source=image('RowOrientation',2,2,rgba)
    try:
        filename=folder/'orientation.png'; game_bake._save_png(source,filename,color=False)
        size,rows,_=decode_rgb_png(filename)
        assert size==(2,2)
        assert rows==[[(0,0,255),(255,255,255)],[(255,0,0),(0,255,0)]],rows
        # Blender reload restores its bottom-up memory layout.
        assert tuple(source.pixels[:3])==(1.0,0.0,0.0)
    finally: bpy.data.images.remove(source)


def test_transfer_endpoints_and_clamping(folder):
    source=image('TransferEndpoints',3,1,[0,1,.0031308,1, -1,2,.5,1, .18,.25,.75,1],False)
    try:
        filename=folder/'endpoints.png'; game_bake._save_png(source,filename,color=True)
        assert decode_rgb_png(filename)[1]==[[(0,255,10),(0,255,188),(118,137,225)]]
    finally: bpy.data.images.remove(source)


def test_nonfinite_values_rejected(folder):
    # Blender's RNA setter sanitizes non-finite input. Inject a faulty buffer at
    # the writer boundary so its separate guard is actually exercised.
    for label,value in [('nan',float('nan')),('inf',float('inf')),('negative_inf',-float('inf'))]:
        source=SimpleNamespace(size=(1,1),pixels=[value,.5,1,1])
        try: game_bake._save_png(source,folder/(label+'.png'),color=False)
        except ValueError as exc: assert 'non-finite' in str(exc)
        else: raise AssertionError('Accepted '+label)
    # The private writer runs inside bake_asset's temporary staging folder;
    # complete failed-job cleanup is tested by test_game_bake.py.


def test_existing_file_is_never_overwritten(folder):
    filename=folder/'existing.png'; filename.write_bytes(b'preserve existing user file')
    source=image('NoOverwrite',1,1,[.5,.5,1,1])
    try:
        try: game_bake._save_png(source,filename)
        except FileExistsError: pass
        else: raise AssertionError('Writer overwrote an existing file')
        assert filename.read_bytes()==b'preserve existing user file'
    finally: bpy.data.images.remove(source)


checks=[]
with tempfile.TemporaryDirectory(prefix='weldforge-png-') as directory:
    folder=Path(directory)
    for test in [test_known_color_and_data_values,test_flat_normal,test_top_to_bottom_rows_and_rgb_order,
                 test_transfer_endpoints_and_clamping,test_nonfinite_values_rejected,test_existing_file_is_never_overwritten]:
        test(folder); checks.append(test.__name__); print('PASS',test.__name__,flush=True)
report={'blender':bpy.app.version_string,'passed':True,'checks':checks,
        'canonical_bytes':{'linear_half_color':[188,188,188],'linear_half_data':[128,128,128],'flat_normal':[128,128,255]}}
(ROOT/'logs').mkdir(exist_ok=True)
(ROOT/'logs'/('png_export_'+bpy.app.version_string.replace(' ','_')+'.json')).write_text(json.dumps(report,indent=2)+'\n')
print('PNG_EXPORT_RESULT',json.dumps(report),flush=True)
