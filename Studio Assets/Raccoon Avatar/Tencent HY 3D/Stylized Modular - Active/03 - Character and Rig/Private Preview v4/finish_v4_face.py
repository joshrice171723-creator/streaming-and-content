"""Finish C06 face paint and controls on a versioned derived asset.

Keep the accepted Basis, original UV layer, covered points, and gear.
Bake the face palette into a separate UV image. Keep PBR export explicit.
"""
import argparse
import hashlib
import importlib.util
import json
import math
import shutil
import struct
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Quaternion, Vector


BUILD = Path(__file__).absolute().parent
ACTIVE = BUILD.parents[1]
SOURCE = BUILD/'Raccoon - Face Proof Likeness 02.blend'
EXPECTED = 'cf5bd7d3970b052e6bdd4e87febbad69e39b2b3ce3b7e06afc94767f2a019c21'
WORKING = BUILD/'Raccoon - Finished Face.blend'
VERSION = BUILD/'Raccoon - Finished Face v01.blend'
REVIEW = ACTIVE/'05 - Review Previews'/'Private Preview v4'
OUT = REVIEW/'Finished Face v01'
MAPS = BUILD/'Finished Face Maps v01'
FACE_UV = 'Finished Face UV'
SIZE = 4096
PALETTE = {'charcoal':'51474B','mask':'17171B','cheek':'8E8989','muzzle':'C0C1BE'}
TONE_BANDS = ((0.,'111114'),(.21,'17171B'),(.29,'51474B'),(.41,'675F64'),(.55,'8E8989'),(.71,'C0C1BE'),(.91,'D1CECA'))
TAIL_SWAY = (.16,.22,.28)
TAIL_CURL = (.12,.20,.28)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def decode(a):
    return np.where(a<=.04045,a/12.92,((a+.055)/1.055)**2.4)


def encode(a):
    return np.where(a<=.0031308,a*12.92,1.055*np.maximum(a,0.)**(1/2.4)-.055)


def rgb(code):
    return decode(np.array([int(code[i:i+2],16)/255 for i in (0,2,4)]))


def smooth(low,high,a):
    t=np.clip((a-low)/(high-low),0.,1.)
    return t*t*(3-2*t)


def blend(a,b,t):
    return a*(1-t[...,None])+b*t[...,None]


def image_pixels(image):
    width,height=image.size
    raw=np.empty(width*height*4,dtype=np.float32)
    image.pixels.foreach_get(raw)
    return raw.reshape(height,width,4)


def create_image(name,values,path,data=False):
    h,w,_=values.shape
    image=bpy.data.images.new(name,width=w,height=h,alpha=True,float_buffer=False,is_data=data)
    image.colorspace_settings.name='Non-Color' if data else 'sRGB'
    image.pixels.foreach_set(np.asarray(values,dtype=np.float32).ravel())
    image.filepath_raw=str(path)
    image.file_format='PNG'
    image.save()
    image.pack()
    return image


def tone_map(source):
    colors=decode(source[...,:3])
    luminance=np.sum(colors*np.array((.2126,.7152,.0722)),axis=-1)
    levels=decode(np.array([band[0] for band in TONE_BANDS]))
    swatches=np.array([rgb(band[1]) for band in TONE_BANDS])
    output=np.stack([np.interp(luminance,levels,swatches[:,i]) for i in range(3)],axis=-1)
    return output


def sample(source,uv):
    h,w,_=source.shape
    x=np.clip(uv[...,0]*w-.5,0,w-1)
    y=np.clip(uv[...,1]*h-.5,0,h-1)
    lo_x,lo_y=x.astype(int),y.astype(int)
    hi_x,hi_y=np.minimum(lo_x+1,w-1),np.minimum(lo_y+1,h-1)
    fx,fy=(x-lo_x)[...,None],(y-lo_y)[...,None]
    return (source[lo_y,lo_x]*(1-fx)+source[lo_y,hi_x]*fx)*(1-fy)+(source[hi_y,lo_x]*(1-fx)+source[hi_y,hi_x]*fx)*fy


