"""One bounded offline cheek study. Preserve the active dressed V05."""
import hashlib
import importlib.util
import json
import math
from pathlib import Path
from collections import defaultdict

import bpy
import numpy as np
from mathutils import Euler,Vector

BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
SOURCE=BUILD/'Raccoon - Dressed Master v5 - Boom Fit Study.blend'
EXPECTED='b8801f2ecc695cfce6b31ff127f61a15a5c4380884294812e54ea71695adbe52'
TARGET=BUILD/'Raccoon - Cheek Sweep Study 01.blend'
REVIEW=ACTIVE/'05 - Review Previews'/'Private Preview v4'
OUT=REVIEW/'Cheek Sweep Study 01'
REFERENCE=ACTIVE/'01 - References'/'01_raccoon_crop.png'

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module

C=load('cheek_study_controls',BUILD/'check_v4_stage5_v1.py')
P=load('cheek_study_fields',BUILD/'finish_v4_face.py')
R=load('cheek_study_camera',REVIEW/'render_v4_audit.py')

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def array_hash(value):return hashlib.sha256(np.asarray(value,dtype=np.float32).tobytes()).hexdigest()

def mesh_signature(obj):
    mesh=obj.data
    return {'points':array_hash([v.co[:] for v in mesh.vertices]),
        'shapes':{k.name:array_hash([v.co[:] for v in k.data]) for k in mesh.shape_keys.key_blocks} if mesh.shape_keys else {},
        'topology':[list(p.vertices) for p in mesh.polygons],
        'uvs':[array_hash([v.uv[:] for v in layer.data]) for layer in mesh.uv_layers],
        'weights':[[(g.group,g.weight) for g in v.groups] for v in mesh.vertices],
        'material_slots':[m.name if m else None for m in mesh.materials],
        'assignments':[p.material_index for p in mesh.polygons]}

def snapshot(body,rig):
    return {'other_meshes':{o.name:mesh_signature(o) for o in bpy.context.scene.objects if o.type=='MESH' and o!=body},
        'transforms':{o.name:([list(r) for r in o.matrix_world],o.parent.name if o.parent else None,o.parent_type,o.parent_bone) for o in bpy.context.scene.objects},
        'bones':C.bone_signature(rig),'face_drivers':C.face_driver_signature(),
        'shape_values':{o.name:{k.name:k.value for k in o.data.shape_keys.key_blocks} for o in bpy.context.scene.objects if o.type=='MESH' and o.data.shape_keys},
        'packed_images':{i.name:hashlib.sha256(bytes(i.packed_file.data)).hexdigest() for i in bpy.data.images if i.packed_file},
        'used_materials':sorted({m.name for o in bpy.context.scene.objects if o.type=='MESH' for m in o.data.materials if m})}

def cheek_delta(mesh,basis,protected):
    x,y,z=basis.T;ax=np.abs(x-.0003)
    adjacency=defaultdict(set)
    for edge in mesh.edges:
        a,b=edge.vertices;adjacency[a].add(b);adjacency[b].add(a)
    # Keep the complete generated face and its two-ring original skin boundary.
    sensitive=set(range(8581,len(basis)))
    frontier=set(range(8581,10230))
    for _ in range(2):
        frontier=set().union(*(adjacency[i] for i in frontier))-sensitive
        sensitive|=frontier
    weight=P.smooth(.111,.165,ax)*P.smooth(.793,.830,z)*(1-P.smooth(.936,.966,z))*(1-P.smooth(.060,.125,y))
    weight[list(sensitive|set(protected))]=0.
    movable=np.flatnonzero(weight>1e-7)
    # Bend the outer free cheek surface down and back through one smooth field.
    angle=math.radians(8)*weight
    radial=np.maximum(0.,ax-.108)
    delta=np.zeros_like(basis)
    delta[:,0]=-np.sign(x-.0003)*radial*(1-np.cos(angle))
    delta[:,1]=.0060*weight
    delta[:,2]=-radial*np.sin(angle)
    swept=basis+delta
    normals=np.array([v.normal[:] for v in mesh.vertices])
    points=swept.copy()
    for _ in range(6):
        previous=points.copy()
        for i in movable:
            neighbors=sorted(adjacency[i])
            if not neighbors:continue
            lap=previous[neighbors].mean(axis=0)-previous[i]
            component=float(np.dot(lap,normals[i]))
            normal_move=component*(.42 if component>0 else .20)*normals[i]
            move=((lap-component*normals[i])*.30+normal_move)*weight[i]
            length=np.linalg.norm(move)
            if length>.00125:move*=.00125/length
            points[i]+=move
    fair=points-swept
    fair_length=np.linalg.norm(fair,axis=1)
    fair*=np.minimum(1.,.0060/np.maximum(fair_length,1e-12))[:,None]
    delta+=fair
    delta[weight==0]=0.
    length=np.linalg.norm(delta,axis=1)
    delta*=np.minimum(1.,.0160/np.maximum(length,1e-12))[:,None]
    delta[list(sensitive|set(protected))]=0.
    if np.any(delta[8581:]):raise RuntimeError('A generated face point changed.')
    return delta,{'vertices':movable.tolist(),'changed_vertices':int(np.count_nonzero(np.linalg.norm(delta,axis=1)>1e-8)),
        'sensitive_points_locked':len(sensitive),'maximum_displacement_m':float(np.max(np.linalg.norm(delta,axis=1))),
        'maximum_absolute_xyz_m':np.max(np.abs(delta),axis=0).tolist(),'maximum_fairing_m':float(np.max(np.linalg.norm(fair,axis=1))),
        'field':'8 degree graded downward bend. Up to 6mm rear displacement. Six bounded surface-fairing passes.',
        'allowed_bounds_before':[np.min(basis[movable],axis=0).tolist(),np.max(basis[movable],axis=0).tolist()]}

