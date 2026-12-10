"""Reference refinement from immutable V04. No remesh or rig replacement.

Review the first matched images before creating the immutable V05 file.
The face atlas uses large, per-chart nearest-edge color gutters.
"""
import hashlib
import importlib.util
import json
import math
import shutil
import time
from collections import defaultdict
from pathlib import Path

import bpy
import numpy as np
from mathutils import Quaternion,Vector

BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
SOURCE=BUILD/'Raccoon - Finished Face v04.blend'
EXPECTED='b1f63ef0a745d3723a46379e2c487f76015b93e6ceda855bc785de0e1fab0de6'
TARGET=BUILD/'Raccoon - Finished Face v05.blend'
WORKING=BUILD/'Raccoon - Finished Face.blend'
REVIEW=ACTIVE/'05 - Review Previews'/'Private Preview v4'
OUT=REVIEW/'Reference Face v05'
MAPS=BUILD/'Finished Face Maps v05'
REFERENCE=ACTIVE/'01 - References'/'01_raccoon_crop.png'
REFERENCE_HASH='43eee279dde8fa268bf6b578f76acc0a7615efc5773c6eeccf7117bf4171d398'
GATE=OUT/'preview-reviewed.json'
SIZE=4096
PADDING=22
JAW_SCALE=.74
EYE_RADII=np.array((.028,.017464,.027))


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


P=load('v05_paint_helpers',BUILD/'finish_v4_face.py')
S=load('v05_snapshot_helpers',BUILD/'seat_v04_teeth.py')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def neutral():
    rig=bpy.data.objects['RaccoonRig']
    for bone in rig.pose.bones:
        if bone.rotation_mode=='QUATERNION':
            bone.rotation_quaternion=Quaternion()
        else:
            bone.rotation_euler=(0.,0.,0.)
    for obj in bpy.context.scene.objects:
        if obj.type=='MESH' and obj.data.shape_keys:
            for key in list(obj.data.shape_keys.key_blocks)[1:]:
                key.value=0.
    bpy.context.view_layer.update()


def style_delta(body,basis,protected):
    x,y,z=basis.T
    ax=np.abs(x-.0003)
    delta=np.zeros_like(basis)
    cheek=P.smooth(.108,.164,ax)*P.smooth(.791,.827,z)*(1-P.smooth(.941,.979,z))*(1-P.smooth(.105,.168,y))
    delta[:,1]+=.0048*cheek
    delta[:,2]-=.0038*cheek
    delta[:,0]-=np.sign(x-.0003)*.0012*cheek
    tip=P.smooth(.150,.201,ax)**1.2*P.smooth(.798,.831,z)*(1-P.smooth(.939,.973,z))
    delta[:,1]+=.0030*tip
    delta[:,2]-=.0030*tip
    # Lower the original pale ridge outside the preserved globe envelope.
    brow=np.exp(-((ax-.058)/.043)**2-((z-.946)/.021)**2)
    brow*=P.smooth(.929,.941,z)*(1-P.smooth(.968,.985,z))*(1-P.smooth(-.112,-.065,y))
    brow[np.arange(len(basis))>=8581]=0.
    delta[:,2]-=.0022*brow
    delta[:,0]-=np.sign(x-.0003)*.0016*brow
    # Fill the paired pads. Keep the generated nose cap and central nose intact.
    pads=np.exp(-((ax-.035)/.025)**2-((z-.833)/.024)**2)
    pads*=P.smooth(.814,.825,z)*(1-P.smooth(.853,.877,z))*(1-P.smooth(-.157,-.115,y))
    pads*=P.smooth(-.237,-.231,y)
    delta[:,0]+=np.sign(x-.0003)*.0025*pads
    delta[:,1]-=.0016*pads
    delta[:,2]+=.0008*pads
    # Small relief on the uncovered chest follows its existing sculpted patches.
    chest=np.zeros(len(basis))
    for cx,cz,rx,rz in ((0.,.781,.043,.023),(-.031,.748,.032,.022),(.031,.744,.032,.022),(0.,.713,.035,.024)):
        chest=np.maximum(chest,np.maximum(0.,1-((x-cx)/rx)**2-((z-cz)/rz)**2)**1.5)
    chest*=P.smooth(.664,.704,z)*(1-P.smooth(.794,.812,z))*(1-P.smooth(-.065,-.025,y))
    delta[:,1]-=.0015*chest
    delta[:,2]-=.0007*chest
    # Fair only tiny ear-rim jaggies. Keep each main ear tip.
    adjacency=defaultdict(list)
    for edge in body.data.edges:
        a,b=edge.vertices
        adjacency[a].append(b)
        adjacency[b].append(a)
    ear=P.smooth(.983,1.009,z)*(1-P.smooth(1.084,1.105,z))*P.smooth(.065,.090,ax)*(1-P.smooth(.169,.185,ax))
    ear[np.arange(len(basis))>=8581]=0.
    points=basis+delta
    for _ in range(3):
        start=points.copy()
        for i in np.flatnonzero(ear>.01):
            if i in protected or not adjacency[i]:
                continue
            move=(np.mean(start[adjacency[i]],axis=0)-start[i])*.12*ear[i]
            length=np.linalg.norm(move)
            if length>.00035:
                move*=.00035/length
            points[i]+=move
    delta=points-basis
    delta[list(protected)]=0.
    # Preserve all moving socket and return coordinates exactly.
    delta[8581:9349]=0.
    delta[10230:]=0.
    return delta,{'cheek_max_m':float(np.max(cheek)),'brow_max_m':float(np.max(brow)),'pad_max_m':float(np.max(pads)),
                  'changed_vertices':int(np.count_nonzero(np.linalg.norm(delta,axis=1)>1e-8)),
                  'max_delta_xyz_m':np.max(np.abs(delta),axis=0).tolist()}