def paint(points,source_rgb,normals,eye_weight):
    x,y,z=np.moveaxis(points,-1,0)
    ax=np.abs(x-.0003)
    shape=points.shape[:-1]
    charcoal,mask,cheek,muzzle=(rgb(PALETTE[n]) for n in ('charcoal','mask','cheek','muzzle'))
    color=np.broadcast_to(charcoal,points.shape).copy()
    # Broad values replace the painted fur ridges. Geometry supplies the clumps.
    color*= (.96+.055*smooth(.84,1.07,z))[...,None]
    front=1-smooth(-.045,.095,y)
    cheek_area=smooth(.084,.143,ax)*smooth(.788,.826,z)*(1-smooth(.964,1.003,z))*front
    color=blend(color,cheek,cheek_area*.93)
    # The mask has a curved upper edge and a swept outer edge.
    mask_center=.891-np.maximum(0,ax-.082)*.33
    region=((ax-.066)/.075)**2+((z-mask_center)/.057)**2
    mask_amount=(1-smooth(.80,1.035,region))*smooth(.019,.037,ax)
    mask_amount*=(1-smooth(-.071,-.025,y))*(1-smooth(.923,.938,z))
    color=blend(color,mask,mask_amount)
    # Use one clean pale muzzle and chin. No source seam is sampled here.
    muzzle_region=(ax/.086)**2+((z-.821)/.052)**2
    muzzle_amount=(1-smooth(.65,1.07,muzzle_region))*(1-smooth(-.155,-.112,y))
    color=blend(color,muzzle,muzzle_amount)
    # Preserve the source's eyebrow tuft placement, with a clean broad value.
    source_luma=np.sum(decode(source_rgb)*np.array((.2126,.7152,.0722)),axis=-1)
    brow=smooth(.923,.935,z)*(1-smooth(.955,.976,z))*(1-smooth(.093,.12,ax))*smooth(.012,.025,ax)
    brow*=(1-smooth(-.087,-.045,y))*smooth(.20,.40,source_luma)
    color=blend(color,muzzle,brow*.93)
    # Moving eyelid and inner return faces use the same mask value.
    color=blend(color,mask,np.clip(eye_weight,0.,1.))
    # Thin pale ear edges surround a dark interior. Keep distinct inner tufts.
    ear_shape=((ax-.122)/.045)**2+((z-1.040)/.073)**2
    ear_front=smooth(.965,.993,z)*(1-smooth(.012,.063,y))*smooth(.075,.094,ax)
    color=blend(color,cheek,ear_front*.90)
    ear_inside=(1-smooth(.63,.86,ear_shape))*ear_front*smooth(.05,.30,-normals[...,1])
    color=blend(color,mask,ear_inside)
    tuft=ear_inside*smooth(.25,.43,source_luma)*(1-smooth(1.037,1.066,z))
    color=blend(color,cheek,tuft*.74)
    # Blend into the retained torso palette below the head.
    if np.any(z<.809):
        source_tone=tone_map(np.concatenate((source_rgb,np.ones((*shape,1))),axis=-1))
        color=blend(source_tone,color,smooth(.780,.809,z))
    rough=np.full(shape,.73)
    rough=rough*(1-mask_amount)+.80*mask_amount
    rough=rough*(1-muzzle_amount)+.70*muzzle_amount
    rough=rough*(1-ear_inside)+.84*ear_inside
    rough=rough*(1-eye_weight)+.80*eye_weight
    return color,rough


