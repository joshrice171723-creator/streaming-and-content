"""Seat only V03 teeth. Preserve every body state and other object."""
import hashlib
import importlib.util
import json
import math
import shutil
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
SOURCE=BUILD/'Raccoon - Finished Face v03.blend'
EXPECTED='998e9862172b8951e028253cb91227f68e58aca301ed70c25058644bdc9b161b'
TARGET=BUILD/'Raccoon - Finished Face v04.blend'
WORKING=BUILD/'Raccoon - Finished Face.blend'
REVIEW=ACTIVE/'05 - Review Previews'/'Private Preview v4'
OUT=REVIEW/'Finished Face v04'
TEETH=('UpperTeeth','LowerTeeth')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def array_hash(values):
    return hashlib.sha256(np.asarray(values,dtype=np.float32).tobytes()).hexdigest()


def signature(obj):
    result={'type':obj.type,'matrix':[list(row) for row in obj.matrix_world], 'parent':obj.parent.name if obj.parent else None,'parent_bone':obj.parent_bone,
            'modifiers':[(m.name,m.type,m.object.name if m.type=='ARMATURE' and m.object else None) for m in obj.modifiers]}
    if obj.type=='MESH':
        mesh=obj.data
        result.update(vertices=array_hash([v.co[:] for v in mesh.vertices]), polygons=[(list(p.vertices),p.material_index) for p in mesh.polygons],materials=[m.name if m else None for m in mesh.materials],
                      weights=[[(g.group,g.weight) for g in v.groups] for v in mesh.vertices],uv={u.name:array_hash([v.uv[:] for v in u.data]) for u in mesh.uv_layers},
                      shapes={k.name:array_hash([v.co[:] for v in k.data]) for k in mesh.shape_keys.key_blocks} if mesh.shape_keys else {})
    if obj.type=='ARMATURE':
        result['rest']=[(b.name,tuple(b.head_local),tuple(b.tail_local),b.parent.name if b.parent else None) for b in obj.data.bones]
        result['pose']=[(b.name,b.rotation_mode,tuple(b.rotation_quaternion),tuple(b.rotation_euler),tuple(b.location),tuple(b.scale)) for b in obj.pose.bones]
        result['drivers']=[(d.data_path,d.array_index,d.driver.expression) for d in obj.animation_data.drivers] if obj.animation_data else []
    return result


def tree_for(objects):
    points,faces=[],[]
    for name in objects:
        obj=bpy.data.objects[name].evaluated_get(bpy.context.evaluated_depsgraph_get())
        offset=len(points)
        points.extend(obj.matrix_world@v.co for v in obj.data.vertices)
        faces.extend([offset+i for i in p.vertices] for p in obj.data.polygons)
    return BVHTree.FromPolygons(points,faces,all_triangles=False)


def cameras(tooth_points,dense=False):
    result=[]
    target=Vector((0.,-.035,.913))
    for name,yaw in [('front',0),('three-quarter',-34)]:
        angle=math.radians(yaw)
        camera=target+Vector((2.7*math.sin(angle),-2.7*math.cos(angle),.15))
        rotation=(target-camera).to_track_quat('-Z','Y')
        right,up,forward=(rotation@Vector(v) for v in ((1,0,0),(0,1,0),(0,0,-1)))
        px=[((p-camera).dot(right)/.62+.5)*720-.5 for p in tooth_points]
        py=[(.5-(p-camera).dot(up)/.62)*720-.5 for p in tooth_points]
        left,right_edge=max(0,math.floor(min(px))-12),min(720,math.ceil(max(px))+13)
        top,bottom=max(0,math.floor(min(py))-12),min(720,math.ceil(max(py))+13)
        offsets=(.25,.75) if dense else (.5,)
        rays=[]
        for y in range(top,bottom):
            for x in range(left,right_edge):
                for dy in offsets:
                    for dx in offsets:
                        origin=camera+right*(((x+dx)/720-.5)*.62)+up*((.5-(y+dy)/720)*.62)
                        rays.append((origin,forward))
        result.append((name,rays))
    return result


def bounded_rays(ray_sets,body_tree):
    result=[]
    for camera,rays in ray_sets:
        bounded=[]
        for origin,direction in rays:
            _,_,_,distance=body_tree.ray_cast(origin,direction)
            bounded.append((origin,direction,distance-.000001 if distance is not None else 100.))
        result.append((camera,bounded))
    return result