def eyes():
    report={}
    for side in ('L','R'):
        obj=bpy.data.objects['Eyeball_'+side]
        center=np.array(bpy.data.objects['RaccoonRig'].data.bones['Eye_'+side].head_local[:])+np.array((0.,.0035,0.))
        original=np.array([v.co[:] for v in obj.data.vertices])
        angles=np.arccos(np.clip(-(original[:,1]-center[1])/EYE_RADII[1],-1.,1.))
        pupil=float(np.median(angles[2*64:3*64]))
        iris=float(np.median(angles[7*64:8*64]))
        anchor=float(np.median(angles[10*64:11*64]))
        pupil_new=math.asin(min(.9999,1.18*math.sin(pupil)))
        iris_new=math.asin(min(.9999,1.13*math.sin(iris)))
        mapped=np.interp(angles,[0.,pupil,iris,anchor,math.pi],[0.,pupil_new,iris_new,anchor,math.pi])
        for vertex,p,angle in zip(obj.data.vertices,original,mapped):
            phi=math.atan2((p[2]-center[2])/EYE_RADII[2],(p[0]-center[0])/EYE_RADII[0])
            vertex.co=center+np.array((EYE_RADII[0]*math.sin(angle)*math.cos(phi),-EYE_RADII[1]*math.cos(angle),EYE_RADII[2]*math.sin(angle)*math.sin(phi)))
        obj.data.update()
        implicit=np.sum(((np.array([v.co[:] for v in obj.data.vertices])-center)/EYE_RADII)**2,axis=1)
        inward=sum((face.center-Vector(center)).dot(face.normal)<-1e-9 for face in obj.data.polygons)
        if np.max(implicit)>1.00002 or inward:
            raise RuntimeError('The reparameterized globe changed its envelope or normals.')
        report[side]={'pupil_diameter_ratio':1.18,'iris_diameter_ratio':1.13,'topology_unchanged':True,'ellipsoid_max':float(np.max(implicit)),'inward_faces':inward}
    eye_colors={'V4 pupil':'070606','V4 inner iris':'3B2419','V4 amber iris':'5A3928','V4 iris rim':'100D0C'}
    for name in ('V4 pupil','V4 inner iris','V4 amber iris','V4 iris rim','V4 sclera'):
        shader=bpy.data.materials[name].node_tree.nodes.get('Principled BSDF')
        if name in eye_colors:
            shader.inputs['Base Color'].default_value=(*P.rgb(eye_colors[name]),1.)
        shader.inputs['Roughness'].default_value=.05
        shader.inputs['Coat Weight'].default_value=.38
        shader.inputs['Coat Roughness'].default_value=.04
    bpy.data.objects['Nose'].data.materials[0].node_tree.nodes.get('Principled BSDF').inputs['Roughness'].default_value=.20
    return report