def pbr(mat,image,uv_name,roughness=.73,rough_image=None,normal=None):
    mat.use_nodes=True
    nodes,links=mat.node_tree.nodes,mat.node_tree.links
    nodes.clear()
    shader=nodes.new('ShaderNodeBsdfPrincipled')
    output=nodes.new('ShaderNodeOutputMaterial')
    links.new(shader.outputs['BSDF'],output.inputs['Surface'])
    shader.inputs['Roughness'].default_value=roughness
    shader.inputs['Metallic'].default_value=0.
    shader.inputs['Specular IOR Level'].default_value=.25
    uv=nodes.new('ShaderNodeUVMap')
    uv.uv_map=uv_name
    texture=nodes.new('ShaderNodeTexImage')
    texture.image=image
    texture.interpolation='Linear'
    links.new(uv.outputs['UV'],texture.inputs['Vector'])
    links.new(texture.outputs['Color'],shader.inputs['Base Color'])
    if rough_image:
        tex=nodes.new('ShaderNodeTexImage')
        tex.image=rough_image
        links.new(uv.outputs['UV'],tex.inputs['Vector'])
        separate=nodes.new('ShaderNodeSeparateColor')
        links.new(tex.outputs['Color'],separate.inputs[0])
        links.new(separate.outputs['Green'],shader.inputs['Roughness'])
    if normal:
        tex=nodes.new('ShaderNodeTexImage')
        tex.image=normal
        links.new(uv.outputs['UV'],tex.inputs['Vector'])
        mapping=nodes.new('ShaderNodeNormalMap')
        mapping.inputs['Strength'].default_value=.08
        links.new(tex.outputs['Color'],mapping.inputs['Color'])
        links.new(mapping.outputs['Normal'],shader.inputs['Normal'])
    return shader


def dilate(colors,rough,covered,iterations=14):
    for _ in range(iterations):
        count=np.zeros(covered.shape,dtype=np.float32)
        total=np.zeros_like(colors)
        total_rough=np.zeros_like(rough)
        for axis,direction in ((0,1),(0,-1),(1,1),(1,-1)):
            mask=np.roll(covered,direction,axis)
            count+=mask
            total+=np.roll(colors,direction,axis)*mask[...,None]
            total_rough+=np.roll(rough,direction,axis)*mask
        added=(~covered)&(count>0)
        colors[added]=total[added]/count[added,None]
        rough[added]=total_rough[added]/count[added]
        covered|=added


