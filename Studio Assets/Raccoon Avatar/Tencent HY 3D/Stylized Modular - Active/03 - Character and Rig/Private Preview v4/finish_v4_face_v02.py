"""Derive the approved C06 palette and correct v01 tooth seating.

Keep v01 immutable. Keep every accepted body coordinate and control.
"""
import hashlib
import importlib.util
import json
import shutil
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector,geometry

BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
SOURCE=BUILD/'Raccoon - Finished Face v01.blend'
EXPECTED='edbcc624aa961fea7a615eb5849e12b043371dda4fbcf02e46fca1d4d4519a0c'
TARGET=BUILD/'Raccoon - Finished Face v02.blend'
WORKING=BUILD/'Raccoon - Finished Face.blend'
OUT=ACTIVE/'05 - Review Previews'/'Private Preview v4'/'Finished Face v02'
MAPS=BUILD/'Finished Face Maps v02'

spec=importlib.util.spec_from_file_location('finished_face_helpers',BUILD/'finish_v4_face.py')
P=importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def approved_paint(points,source_rgb,normals,eye_weight):
    x,y,z=np.moveaxis(points,-1,0)
    ax=np.abs(x-.0003)
    charcoal,mask,cheek,muzzle=(P.rgb(P.PALETTE[n]) for n in ('charcoal','mask','cheek','muzzle'))
    color=P.tone_map(np.concatenate((source_rgb,np.ones((*points.shape[:-1],1))),axis=-1))
    # Use the tested review's exact mask and muzzle fields over its source palette.
    mask_center=.891-np.maximum(0,ax-.082)*.33
    eye_region=((ax-.066)/.075)**2+((z-mask_center)/.057)**2
    eye_strength=(1-P.smooth(.58,1.14,eye_region))*P.smooth(.019,.038,ax)
    eye_strength*=(1-P.smooth(-.071,-.025,y))*(1-P.smooth(.922,.938,z))
    muzzle_region=(ax/.081)**2+((z-.824)/.050)**2
    muzzle_strength=(1-P.smooth(.56,1.05,muzzle_region))*(1-P.smooth(-.152,-.115,y))
    use_muzzle=muzzle_strength>eye_strength
    color=P.blend(color,mask,np.where(use_muzzle,0.,.91*eye_strength))
    color=P.blend(color,muzzle,np.where(use_muzzle,.96*muzzle_strength,0.))
    # Retain the approved cheek islands. Smooth only the broad forehead value.
    forehead=P.smooth(.938,.973,z)*(1-P.smooth(1.018,1.045,z))*(1-P.smooth(.115,.150,ax))*(1-P.smooth(.015,.09,y))
    forehead*=1-P.smooth(.87,1.00,eye_weight)
    color=P.blend(color,charcoal,forehead*.94)
    color=P.blend(color,mask,np.clip(eye_weight,0.,1.))
    # Fix the entire lower chin, including faces crossing the prior head cutoff.
    chin=(1-P.smooth(.060,.086,ax))*P.smooth(.751,.774,z)*(1-P.smooth(.802,.821,z))*(1-P.smooth(-.166,-.125,y))
    color=P.blend(color,muzzle,chin)
    # Preserve the successful v01 ear treatment.
    ear_shape=((ax-.122)/.045)**2+((z-1.040)/.073)**2
    ear_front=P.smooth(.965,.993,z)*(1-P.smooth(.012,.063,y))*P.smooth(.075,.094,ax)
    color=P.blend(color,cheek,ear_front*.90)
    inside=(1-P.smooth(.63,.86,ear_shape))*ear_front*P.smooth(.05,.30,-normals[...,1])
    color=P.blend(color,mask,inside)
    luminance=np.sum(P.decode(source_rgb)*np.array((.2126,.7152,.0722)),axis=-1)
    tuft=inside*P.smooth(.25,.43,luminance)*(1-P.smooth(1.037,1.066,z))
    color=P.blend(color,cheek,tuft*.74)
    rough=np.full(points.shape[:-1],.74)
    rough=rough*(1-eye_strength)+.80*eye_strength
    rough=rough*(1-muzzle_strength)+.70*muzzle_strength
    return color,rough


def chin_diagnostic(body):
    mesh=body.data
    mesh.calc_loop_triangles()
    rows=[]
    for x in (-.005,0.,.005):
        for z in (.768,.773,.778,.783,.788):
            hit,point,normal,pid=body.ray_cast((x,-1,z),(0,1,0))
            if not hit:
                continue
            poly=mesh.polygons[pid]
            mat=mesh.materials[poly.material_index]
            rows.append({'x':x,'z':z,'point':list(point),'polygon':pid,'material_index':poly.material_index,'material':mat.name,
                         'face_min_z':min(mesh.vertices[i].co.z for i in poly.vertices)})
    (OUT/'chin-material-rays-v01.json').write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8')
    print('CHIN_MATERIAL_RAYS '+json.dumps(rows),flush=True)