def triangle_mask(ax,z,vertices,feather=.0005):
    values=[]
    area=sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(vertices,vertices[1:]+vertices[:1]))
    sign=1 if area>0 else -1
    for a,b in zip(vertices,vertices[1:]+vertices[:1]):
        ex,ez=b[0]-a[0],b[1]-a[1]
        values.append(sign*(ex*(z-a[1])-ez*(ax-a[0]))/math.hypot(ex,ez))
    return P.smooth(-feather,feather,np.minimum.reduce(values))


def paint(points,source_rgb,normals,eye_weight):
    x,y,z=np.moveaxis(points,-1,0)
    ax=np.abs(x-.0003)
    charcoal,mask,cheek,muzzle=(P.rgb(P.PALETTE[n]) for n in ('charcoal','mask','cheek','muzzle'))
    # Start from the exact organic V04 marking, not a projected replacement.
    color=P.decode(source_rgb)
    swatches=np.array((charcoal,mask,cheek,muzzle))
    distance=np.sum((color[...,None,:]-swatches)**2,axis=-1)
    nearest=swatches[np.argmin(distance,axis=-1)]
    face=P.smooth(.788,.816,z)*(1-P.smooth(.967,.989,z))*(1-P.smooth(.015,.09,y))
    color=P.blend(color,nearest,.56*face)
    forehead=P.smooth(.939,.971,z)*(1-P.smooth(1.017,1.044,z))*(1-P.smooth(.115,.15,ax))*(1-P.smooth(.015,.09,y))
    color=P.blend(color,charcoal,.94*forehead)
    color=P.blend(color,mask,np.clip(eye_weight,0.,1.))
    chin=(1-P.smooth(.060,.086,ax))*P.smooth(.751,.774,z)*(1-P.smooth(.802,.821,z))*(1-P.smooth(-.166,-.125,y))
    color=P.blend(color,muzzle,chin)
    # Preserve the V04 bowl and curved rim. Its tiny flecks are filtered in source UV.
    ear_front=P.smooth(.980,.999,z)*(1-P.smooth(.012,.063,y))*P.smooth(.074,.088,ax)
    dark=1-P.smooth(.055,.10,np.sum(color*np.array((.2126,.7152,.0722)),axis=-1))
    color=P.blend(color,mask,ear_front*dark*.55)
    chest_window=P.smooth(.658,.694,z)*(1-P.smooth(.798,.816,z))*(1-P.smooth(-.062,-.025,y))
    chest=np.zeros_like(z)
    for cx,top,width,height in ((0.,.787,.048,.034),(-.031,.756,.037,.032),(.031,.751,.037,.032),(0.,.721,.037,.033)):
        chest=np.maximum(chest,triangle_mask(x,z,[(cx-width,top),(cx+width,top),(cx,top-height)],.00045))
    color=P.blend(color,charcoal,chest_window*.82)
    color=P.blend(color,muzzle,chest_window*chest*.91)
    return color