def bake_face(body,source,selected):
    mesh=body.data
    original_uv=mesh.uv_layers.active
    original_uv_name=original_uv.name
    before=np.array([v.uv[:] for v in original_uv.data])
    face_uv=mesh.uv_layers.new(name=FACE_UV)
    # Separate padded charts prevent projected eye-return surfaces from overlapping.
    cells=math.ceil(math.sqrt(len(selected)))
    for number,pid in enumerate(sorted(selected)):
        polygon=mesh.polygons[pid]
        left=(number%cells)/cells+4/SIZE
        low=(number//cells)/cells+4/SIZE
        width=1/cells-8/SIZE
        n=len(polygon.loop_indices)
        if n==3:
            chart=((0.,0.),(1.,0.),(.5,1.))
        elif n==4:
            chart=((0.,0.),(1.,0.),(1.,1.),(0.,1.))
        else:
            chart=[(.5+.49*math.cos(math.tau*i/n),.5+.49*math.sin(math.tau*i/n)) for i in range(n)]
        for loop,point in zip(polygon.loop_indices,chart):
            face_uv.data[loop].uv=(left+width*point[0],low+width*point[1])
    original_uv=mesh.uv_layers[original_uv_name]
    face_uv=mesh.uv_layers[FACE_UV]
    if not np.array_equal(before,np.array([v.uv[:] for v in mesh.uv_layers[original_uv_name].data])):
        raise RuntimeError('The source UV layer changed.')
    mesh.calc_loop_triangles()
    colors=np.broadcast_to(rgb(PALETTE['charcoal']),(SIZE,SIZE,3)).astype(np.float32).copy()
    rough=np.full((SIZE,SIZE),.73,dtype=np.float32)
    covered=np.zeros((SIZE,SIZE),dtype=bool)
    occupancy=np.zeros((SIZE,SIZE),dtype=np.uint8)
    owners=np.full((SIZE,SIZE),-1,dtype=np.int32)
    interior=np.zeros((SIZE,SIZE),dtype=bool)
    eye_ids=set(range(8581,9349))|set(range(10230,len(mesh.vertices)))
    count=0
    for tri in mesh.loop_triangles:
        if tri.polygon_index not in selected:
            continue
        uv=np.array([face_uv.data[i].uv[:] for i in tri.loops])*(SIZE,SIZE)
        left,low=np.maximum(0,np.floor(uv.min(axis=0)).astype(int))
        right,high=np.minimum((SIZE,SIZE),np.ceil(uv.max(axis=0)).astype(int))
        if right<=left or high<=low:
            continue
        a,b,c=uv
        ab,ac=b-a,c-a
        cross=ab[0]*ac[1]-ab[1]*ac[0]
        if abs(cross)<.001:
            continue
        xx,yy=np.meshgrid(np.arange(left,right)+.5-a[0],np.arange(low,high)+.5-a[1])
        u=(xx*ac[1]-yy*ac[0])/cross
        v=(ab[0]*yy-ab[1]*xx)/cross
        inside=(u>=0)&(v>=0)&(u+v<=1)
        strict=(u>1e-7)&(v>1e-7)&(u+v<1-1e-7)
        if not np.any(inside):
            continue
        positions=np.array([mesh.vertices[i].co[:] for i in tri.vertices])
        points=positions[0]+(positions[1]-positions[0])*u[...,None]+(positions[2]-positions[0])*v[...,None]
        eye=np.array([1. if i in eye_ids else 0. for i in tri.vertices])
        eye_weight=eye[0]+(eye[1]-eye[0])*u+(eye[2]-eye[0])*v
        if np.all(eye==1):
            painted=np.broadcast_to(rgb(PALETTE['mask']),points.shape)
            r=np.full(u.shape,.80)
        else:
            source_uv=np.array([original_uv.data[i].uv[:] for i in tri.loops])
            texcoord=source_uv[0]+(source_uv[1]-source_uv[0])*u[...,None]+(source_uv[2]-source_uv[0])*v[...,None]
            source_rgb=sample(source,texcoord)[...,:3]
            normals=np.array([mesh.vertices[i].normal[:] for i in tri.vertices])
            normal=normals[0]+(normals[1]-normals[0])*u[...,None]+(normals[2]-normals[0])*v[...,None]
            painted,r=paint(points,source_rgb,normal,eye_weight)
        colors[low:high,left:right][inside]=painted[inside]
        rough[low:high,left:right][inside]=r[inside]
        covered[low:high,left:right]|=inside
        previous=owners[low:high,left:right]
        conflict=strict&interior[low:high,left:right]&(previous>=0)&(previous!=tri.polygon_index)
        occupancy[low:high,left:right][conflict]=1
        previous[inside]=tri.polygon_index
        interior[low:high,left:right][inside]=strict[inside]
        count+=1
    actual=int(np.count_nonzero(covered))
    overlaps=int(np.count_nonzero(occupancy))
    print('FACE_ATLAS_DIAGNOSTIC '+json.dumps({'selected_faces':len(selected),'rasterized_triangles':count,'covered_pixels':actual,'overlap_pixels':overlaps,'coverage':actual/(SIZE*SIZE)}),flush=True)
    if actual<SIZE*SIZE*.10:
        raise RuntimeError('The new face atlas has too little coverage.')
    if overlaps>max(200,actual*.002):
        raise RuntimeError('The face atlas has overlapping interiors: '+str(overlaps))
    dilate(colors,rough,covered)
    rgba=np.ones((SIZE,SIZE,4),dtype=np.float32)
    rgba[...,:3]=encode(np.clip(colors,0.,1.))
    base=create_image('Raccoon finished face BaseColor 4K',rgba,MAPS/'Raccoon Face BaseColor.png')
    rgba[...,:3]=rough[...,None]
    rough_image=create_image('Raccoon finished face Roughness 4K',rgba,MAPS/'Raccoon Face Roughness.png',True)
    mesh.uv_layers.active=mesh.uv_layers[original_uv_name]
    mesh.uv_layers[original_uv_name].active_render=True
    return base,rough_image,{'method':'separate padded polygon charts','face_triangles':count,'atlas_size':[SIZE,SIZE],'interior_coverage_pixels':actual,'overlap_pixels':overlaps,'source_uv_unchanged':True}


def constant_material(name,code,rough=.55):
    mat=bpy.data.materials.new(name)
    mat.use_nodes=True
    shader=mat.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value=(*rgb(code),1.)
    shader.inputs['Roughness'].default_value=rough
    return mat


def skin(obj,rig):
    group=obj.vertex_groups.new(name='Head')
    group.add(list(range(len(obj.data.vertices))),1.,'REPLACE')
    obj.parent=rig
    modifier=obj.modifiers.new('Raccoon skin','ARMATURE')
    modifier.object=rig
    modifier.use_deform_preserve_volume=True


def mouth_finish(body,rig):
    mesh=body.data
    keys=mesh.shape_keys.key_blocks
    basis=np.array([v.co[:] for v in keys['Basis'].data])
    rim=list(body['V4 mouth rim'])
    count=len(rim)
    start=min(rim)-6*count
    extras=np.zeros_like(basis)
    for column,i in enumerate(rim):
        theta=math.tau*column/count
        upper=max(0.,math.sin(theta))
        lower=max(0.,-math.sin(theta))
        near=max(0.,-math.cos(theta))**3
        extra=np.array((-.0007*near,-.0003*upper,.0018*upper-.0009*lower+.0012*near))
        for row,t in enumerate((.12,.28,.45,.62,.80,.94,1.)):
            extras[start+row*count+column]=extra*t
        for row,motion in enumerate((.98,.88,.58,.22)):
            extras[max(rim)+1+row*count+column]=extra*motion
    smile=keys['MouthSmile']
    for i,extra in enumerate(extras):
        if np.any(extra):
            smile.data[i].co+=Vector(extra)
    tooth=constant_material('Raccoon teeth ivory','B9B3A5',.43)
    reports={}
    for lower in (False,True):
        pieces=[]
        xs=(-.034,-.023,-.013,-.0045,.0045,.013,.023,.034) if not lower else (-.025,-.015,-.005,.005,.015,.025)
        for n,x in enumerate(xs):
            candidates=[i for i in rim if (basis[i,2] < .801+.0148*(abs(basis[i,0])/.060)**1.65) == lower]
            nearest=min(candidates,key=lambda i:abs(basis[i,0]-x))
            p=basis[nearest].copy()
            p[0]=x
            p[1]+=.0058 if not lower else .0062
            p[2]+= -.0015 if not lower else .0017
            height=.0046 if n in (0,len(xs)-1) and not lower else .0034 if not lower else .0028
            width=.0067 if abs(x)<.02 else .0060
            bpy.ops.mesh.primitive_cube_add(size=1,location=p)
            obj=bpy.context.object
            obj.scale=(width,.0027,height)
            bpy.ops.object.transform_apply(location=True,rotation=True,scale=True)
            bevel=obj.modifiers.new('Soft tooth edges','BEVEL')
            bevel.width=.00055
            bevel.segments=3
            bpy.context.view_layer.objects.active=obj
            bpy.ops.object.modifier_apply(modifier=bevel.name)
            pieces.append((obj,nearest))
        vertices,faces,bindings=[],[],[]
        for obj,nearest in pieces:
            offset=len(vertices)
            vertices.extend([v.co.copy() for v in obj.data.vertices])
            bindings.extend([nearest]*len(obj.data.vertices))
            faces.extend([[offset+i for i in p.vertices] for p in obj.data.polygons])
            bpy.data.objects.remove(obj,do_unlink=True)
        data=bpy.data.meshes.new('Lower dental row' if lower else 'Upper dental row')
        data.from_pydata(vertices,[],faces)
        data.update()
        obj=bpy.data.objects.new('LowerTeeth' if lower else 'UpperTeeth',data)
        bpy.context.collection.objects.link(obj)
        data.materials.append(tooth)
        for p in data.polygons:
            p.use_smooth=True
        obj.shape_key_add(name='Basis')
        for name in ('JawOpen','MouthSmile'):
            key=obj.shape_key_add(name=name)
            for i,(entry,nearest) in enumerate(zip(key.data,bindings)):
                delta=keys[name].data[nearest].co-keys['Basis'].data[nearest].co
                if name=='JawOpen' and not lower:
                    delta=Vector()
                entry.co=vertices[i]+delta*(1. if name=='JawOpen' else .55)
            key.value=0.
        skin(obj,rig)
        reports[obj.name]={'teeth':len(xs),'shapes':['JawOpen','MouthSmile'],'jaw_motion':'exact nearest lower lip differential' if lower else 'fixed to Head','saved_values':[0.,0.]}
    return reports


def tail_controls(rig):
    for name,description in [('TailSway','Tail side motion. Range -1 to 1.'),('TailCurl','Tail curl. Range -1 to 1.')]:
        rig[name]=0.
        rig.id_properties_ui(name).update(min=-1.,max=1.,soft_min=-1.,soft_max=1.,description=description)
    for n in range(3):
        bone=rig.pose.bones['Tail_'+str(n+1)]
        bone.rotation_mode='XYZ'
        bone.rotation_euler=(0.,0.,0.)
        for index,prop,coefficient in ((2,'TailSway',TAIL_SWAY[n]),(0,'TailCurl',TAIL_CURL[n])):
            driver=bone.driver_add('rotation_euler',index).driver
            driver.expression='control*'+str(coefficient)
            var=driver.variables.new()
            var.name='control'
            var.targets[0].id=rig
            var.targets[0].data_path='["'+prop+'"]'


def snapshot_gear(objects):
    return {o.name:{'matrix':[list(row) for row in o.matrix_world],'parent':o.parent.name if o.parent else None,'parent_bone':o.parent_bone,'vertices':hashlib.sha256(np.array([v.co[:] for v in o.data.vertices],dtype=np.float32).tobytes()).hexdigest(),'weights':str([[(g.group,g.weight) for g in v.groups] for v in o.data.vertices])} for o in objects}


def build():
    if VERSION.exists() or WORKING.exists():
        raise RuntimeError('Finished Face v01 exists. Use a new versioned target.')
    if digest(SOURCE)!=EXPECTED:
        raise RuntimeError('The approved C06 source changed.')
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE),load_ui=False)
    body,rig=bpy.data.objects['RaccoonBody'],bpy.data.objects['RaccoonRig']
    mesh=body.data
    basis=np.array([v.co[:] for v in mesh.shape_keys.key_blocks['Basis'].data])
    masks=json.loads((ACTIVE/'04 - Wardrobe and Props'/'Wardrobe - Final Fit'/'garment-body-coverage.json').read_text(encoding='utf-8-sig'))
    protected=sorted(set().union(*masks['garments'].values()))
    covered={p.index:(p.material_index,mesh.materials[p.material_index].name) for p in mesh.polygons if mesh.materials[p.material_index].name.startswith('BodyCover_')}
    gear=[o for o in bpy.context.scene.objects if o.type=='MESH' and o.name in ('Hoodie','Crewneck','Vest','CargoPants','Gloves','Goggles','Headset_Teal','Headset_B')]
    gear_before=snapshot_gear(gear)
    mask_before=[(m.name,m.vertex_group,m.invert_vertex_group) for m in body.modifiers if m.type=='MASK']
    bone_before=[(b.name,tuple(b.head_local),tuple(b.tail_local),b.parent.name if b.parent else None) for b in rig.data.bones]
    uv_name=mesh.uv_layers.active.name
    source_image=mesh.materials[0].node_tree.nodes['Image Texture'].image
    original_images=[(i.name,list(i.size)) for i in bpy.data.images]
    source_image.use_fake_user=True
    source=image_pixels(source_image)
    MAPS.mkdir(parents=True,exist_ok=True)
    OUT.mkdir(parents=True,exist_ok=True)
    torso_path=MAPS/'Raccoon Body BaseColor.png'
    if torso_path.exists():
        torso=bpy.data.images.load(str(torso_path),check_existing=False)
        torso.name='Raccoon retained Tencent palette BaseColor 4K'
        torso.pack()
    else:
        torso_values=source.copy()
        torso_values[...,:3]=encode(tone_map(source))
        torso=create_image('Raccoon retained Tencent palette BaseColor 4K',torso_values,torso_path)
    selected={p.index for p in mesh.polygons if p.material_index==0 and min(mesh.vertices[i].co.z for i in p.vertices)>.776}
    face_base,face_rough,atlas=bake_face(body,source,selected)
    normal=next((i for i in bpy.data.images if i.name.startswith('texture_pbr_20250901_normal')),None)
    for mat in mesh.materials:
        if mat.name=='Tencent fur' or mat.name.startswith('BodyCover_'):
            pbr(mat,torso,uv_name,.76,normal=normal)
    head=bpy.data.materials.new('RaccoonFace_PBR')
    pbr(head,face_base,FACE_UV,.73,face_rough)
    mesh.materials.append(head)
    head_index=len(mesh.materials)-1
    for p in mesh.polygons:
        if p.index in selected:
            p.material_index=head_index
    teeth=mouth_finish(body,rig)
    tail_controls(rig)
    for obj in bpy.context.scene.objects:
        if obj.type=='MESH' and obj.data.shape_keys:
            for key in list(obj.data.shape_keys.key_blocks)[1:]:
                key.value=0.
    bpy.context.view_layer.update()
    if not np.array_equal(basis,np.array([v.co[:] for v in mesh.shape_keys.key_blocks['Basis'].data])):
        raise RuntimeError('The accepted Basis silhouette changed.')
    for key in mesh.shape_keys.key_blocks:
        if key.name!='MouthSmile' and not np.array_equal(np.array([v.co[:] for v in key.data])[protected],basis[protected]):
            raise RuntimeError('A protected body coordinate changed.')
    if any((p.material_index,mesh.materials[p.material_index].name)!=covered[p.index] for p in mesh.polygons if p.index in covered):
        raise RuntimeError('A BodyCover name or polygon assignment changed.')
    if snapshot_gear(gear)!=gear_before:
        raise RuntimeError('A wardrobe or gear object changed.')
    if mask_before!=[(m.name,m.vertex_group,m.invert_vertex_group) for m in body.modifiers if m.type=='MASK']:
        raise RuntimeError('A mask modifier changed.')
    if bone_before!=[(b.name,tuple(b.head_local),tuple(b.tail_local),b.parent.name if b.parent else None) for b in rig.data.bones] or len(rig.data.bones)!=25:
        raise RuntimeError('The shared skeleton changed.')
    for side in ('L','R'):
        driver=mesh.shape_keys.animation_data.drivers.find('key_blocks["BlinkArc_'+side+'"].value')
        if driver is None or driver.driver.expression!='4*b*(1-b)':
            raise RuntimeError('A BlinkArc driver changed.')
    body['Finished Face source']=EXPECTED
    body['Finished Face maps']='Packed UV image PBR. Original Tencent UV and source maps retained.'
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(WORKING))
    shutil.copy2(WORKING,VERSION)
    report={'source':str(SOURCE),'source_sha256':EXPECTED,'working':str(WORKING),'version':str(VERSION),'sha256':digest(VERSION),'source_unchanged':digest(SOURCE)==EXPECTED,
            'basis_exact':len(basis),'covered_body_points':len(protected),'BodyCover_material_assignments_exact':len(covered),'wardrobe_and_gear_exact':list(gear_before),'bones':25,
            'atlas':atlas,'palette':PALETTE,'original_images_retained':original_images,'maps':[{'file':p.name,'sha256':digest(p)} for p in MAPS.glob('*.png')],
            'teeth':teeth,'runtime':{'body_morphs':['Blink_L','Blink_R','BlinkArc_L','BlinkArc_R','JawOpen','MouthSmile'],'BlinkArc':'4*b*(1-b) from each smoothed Blink value','synchronized_morphs':{'UpperTeeth':['JawOpen','MouthSmile'],'LowerTeeth':['JawOpen','MouthSmile']},
                       'gaze_bones':['Eye_L','Eye_R'],'gaze_axes':'Existing local Y yaw and local X pitch, unchanged.','tail':{'props':{'TailSway':[-1,1],'TailCurl':[-1,1]},'bones':['Tail_1','Tail_2','Tail_3'],'local_Z_radians_per_sway':TAIL_SWAY,'local_X_radians_per_curl':TAIL_CURL,'neutral':0}}}
    (OUT/'build-report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('FINISHED_FACE_SAVED '+json.dumps(report),flush=True)


def load_review():
    spec=importlib.util.spec_from_file_location('finished_face_review',REVIEW/'render_v4_audit.py')
    review=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(review)
    return review


def render():
    review=load_review()
    bpy.ops.wm.open_mainfile(filepath=str(VERSION),load_ui=False)
    review.neutral()
    review.bare()
    scene,gray=review.setup(True)
    scene.view_settings.exposure=-1.38
    records=[]
    fixtures=[('color-three-quarter','three-quarter',{},None),('left-wink','three-quarter',{'Blink_L':1.},None),('full-blink','three-quarter',{'Blink_L':1.,'Blink_R':1.},None),
              ('gaze-left','three-quarter',{},15),('gaze-right','three-quarter',{},-15),('jaw-full','three-quarter',{'JawOpen':1.},None),
              ('smile-jaw','three-quarter',{'MouthSmile':1.,'JawOpen':.45},None),('color-profile','profile',{},None)]
    for name,camera,values,gaze in fixtures:
        review.neutral()
        review.set_shapes(values)
        if gaze is not None:
            review.set_gaze(gaze)
        scene.camera=bpy.data.objects['V4 camera '+camera]
        path=OUT/(name+'.png')
        scene.render.filepath=str(path)
        bpy.ops.render.render(write_still=True)
        records.append({'file':path.name,'sha256':digest(path),'camera':camera,'shapes':values,'gaze':gaze})
        (OUT/'render-manifest.json').write_text(json.dumps({'source':str(VERSION),'sha256':digest(VERSION),'contract':review.CONTRACT,'exposure':-1.38,'renders':records},indent=2)+'\n',encoding='utf-8')
    print('FINISHED_FACE_PROOF_COMPLETE '+digest(VERSION),flush=True)


def export_check():
    bpy.ops.wm.open_mainfile(filepath=str(VERSION),load_ui=False)
    bpy.ops.object.select_all(action='DESELECT')
    names=['RaccoonRig','RaccoonBody','Eyeball_L','Eyeball_R','Nose','Whiskers','UpperTeeth','LowerTeeth']
    for name in names:
        obj=bpy.data.objects[name]
        obj.hide_set(False)
        obj.hide_viewport=False
        obj.select_set(True)
    path=OUT/'Raccoon - Finished Face QA v01.glb'
    bpy.ops.export_scene.gltf(filepath=str(path),export_format='GLB',use_selection=True,export_yup=True,export_skins=True,export_morph=True,export_animations=False,export_apply=False,export_extras=True)
    data=path.read_bytes()
    length,kind=struct.unpack_from('<II',data,12)
    document=json.loads(data[20:20+length].decode().rstrip('\0 '))
    report={'file':str(path),'sha256':digest(path),'skins':[(s.get('name'),len(s['joints'])) for s in document.get('skins',[])],
            'images':[i.get('name') for i in document.get('images',[])],'materials':[m['name'] for m in document.get('materials',[])],
            'morphs':{m.get('name'):m.get('extras',{}).get('targetNames',[]) for m in document.get('meshes',[])},
            'body_face_uses_image':any(m.get('name')=='RaccoonFace_PBR' and 'baseColorTexture' in m.get('pbrMetallicRoughness',{}) for m in document.get('materials',[]))}
    if not report['body_face_uses_image'] or not any(joints==25 for _,joints in report['skins']):
        raise RuntimeError('The diagnostic GLB missed a required texture or skeleton.')
    (OUT/'glb-check.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('FINISHED_FACE_GLB_CHECK '+json.dumps(report),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--render',action='store_true')
    parser.add_argument('--render-only',action='store_true')
    parser.add_argument('--export-only',action='store_true')
    args=parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    if args.export_only:
        export_check()
    else:
        if not args.render_only:
            build()
        if args.render or args.render_only:
            render()