def build():
    if TARGET.exists() or OUT.exists():raise RuntimeError('Preserve the existing one-study output.')
    if digest(SOURCE)!=EXPECTED or digest(REFERENCE)!='43eee279dde8fa268bf6b578f76acc0a7615efc5773c6eeccf7117bf4171d398':raise RuntimeError('A frozen input changed.')
    OUT.mkdir(parents=True)
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE),load_ui=False)
    body,rig=bpy.data.objects['RaccoonBody'],bpy.data.objects['RaccoonRig'];mesh=body.data
    before=snapshot(body,rig);body_before=mesh_signature(body)
    original={k.name:np.array([v.co[:] for v in k.data]) for k in mesh.shape_keys.key_blocks}
    mask=json.loads((ACTIVE/'04 - Wardrobe and Props'/'Wardrobe - Final Fit'/'garment-body-coverage.json').read_text(encoding='utf-8-sig'))
    protected=sorted(set().union(*mask['garments'].values()))
    delta,geometry=cheek_delta(mesh,original['Basis'],protected)
    for name,points in original.items():
        for entry,p in zip(mesh.shape_keys.key_blocks[name].data,points+delta):entry.co=p
    for v,p in zip(mesh.vertices,original['Basis']+delta):v.co=p
    mesh.update();bpy.context.view_layer.update()
    after=snapshot(body,rig);body_after=mesh_signature(body)
    if before!=after:raise RuntimeError('A non-cheek object, driver, saved state, or image changed.')
    for name in ('topology','uvs','weights','material_slots','assignments'):
        if body_before[name]!=body_after[name]:raise RuntimeError('A body contract changed '+name)
    actual_basis=np.array([v.co[:] for v in mesh.shape_keys.key_blocks['Basis'].data])-original['Basis']
    common_error={}
    for key in mesh.shape_keys.key_blocks:
        points=np.array([v.co[:] for v in key.data]);actual=points-original[key.name]
        if not np.array_equal(points[protected],original[key.name][protected]):raise RuntimeError('A wardrobe point changed.')
        if not np.array_equal(points[8581:],original[key.name][8581:]):raise RuntimeError('A generated face point changed.')
        common_error[key.name]=float(np.max(np.abs(actual-actual_basis)))
        if common_error[key.name]>1.3e-7:raise RuntimeError('A morph did not receive the common delta.')
    bpy.context.preferences.filepaths.save_version=0;bpy.ops.wm.save_as_mainfile(filepath=str(TARGET))
    report={'source':str(SOURCE),'source_sha256':EXPECTED,'reference':str(REFERENCE),'reference_sha256':digest(REFERENCE),
        'target':str(TARGET),'sha256':digest(TARGET),'geometry':geometry,'protected_points_exact_all_states':len(protected),
        'generated_face_exact_all_states':len(mesh.vertices)-8581,'nonbody_meshes_rig_drivers_images_exact':True,
        'topology_uv_weights_materials_exact':True,'common_delta_max_error_m':common_error,
        'source_unchanged':digest(SOURCE)==EXPECTED,'status':'Offline comparison study. No clearance or likeness pass inferred.'}
    (OUT/'build-report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('CHEEK_STUDY_FROZEN '+json.dumps({k:v for k,v in report.items() if k!='geometry'}),flush=True)

def clear_review_objects():
    for obj in list(bpy.context.scene.objects):
        if obj.type in ('CAMERA','LIGHT'):
            data=obj.data;bpy.data.objects.remove(obj,do_unlink=True)
            if data.users==0:
                if isinstance(data,bpy.types.Camera):bpy.data.cameras.remove(data)
                else:bpy.data.lights.remove(data)

def render():
    rows=[]
    for label,path,sha in [('source',SOURCE,EXPECTED),('study',TARGET,digest(TARGET))]:
        bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False)
        clear_review_objects();scene,_=R.setup(True);scene.view_settings.exposure=-1.38
        C.neutral();rig=bpy.data.objects['RaccoonRig'];C.controls(rig);C.set_face({'JawOpen':.32,'MouthSmile':.72})
        for side in ('L','R'):rig.pose.bones['Eye_'+side].rotation_quaternion=Euler((0,math.radians(5),0)).to_quaternion()
        rig.update_tag();bpy.context.view_layer.update()
        for view in ('three-quarter','profile'):
            camera=bpy.data.objects['V4 camera '+view]
            if view=='three-quarter':camera.location.z-=.063;camera.data.ortho_scale=.63
            scene.camera=camera;frame=OUT/(label+'-'+view+'.png');scene.render.filepath=str(frame);bpy.ops.render.render(write_still=True)
            rows.append({'file':frame.name,'sha256':digest(frame),'source_sha256':sha,'view':view,'camera_yaw':-34 if view=='three-quarter' else -90,
                'ortho_m':camera.data.ortho_scale,'JawOpen':.32,'MouthSmile':.72,'gaze_yaw':5,'exposure':-1.38})
            (OUT/'comparison-manifest.json').write_text(json.dumps({'reference_sha256':digest(REFERENCE),'renders':rows,'source_unchanged':digest(SOURCE)==EXPECTED,'study_unchanged':digest(TARGET)==sha if label=='study' else None},indent=2)+'\n',encoding='utf-8')
            print('CHEEK_COMPARISON_READY '+frame.name,flush=True)

if __name__=='__main__':build();render()