def build():
    if TARGET.exists():
        raise RuntimeError('Finished Face v02 exists. Use a new versioned target.')
    if digest(SOURCE)!=EXPECTED:
        raise RuntimeError('Finished Face v01 changed.')
    OUT.mkdir(parents=True,exist_ok=True)
    MAPS.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE),load_ui=False)
    body=bpy.data.objects['RaccoonBody']
    mesh=body.data
    basis=np.array([v.co[:] for v in mesh.shape_keys.key_blocks['Basis'].data])
    states={k.name:np.array([v.co[:] for v in k.data]) for k in mesh.shape_keys.key_blocks}
    covers={p.index:(p.material_index,mesh.materials[p.material_index].name) for p in mesh.polygons if mesh.materials[p.material_index].name.startswith('BodyCover_')}
    chin_diagnostic(body)
    source=P.image_pixels(bpy.data.images['Tencent paint with blended eye sockets'])
    # A small source-map blur removes fine painted ridges, while retaining tuft islands.
    for _ in range(2):
        for axis in (0,1):
            source=(np.roll(source,-6,axis)+np.roll(source,-3,axis)+source+np.roll(source,3,axis)+np.roll(source,6,axis))/5
    head_index=next(i for i,m in enumerate(mesh.materials) if m.name=='RaccoonFace_PBR')
    selected={p.index for p in mesh.polygons if p.material_index==head_index or (p.material_index==0 and p.center.z>.751 and p.center.y<-.135 and abs(p.center.x)<.096)}
    mesh.uv_layers.remove(mesh.uv_layers[P.FACE_UV])
    mesh.uv_layers.active=mesh.uv_layers[0]
    P.MAPS=MAPS
    P.OUT=OUT
    P.paint=approved_paint
    base,rough,atlas=P.bake_face(body,source,selected)
    P.pbr(mesh.materials[head_index],base,P.FACE_UV,.74,rough)
    for polygon in mesh.polygons:
        if polygon.index in selected:
            polygon.material_index=head_index
    teeth={}
    for name,vertical in [('UpperTeeth',.0028),('LowerTeeth',-.0028)]:
        obj=bpy.data.objects[name]
        offset=Vector((0.,.0045,vertical))
        for key in obj.data.shape_keys.key_blocks:
            for entry in key.data:
                entry.co+=offset
        for v in obj.data.vertices:
            v.co+=offset
        # Smile reveal is controlled. Neutral remains completely behind the lips.
        smile=obj.data.shape_keys.key_blocks['MouthSmile']
        for entry in smile.data:
            entry.co.z+= -.0015 if name=='UpperTeeth' else .0010
        teeth[name]={'all_states_offset_m':list(offset),'extra_smile_z_m':-.0015 if name=='UpperTeeth' else .0010}
        obj.data.update()
    for name,points in states.items():
        if not np.array_equal(points,np.array([v.co[:] for v in mesh.shape_keys.key_blocks[name].data])):
            raise RuntimeError('A body face state changed.')
    if not np.array_equal(basis,np.array([v.co[:] for v in mesh.vertices])):
        raise RuntimeError('The accepted body Basis changed.')
    if any((mesh.polygons[i].material_index,mesh.materials[mesh.polygons[i].material_index].name)!=record for i,record in covers.items()):
        raise RuntimeError('A BodyCover assignment changed.')
    bpy.context.view_layer.update()
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(TARGET))
    shutil.copy2(TARGET,WORKING)
    report={'source':str(SOURCE),'source_sha256':EXPECTED,'version':str(TARGET),'sha256':digest(TARGET),'source_unchanged':digest(SOURCE)==EXPECTED,
            'method':'Derived tested C06 source palette and exact review fields. Source detail softened. Broad forehead, eyelid and ear cleanup retained.',
            'all_body_states_exact_to_v01':True,'all_BodyCover_assignments_exact':len(covers),'chin_atlas_faces_added':len(selected)-4164,
            'atlas':atlas,'teeth':teeth,'maps':[{'file':p.name,'sha256':digest(p)} for p in MAPS.glob('*.png')]}
    (OUT/'build-report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('FINISHED_FACE_V02_SAVED '+json.dumps(report),flush=True)


def render():
    review=P.load_review()
    bpy.ops.wm.open_mainfile(filepath=str(TARGET),load_ui=False)
    review.neutral()
    review.bare()
    scene,_=review.setup(True)
    scene.view_settings.exposure=-1.38
    scene.camera=bpy.data.objects['V4 camera three-quarter']
    rows=[]
    for name,values in [('color-three-quarter',{}),('jaw-full',{'JawOpen':1.}),('smile-jaw',{'MouthSmile':1.,'JawOpen':.45})]:
        review.neutral()
        review.set_shapes(values)
        scene.render.filepath=str(OUT/(name+'.png'))
        bpy.ops.render.render(write_still=True)
        rows.append({'file':name+'.png','sha256':digest(OUT/(name+'.png')),'values':values})
        (OUT/'render-manifest.json').write_text(json.dumps({'source':str(TARGET),'sha256':digest(TARGET),'contract':review.CONTRACT,'exposure':-1.38,'renders':rows},indent=2)+'\n',encoding='utf-8')
    print('FINISHED_FACE_V02_FIRST_PROOF_COMPLETE '+digest(TARGET),flush=True)


if __name__=='__main__':
    build()
    render()