def count(tree,ray_sets,body_tree,fast=False):
    result={}
    for camera,rays in ray_sets:
        visible=0
        for ray in rays:
            origin,direction=ray[:2]
            if len(ray)==3:
                maximum=ray[2]
            else:
                _,_,_,distance=body_tree.ray_cast(origin,direction)
                maximum=distance-.000001 if distance is not None else 100.
            hit,_,_,_=tree.ray_cast(origin,direction,maximum)
            visible+=hit is not None
            if fast and visible:
                return {camera:visible}
        result[camera]=visible
    return result


def build():
    if TARGET.exists() or digest(SOURCE)!=EXPECTED:
        raise RuntimeError('The source changed or V04 already exists.')
    OUT.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE),load_ui=False)
    before={o.name:signature(o) for o in bpy.context.scene.objects if o.name not in TEETH}
    original={name:{k.name:np.array([v.co[:] for v in k.data]) for k in bpy.data.objects[name].data.shape_keys.key_blocks} for name in TEETH}
    body_tree=tree_for(('RaccoonBody','Eyeball_L','Eyeball_R','Nose','Whiskers'))
    tooth_points=[bpy.data.objects[name].matrix_world@Vector(p) for name in TEETH for p in original[name]['Basis']]
    coarse=bounded_rays(cameras(tooth_points),body_tree)
    dense=bounded_rays(cameras(tooth_points,True),body_tree)
    shifts={}
    records={}
    for name,sign in [('UpperTeeth',1),('LowerTeeth',-1)]:
        obj=bpy.data.objects[name]
        basis=original[name]['Basis']
        faces=[list(p.vertices) for p in obj.data.polygons]
        def candidate(offset):
            return BVHTree.FromPolygons([obj.matrix_world@(Vector(p)+offset) for p in basis],faces,all_triangles=False)
        attempts=[]
        found=None
        candidates=sorted((float(depth),float(vertical)) for depth in np.arange(0.,.01001,.0005) for vertical in np.arange(0.,.00401,.00025))
        candidates.sort(key=lambda p:p[0]*p[0]+p[1]*p[1])
        for depth,vertical in candidates:
            offset=Vector((0.,depth,sign*vertical))
            counts=count(candidate(offset),coarse,body_tree,True)
            attempts.append({'offset_m':list(offset),'first_hit':counts})
            if not any(counts.values()):
                unit=offset.normalized()
                found=offset+unit*.00025
                break
        if found is None:
            (OUT/('failed-search-'+name+'.json')).write_text(json.dumps(attempts,indent=2)+'\n',encoding='utf-8')
            raise RuntimeError('Neutral teeth cannot seat within the small local budget: '+name)
        for _ in range(12):
            counts=count(candidate(found),dense,body_tree)
            if not any(counts.values()):
                break
            found+=unit*.000125
        else:
            raise RuntimeError('Subpixel neutral tooth coverage did not converge.')
        shifts[name]=found
        records[name]={'search':attempts,'selected_offset_m':list(found),'dense_neutral_hits':counts}
        print('TOOTH_SEAT '+name+' '+json.dumps({k:v for k,v in records[name].items() if k!='search'}),flush=True)
    for name,offset in shifts.items():
        obj=bpy.data.objects[name]
        keys=obj.data.shape_keys.key_blocks
        for entry,p in zip(keys['Basis'].data,original[name]['Basis']):
            entry.co=Vector(p)+offset
        # Keep full JawOpen exact. Keep the reviewed jaw .45 + smile 1 exact.
        for entry,p in zip(keys['JawOpen'].data,original[name]['JawOpen']):
            entry.co=p
        for entry,p in zip(keys['MouthSmile'].data,original[name]['MouthSmile']):
            entry.co=Vector(p)+offset*.45
        for entry,p in zip(obj.data.vertices,original[name]['Basis']):
            entry.co=Vector(p)+offset
        obj.data.update()
        new={k.name:np.array([v.co[:] for v in k.data]) for k in keys}
        old_combo=original[name]['Basis']+.45*(original[name]['JawOpen']-original[name]['Basis'])+(original[name]['MouthSmile']-original[name]['Basis'])
        new_combo=new['Basis']+.45*(new['JawOpen']-new['Basis'])+(new['MouthSmile']-new['Basis'])
        records[name]['jaw_full_exact']=np.array_equal(new['JawOpen'],original[name]['JawOpen'])
        records[name]['reviewed_smile_combo_max_error_m']=float(np.max(np.linalg.norm(new_combo-old_combo,axis=1)))
        if not records[name]['jaw_full_exact'] or records[name]['reviewed_smile_combo_max_error_m']>1e-6:
            raise RuntimeError('The restrained expression reveal changed.')
    bpy.context.view_layer.update()
    if before!={o.name:signature(o) for o in bpy.context.scene.objects if o.name not in TEETH}:
        raise RuntimeError('An object outside the two tooth meshes changed.')
    final_neutral=count(tree_for(TEETH),dense,body_tree)
    if any(final_neutral.values()):
        raise RuntimeError('Evaluated neutral teeth remain visible.')
    body=bpy.data.objects['RaccoonBody']
    expression={}
    for fixture,jaw,smile in [('jaw-full',1.,0.),('smile-jaw',.45,1.)]:
        for name in TEETH:
            keys=bpy.data.objects[name].data.shape_keys.key_blocks
            keys['JawOpen'].value=jaw
            keys['MouthSmile'].value=smile
        body.data.shape_keys.key_blocks['JawOpen'].value=jaw
        body.data.shape_keys.key_blocks['MouthSmile'].value=smile
        bpy.context.view_layer.update()
        expression_points=[]
        for name in TEETH:
            posed=bpy.data.objects[name].evaluated_get(bpy.context.evaluated_depsgraph_get())
            expression_points.extend(posed.matrix_world@v.co for v in posed.data.vertices)
        expression[fixture]=count(tree_for(TEETH),cameras(expression_points),tree_for(('RaccoonBody','Eyeball_L','Eyeball_R','Nose','Whiskers')))
    for name in (*TEETH,'RaccoonBody'):
        for key in list(bpy.data.objects[name].data.shape_keys.key_blocks)[1:]:
            if key.name in ('JawOpen','MouthSmile'):
                key.value=0.
    bpy.context.view_layer.update()
    if before!={o.name:signature(o) for o in bpy.context.scene.objects if o.name not in TEETH}:
        raise RuntimeError('An unrelated saved state changed.')
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(TARGET))
    shutil.copy2(TARGET,WORKING)
    report={'source':str(SOURCE),'source_sha256':EXPECTED,'version':str(TARGET),'sha256':digest(TARGET),'source_unchanged':digest(SOURCE)==EXPECTED,
            'only_two_tooth_meshes_changed':True,'all_other_objects_exact':list(before),'body_state_count':len(body.data.shape_keys.key_blocks)-1,
            'neutral_2x2_subpixel_hits':final_neutral,'expressions_pixel_center_hits':expression,'teeth':records,
            'runtime_names_unchanged':['JawOpen','MouthSmile'],'runtime_deltas':'Full JawOpen absolute tooth states retain V03. Smile absolute states add .45 of the neutral seating offset.'}
    (OUT/'build-report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('FINISHED_FACE_V04_SAVED '+json.dumps({k:v for k,v in report.items() if k!='teeth'}),flush=True)


def render():
    spec=importlib.util.spec_from_file_location('v04_review',REVIEW/'render_v4_audit.py')
    review=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(review)
    bpy.ops.wm.open_mainfile(filepath=str(TARGET),load_ui=False)
    review.neutral()
    review.bare()
    scene,_=review.setup(True)
    scene.view_settings.exposure=-1.38
    records=[]
    for name,camera,values in [('neutral-three-quarter','three-quarter',{}),('jaw-full','three-quarter',{'JawOpen':1.}),('smile-jaw','three-quarter',{'JawOpen':.45,'MouthSmile':1.}),('neutral-front','front',{})]:
        review.neutral()
        review.set_shapes(values)
        scene.camera=bpy.data.objects['V4 camera '+camera]
        scene.render.filepath=str(OUT/(name+'.png'))
        bpy.ops.render.render(write_still=True)
        records.append({'file':name+'.png','sha256':digest(OUT/(name+'.png')),'camera':camera,'shapes':values})
        (OUT/'render-manifest.json').write_text(json.dumps({'source':str(TARGET),'sha256':digest(TARGET),'contract':review.CONTRACT,'exposure':-1.38,'renders':records},indent=2)+'\n',encoding='utf-8')
    print('V04_TOOTH_PROOF_COMPLETE '+digest(TARGET),flush=True)


if __name__=='__main__':
    build()
    render()