def bake(body,head_source,body_source,old_face_uv,old_head_faces,selected):
    mesh=body.data
    source_uv=mesh.uv_layers[0]
    before=np.array([v.uv[:] for v in source_uv.data])
    if mesh.uv_layers.get(P.FACE_UV):
        mesh.uv_layers.remove(mesh.uv_layers[P.FACE_UV])
    uv=mesh.uv_layers.new(name=P.FACE_UV)
    source_uv=mesh.uv_layers[0]
    cells=math.ceil(math.sqrt(len(selected)))
    boxes={}
    for number,pid in enumerate(sorted(selected)):
        left=int(number%cells*SIZE/cells)
        right=int((number%cells+1)*SIZE/cells)
        low=int(number//cells*SIZE/cells)
        high=int((number//cells+1)*SIZE/cells)
        boxes[pid]=(left,right,low,high)
        n=len(mesh.polygons[pid].loop_indices)
        chart=((0.,0.),(1.,0.),(.5,1.)) if n==3 else ((0.,0.),(1.,0.),(1.,1.),(0.,1.)) if n==4 else [(.5+.49*math.cos(math.tau*i/n),.5+.49*math.sin(math.tau*i/n)) for i in range(n)]
        for loop,p in zip(mesh.polygons[pid].loop_indices,chart):
            uv.data[loop].uv=((left+PADDING+(right-left-2*PADDING)*p[0])/SIZE,(low+PADDING+(high-low-2*PADDING)*p[1])/SIZE)
    mesh.calc_loop_triangles()
    triangles=defaultdict(list)
    for tri in mesh.loop_triangles:
        triangles[tri.polygon_index].append(tri)
    result=np.ones((SIZE,SIZE,4),dtype=np.float32)
    result[...,:3]=P.encode(P.rgb(P.PALETTE['charcoal']))
    eye_ids=set(range(8581,9349))|set(range(10230,len(mesh.vertices)))
    for number,pid in enumerate(sorted(selected)):
        poly=mesh.polygons[pid]
        left,right,low,high=boxes[pid]
        xx,yy=np.meshgrid(np.arange(left,right)+.5,np.arange(low,high)+.5)
        pixel=np.stack((xx,yy),axis=-1)
        points=np.zeros((*xx.shape,3)); texcoord=np.zeros((*xx.shape,2)); normal=np.zeros_like(points); eye=np.zeros_like(xx)
        distance=np.full(xx.shape,np.inf)
        loops=list(poly.loop_indices)
        corners=np.array([uv.data[i].uv[:] for i in loops])*SIZE
        positions=np.array([mesh.vertices[i].co[:] for i in poly.vertices])
        old_uv=old_face_uv[loops] if pid in old_head_faces else np.array([source_uv.data[i].uv[:] for i in loops])
        normals=np.array([mesh.vertices[i].normal[:] for i in poly.vertices])
        flags=np.array([float(i in eye_ids) for i in poly.vertices])
        # Every gutter pixel belongs to this chart's nearest visible edge.
        for i in range(len(loops)):
            j=(i+1)%len(loops)
            edge=corners[j]-corners[i]
            amount=np.clip(np.sum((pixel-corners[i])*edge,axis=-1)/np.dot(edge,edge),0.,1.)
            closest=corners[i]+amount[...,None]*edge
            d=np.sum((pixel-closest)**2,axis=-1)
            use=d<distance
            distance[use]=d[use]
            for values,target in ((positions,points),(old_uv,texcoord),(normals,normal)):
                interpolated=values[i]+(values[j]-values[i])*amount[...,None]
                target[use]=interpolated[use]
            eye[use]=(flags[i]+(flags[j]-flags[i])*amount)[use]
        for tri in triangles[pid]:
            corners_t=np.array([uv.data[i].uv[:] for i in tri.loops])*SIZE
            a,b,c=corners_t
            ab,ac=b-a,c-a
            cross=ab[0]*ac[1]-ab[1]*ac[0]
            if abs(cross)<1e-8:
                continue
            px,py=xx-a[0],yy-a[1]
            u=(px*ac[1]-py*ac[0])/cross
            v=(ab[0]*py-ab[1]*px)/cross
            inside=(u>=-1e-7)&(v>=-1e-7)&(u+v<=1+1e-7)
            old_tri_uv=old_face_uv[list(tri.loops)] if pid in old_head_faces else np.array([source_uv.data[i].uv[:] for i in tri.loops])
            for values,target in ((np.array([mesh.vertices[i].co[:] for i in tri.vertices]),points),(old_tri_uv,texcoord),(np.array([mesh.vertices[i].normal[:] for i in tri.vertices]),normal)):
                interpolated=values[0]+(values[1]-values[0])*u[...,None]+(values[2]-values[0])*v[...,None]
                target[inside]=interpolated[inside]
            f=np.array([float(i in eye_ids) for i in tri.vertices])
            eye[inside]=(f[0]+(f[1]-f[0])*u+(f[2]-f[0])*v)[inside]
        if np.all(eye>.9999):
            color=np.broadcast_to(P.rgb(P.PALETTE['mask']),points.shape)
        else:
            color=paint(points,P.sample(head_source if pid in old_head_faces else body_source,texcoord)[...,:3],normal,eye)
        result[low:high,left:right,:3]=P.encode(np.clip(color,0.,1.))
        if number%1000==0:
            print('V05_ATLAS_CHARTS '+str(number)+'/'+str(len(selected)),flush=True)
    base=P.create_image('Raccoon reference face BaseColor v05 4K',result,MAPS/'Raccoon Face BaseColor v05.png')
    result[...,:3]=.80
    rough=P.create_image('Raccoon reference face Roughness v05 4K',result,MAPS/'Raccoon Face Roughness v05.png',True)
    if not np.array_equal(before,np.array([v.uv[:] for v in mesh.uv_layers[0].data])):
        raise RuntimeError('The original Tencent UV changed.')
    mesh.uv_layers.active=mesh.uv_layers[0]
    mesh.uv_layers[0].active_render=True
    return base,rough,{'size':SIZE,'charts':len(selected),'cells_per_side':cells,'padding_px':PADDING,'minimum_cell_width_px':min(b[1]-b[0] for b in boxes.values()),
                       'gutters':'Every chart cell uses its own nearest visible edge color. No inter-chart averaging.','roughness':'Uniform .80, including all gutters.'}


def smile_refine(body):
    rim=list(body['V4 mouth rim'])
    count=len(rim)
    start=min(rim)-6*count
    key=body.data.shape_keys.key_blocks['MouthSmile']
    for column in range(count):
        theta=math.tau*column/count
        near=max(0.,-math.cos(theta))**2
        extra=Vector((-.0003*near,-.0002*near,.0008*near+.0005*max(0.,math.sin(theta))-.0002*max(0.,-math.sin(theta))))
        for row,w in enumerate((0.,.18,.38,.62,.80,.94,1.)):
            key.data[start+row*count+column].co+=extra*w
        for row,w in enumerate((.98,.88,.58,.22)):
            key.data[max(rim)+1+row*count+column].co+=extra*w
    for entry in bpy.data.objects['UpperTeeth'].data.shape_keys.key_blocks['MouthSmile'].data:
        entry.co+=Vector((0.,-.0015,-.0015))


def scale_jaw():
    for obj in bpy.context.scene.objects:
        if obj.type!='MESH' or not obj.data.shape_keys:
            continue
        keys=obj.data.shape_keys.key_blocks
        if 'JawOpen' not in keys:
            continue
        for base,target in zip(keys['Basis'].data,keys['JawOpen'].data):
            target.co=base.co+(target.co-base.co)*JAW_SCALE


def quick_blockout():
    review=load('v05_blockout_review',REVIEW/'render_v4_audit.py')
    world=bpy.context.scene.world
    scene,_=review.setup(True)
    scene.view_settings.exposure=-1.38
    neutral()
    review.set_shapes({'JawOpen':.32,'MouthSmile':.72})
    rig=bpy.data.objects['RaccoonRig']
    for side in ('L','R'):
        rig.pose.bones['Eye_'+side].rotation_quaternion=Quaternion((0.,1.,0.),math.radians(5))
    bpy.context.view_layer.update()
    scene.camera=bpy.data.objects['V4 camera three-quarter']
    scene.render.filepath=str(OUT/'blockout-three-quarter-02.png')
    bpy.ops.render.render(write_still=True)
    print('V05_BLOCKOUT_READY '+scene.render.filepath,flush=True)
    neutral()
    for obj in list(scene.objects):
        if obj.type in ('LIGHT','CAMERA'):
            data=obj.data
            bpy.data.objects.remove(obj,do_unlink=True)
            if data.users==0:
                if isinstance(data,bpy.types.Camera): bpy.data.cameras.remove(data)
                else: bpy.data.lights.remove(data)
    scene.world=world


def preview_and_gate(report):
    review=load('v05_preview_review',REVIEW/'render_v4_audit.py')
    world=bpy.context.scene.world
    scene,_=review.setup(True)
    scene.view_settings.exposure=-1.38
    images=[]
    fixtures=[('reference-three-quarter','three-quarter',.32,.72,5.)]
    for name,camera,jaw,smile,gaze in fixtures:
        neutral()
        review.set_shapes({'JawOpen':jaw,'MouthSmile':smile})
        for side in ('L','R'):
            bpy.data.objects['RaccoonRig'].pose.bones['Eye_'+side].rotation_quaternion=Quaternion((0.,1.,0.),math.radians(gaze))
        bpy.context.view_layer.update()
        scene.camera=bpy.data.objects['V4 camera '+camera]
        scene.render.filepath=str(OUT/(name+'.png'))
        bpy.ops.render.render(write_still=True)
        images.append({'file':name+'.png','sha256':digest(OUT/(name+'.png')),'camera':camera,'JawOpen':jaw,'MouthSmile':smile,'gaze_degrees':gaze})
        (OUT/'preview-manifest.json').write_text(json.dumps({'source':str(SOURCE),'source_sha256':EXPECTED,'reference_sha256':REFERENCE_HASH,'contract':review.CONTRACT,'exposure':-1.38,'images':images},indent=2)+'\n',encoding='utf-8')
    print('V05_PREVIEW_REVIEW_GATE '+str(GATE),flush=True)
    while not GATE.exists():
        time.sleep(1)
    accepted=json.loads(GATE.read_text(encoding='utf-8'))
    if accepted.get('reference_sha256')!=REFERENCE_HASH or accepted.get('proceed') is not True:
        raise RuntimeError('The source-reference review did not release V05.')
    neutral()
    for obj in list(scene.objects):
        if obj.type in ('LIGHT','CAMERA'):
            data=obj.data
            bpy.data.objects.remove(obj,do_unlink=True)
            if data.users==0:
                if isinstance(data,bpy.types.Camera): bpy.data.cameras.remove(data)
                else: bpy.data.lights.remove(data)
    scene.world=world
    report['reference_review']=accepted


def build():
    if TARGET.exists() or GATE.exists() or digest(SOURCE)!=EXPECTED or digest(REFERENCE)!=REFERENCE_HASH:
        raise RuntimeError('An input changed, V05 exists, or the review gate is stale.')
    OUT.mkdir(parents=True,exist_ok=True)
    MAPS.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE),load_ui=False)
    body,rig=bpy.data.objects['RaccoonBody'],bpy.data.objects['RaccoonRig']
    mesh=body.data
    original={k.name:np.array([v.co[:] for v in k.data]) for k in mesh.shape_keys.key_blocks}
    names=list(original)
    mask=json.loads((ACTIVE/'04 - Wardrobe and Props'/'Wardrobe - Final Fit'/'garment-body-coverage.json').read_text(encoding='utf-8-sig'))
    protected=set().union(*mask['garments'].values())
    garment_names=('Hoodie','Crewneck','Vest','CargoPants','Gloves','Goggles','Headset_Teal','Headset_B')
    garment_signatures={name:S.signature(bpy.data.objects[name]) for name in garment_names}
    bone_data=[(b.name,tuple(b.head_local),tuple(b.tail_local),b.parent.name if b.parent else None) for b in rig.data.bones]
    weights=[[(g.group,g.weight) for g in v.groups] for v in mesh.vertices]
    topology=[list(p.vertices) for p in mesh.polygons]
    covers={p.index:(p.material_index,mesh.materials[p.material_index].name) for p in mesh.polygons if mesh.materials[p.material_index] and mesh.materials[p.material_index].name.startswith('BodyCover_')}
    delta,geometry=style_delta(body,original['Basis'],protected)
    for name,points in original.items():
        for entry,p in zip(mesh.shape_keys.key_blocks[name].data,points+delta):
            entry.co=p
    for vertex,p in zip(mesh.vertices,original['Basis']+delta):
        vertex.co=p
    mesh.update()
    eye_report=eyes()
    smile_refine(body)
    scale_jaw()
    quick_blockout()
    head_index=next(i for i,m in enumerate(mesh.materials) if m and m.name=='RaccoonFace_PBR')
    head_image=next(n.image for n in mesh.materials[head_index].node_tree.nodes if n.type=='TEX_IMAGE' and 'BaseColor' in n.image.name)
    head_source=P.image_pixels(head_image)
    body_image=next(n.image for n in mesh.materials[0].node_tree.nodes if n.type=='TEX_IMAGE' and 'BaseColor' in n.image.name)
    body_source=P.image_pixels(body_image)
    old_face_uv=np.array([v.uv[:] for v in mesh.uv_layers[P.FACE_UV].data])
    selected={p.index for p in mesh.polygons if p.material_index==head_index}
    old_head_faces=selected.copy()
    # Remove only pixel-sized ear flecks within their existing chart and bowl.
    original_head=head_source.copy()
    for polygon in mesh.polygons:
        if polygon.index not in old_head_faces or polygon.center.z<.985:
            continue
        coords=old_face_uv[list(polygon.loop_indices)]*SIZE
        left,low=np.maximum(1,np.floor(coords.min(axis=0)).astype(int)-1)
        right,high=np.minimum(SIZE-1,np.ceil(coords.max(axis=0)).astype(int)+1)
        neighbors=[original_head[low+dy:high+dy,left+dx:right+dx] for dy in (-1,0,1) for dx in (-1,0,1)]
        head_source[low:high,left:right]=np.median(np.stack(neighbors),axis=0)
    del original_head
    selected|={p.index for p in mesh.polygons if p.material_index==0 and .66<p.center.z<.815 and p.center.y<-.045}
    base,rough,atlas=bake(body,head_source,body_source,old_face_uv,old_head_faces,selected)
    P.pbr(mesh.materials[head_index],base,P.FACE_UV,.80,rough)
    for p in mesh.polygons:
        if p.index in selected:
            p.material_index=head_index
    for mat in mesh.materials:
        if mat and (mat.name=='Tencent fur' or mat.name.startswith('BodyCover_')):
            mat.node_tree.nodes.get('Principled BSDF').inputs['Roughness'].default_value=.80
    if list(mesh.shape_keys.key_blocks.keys())!=names or len(names)-1!=10:
        raise RuntimeError('The ten-morph contract changed.')
    for key in mesh.shape_keys.key_blocks:
        points=np.array([v.co[:] for v in key.data])
        if not np.array_equal(points[sorted(protected)],original[key.name][sorted(protected)]):
            raise RuntimeError('A protected fit point changed in '+key.name)
    if topology!=[list(p.vertices) for p in mesh.polygons] or weights!=[[(g.group,g.weight) for g in v.groups] for v in mesh.vertices]:
        raise RuntimeError('Body topology or weights changed.')
    if any((mesh.polygons[i].material_index,mesh.materials[mesh.polygons[i].material_index].name)!=record for i,record in covers.items()):
        raise RuntimeError('A covered material assignment changed.')
    if garment_signatures!={name:S.signature(bpy.data.objects[name]) for name in garment_names}:
        raise RuntimeError('A wardrobe or gear object changed.')
    if bone_data!=[(b.name,tuple(b.head_local),tuple(b.tail_local),b.parent.name if b.parent else None) for b in rig.data.bones] or len(rig.data.bones)!=25:
        raise RuntimeError('The shared rig changed.')
    neutral()
    report={'source':str(SOURCE),'source_sha256':EXPECTED,'reference_sha256':REFERENCE_HASH,'target':str(TARGET),'geometry':geometry,'eyes':eye_report,'atlas':atlas,
            'protected_points_exact_all_states':len(protected),'body_vertices':len(mesh.vertices),'bones':25,'morph_names':names[1:],'wardrobe_topology_weights_and_objects_unchanged':True,
            'nose_roughness':.20,'eye_roughness':.05,'fur_roughness':.80,'jaw_open_range_scale':JAW_SCALE,'neutral_startup':True}
    (OUT/'pre-freeze-report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    preview_and_gate(report)
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(TARGET))
    shutil.copy2(TARGET,WORKING)
    report['sha256']=digest(TARGET)
    report['source_unchanged']=digest(SOURCE)==EXPECTED
    report['maps']=[{'file':p.name,'sha256':digest(p)} for p in MAPS.glob('*.png')]
    (OUT/'build-report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('V05_FROZEN '+json.dumps(report),flush=True)


if __name__=='__main__':
    build()
