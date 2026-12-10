"""Test one contact-masked saved delta. Save only after the exact fit passes."""
import hashlib,importlib.util,json
from pathlib import Path
import bpy,numpy as np
from mathutils.bvhtree import BVHTree

BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
SOURCE=BUILD/'Raccoon - Dressed Master v5 - Boom Fit Study.blend'
SOURCE_HASH='b8801f2ecc695cfce6b31ff127f61a15a5c4380884294812e54ea71695adbe52'
REJECTED=BUILD/'Raccoon - Cheek Sweep Study 01.blend'
REJECTED_HASH='22c96aa9b1f7786cb431a652582161c7826af816f801c2fd2ce71530ca47349e'
TARGET=BUILD/'Raccoon - Cheek Sweep Constrained Study 02.blend'
REVIEW=ACTIVE/'05 - Review Previews'/'Private Preview v4'
OUT=REVIEW/'Cheek Sweep Constrained Study 02'
OLD=REVIEW/'Cheek Sweep Study 01'/'clearance-comparison.json'

def load(name,path):
    s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
S=load('cheek02_source_contracts',BUILD/'study_cheek_sweep_01.py')
C=S.C
POSE=load('cheek02_compound_pose',BUILD/'prove_local_boom_study.py')

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def disable_masks(body):
    if body.animation_data:
        for f in body.animation_data.drivers:
            if 'modifiers[' in f.data_path and 'Hide under ' in f.data_path:f.mute=True
    for m in body.modifiers:
        if m.type=='MASK':m.show_viewport=False;m.show_render=False
    bpy.context.view_layer.update()

def components(obj,ids):
    labels={g.index:g.name for g in obj.vertex_groups};out={}
    for pid in ids:
        names={labels[g.group] for i in obj.data.polygons[pid].vertices for g in obj.data.vertices[i].groups if g.weight>.5}
        label=next(iter(sorted(names))) if names else 'Unlabelled contact'
        out.setdefault(label,[]).append(int(pid))
    return out

def cases(label,polygon_ids):
    body,rig=bpy.data.objects['RaccoonBody'],bpy.data.objects['RaccoonRig'];rows=[]
    disable_masks(body)
    for top in (1,2):
        for headset in (1,2):
            for fixture in ('neutral','jaw-smile','nearby-arm'):
                C.neutral()
                if fixture=='nearby-arm':POSE.posed(C,rig,top,headset,POSE.VARIANTS[0])
                else:
                    C.controls(rig,{'Top':top,'Headset':headset,'Vest':int(top==1)})
                    if fixture=='jaw-smile':C.set_face({'JawOpen':1.,'MouthSmile':.6})
                rig.update_tag();bpy.context.view_layer.update()
                ev=body.evaluated_get(bpy.context.evaluated_depsgraph_get());mesh=ev.to_mesh()
                try:
                    if len(mesh.vertices)!=len(body.data.vertices) or len(mesh.polygons)!=len(body.data.polygons):raise RuntimeError('Evaluated body mapping changed.')
                    tree=BVHTree.FromPolygons([ev.matrix_world@v.co for v in mesh.vertices],[list(mesh.polygons[i].vertices) for i in polygon_ids])
                finally:ev.to_mesh_clear()
                row={'Top':top,'Headset':headset,'fixture':fixture,'gear':{}}
                for name in ('Goggles','Headset_Teal' if headset==1 else 'Headset_B'):
                    obj=bpy.data.objects[name];pairs=C.evaluated_tree(obj).overlap(tree)
                    ids=sorted({int(a) for a,b in pairs})
                    row['gear'][name]={'contact_faces':ids,'components':components(obj,ids),
                        'pairs':sorted([int(a),int(polygon_ids[b])] for a,b in pairs)}
                name='Hoodie' if top==1 else 'Crewneck';pairs=C.evaluated_tree(bpy.data.objects[name]).overlap(tree)
                row['cloth']={'name':name,'contact_faces':sorted({int(a) for a,b in pairs}),
                    'pairs':sorted([int(a),int(polygon_ids[b])] for a,b in pairs)}
                rows.append(row);print('CHEEK02_CASE '+label+' '+str((top,headset,fixture)),flush=True)
    return rows

def apply(delta):
    body=bpy.data.objects['RaccoonBody'];mesh=body.data
    for key in mesh.shape_keys.key_blocks:
        points=np.array([v.co[:] for v in key.data])
        for v,p in zip(key.data,points+delta):v.co=p
    for v,p in zip(mesh.vertices,np.array([v.co[:] for v in mesh.shape_keys.key_blocks['Basis'].data])):v.co=p
    mesh.update();bpy.context.view_layer.update()

def verify_and_save(delta,preflight,report):
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE),load_ui=False)
    body,rig=bpy.data.objects['RaccoonBody'],bpy.data.objects['RaccoonRig'];mesh=body.data
    before=S.snapshot(body,rig);body_before=S.mesh_signature(body)
    states={k.name:np.array([v.co[:] for v in k.data]) for k in mesh.shape_keys.key_blocks}
    mask=json.loads((ACTIVE/'04 - Wardrobe and Props'/'Wardrobe - Final Fit'/'garment-body-coverage.json').read_text(encoding='utf-8-sig'))
    covered=sorted(set().union(*mask['garments'].values()))
    apply(delta)
    if before!=S.snapshot(body,rig):raise RuntimeError('A non-cheek source contract changed.')
    body_after=S.mesh_signature(body)
    for name in ('topology','uvs','weights','material_slots','assignments'):
        if body_before[name]!=body_after[name]:raise RuntimeError('A body contract changed '+name)
    actual_basis=np.array([v.co[:] for v in mesh.shape_keys.key_blocks['Basis'].data])-states['Basis']
    error={}
    locked=preflight['seed_vertices']
    for key in mesh.shape_keys.key_blocks:
        points=np.array([v.co[:] for v in key.data]);actual=points-states[key.name]
        for indices in (covered,locked,list(range(8581,len(mesh.vertices)))):
            if not np.array_equal(points[indices],states[key.name][indices]):raise RuntimeError('A protected point changed.')
        error[key.name]=float(np.max(np.abs(actual-actual_basis)))
        if error[key.name]>1.3e-7:raise RuntimeError('The common morph delta differs.')
    bpy.context.preferences.filepaths.save_version=0;bpy.ops.wm.save_as_mainfile(filepath=str(TARGET))
    report.update({'target':str(TARGET),'sha256':digest(TARGET),'covered_points_exact_all_states':len(covered),
        'generated_face_exact_all_states':len(mesh.vertices)-8581,'contact_seed_vertices_exact_all_states':len(locked),
        'other_meshes_rig_drivers_images_exact':True,'topology_weights_uv_materials_exact':True,'common_delta_max_error_m':error,
        'status':'Offline constrained variant. Exact nearby contact comparison passes. Appearance comparison follows.'})
    (OUT/'fit-and-build-report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('CHEEK02_SAVED '+json.dumps({k:v for k,v in report.items() if k not in ('source_cases','constrained_cases','comparisons')}),flush=True)

def run():
    if TARGET.exists() or (OUT/'fit-and-build-report.json').exists():raise RuntimeError('Preserve the existing variant or fit report.')
    if digest(SOURCE)!=SOURCE_HASH or digest(REJECTED)!=REJECTED_HASH:raise RuntimeError('A frozen input changed.')
    preflight=json.loads((OUT/'corridor-preflight.json').read_text(encoding='utf-8-sig'))
    data=np.load(OUT/'constrained-delta.npz');delta=data['delta'];original_delta=data['original_delta']
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE),load_ui=False)
    body=bpy.data.objects['RaccoonBody'];basis=np.array([v.co[:] for v in body.data.shape_keys.key_blocks['Basis'].data])
    if not np.array_equal(basis,data['source_basis']):raise RuntimeError('The input vertex mapping changed.')
    changed=set(np.flatnonzero(np.any(original_delta!=0,axis=1)))
    pids=[p.index for p in body.data.polygons if any(i in changed for i in p.vertices)]
    before=cases('source',pids)
    historical=json.loads(OLD.read_text(encoding='utf-8-sig'))['source_cases']
    if any(o['gear']!=n['gear'] or o['cloth']!=n['cloth'] for o,n in zip(before,[{**r,'gear':{n:{k:v for k,v in s.items() if k!='minimum_affected_vertex_gap_mm'} for n,s in r['gear'].items()}} for r in historical])):
        raise RuntimeError('The exact source contact baseline did not reproduce.')
    apply(delta);after=cases('constrained',pids)
    rows=[];new_faces=[];new_pairs=[]
    for old,new in zip(before,after):
        key={n:old[n] for n in ('Top','Headset','fixture')};row={**key,'gear':{}}
        for name,o in old['gear'].items():
            n=new['gear'][name];faces=sorted(set(n['contact_faces'])-set(o['contact_faces']))
            pairs=sorted([list(p) for p in set(map(tuple,n['pairs']))-set(map(tuple,o['pairs']))])
            row['gear'][name]={'source_contact_faces':len(o['contact_faces']),'constrained_contact_faces':len(n['contact_faces']),
                'new_contact_faces':faces,'new_pairs':pairs,'new_face_components':components(bpy.data.objects[name],faces)}
            if faces:new_faces.append({**key,'slot':name,'faces':faces})
            if pairs:new_pairs.append({**key,'slot':name,'pairs':pairs})
        o,n=old['cloth'],new['cloth'];faces=sorted(set(n['contact_faces'])-set(o['contact_faces']))
        pairs=sorted([list(p) for p in set(map(tuple,n['pairs']))-set(map(tuple,o['pairs']))])
        row['cloth']={'name':o['name'],'source_contact_faces':len(o['contact_faces']),'constrained_contact_faces':len(n['contact_faces']),
            'new_contact_faces':faces,'new_pairs':pairs}
        if faces:new_faces.append({**key,'slot':o['name'],'faces':faces})
        if pairs:new_pairs.append({**key,'slot':o['name'],'pairs':pairs})
        rows.append(row)
    report={'source':str(SOURCE),'source_sha256':SOURCE_HASH,'rejected_sha256':REJECTED_HASH,
        'preflight_sha256':digest(OUT/'corridor-preflight.json'),'delta_sha256':digest(OUT/'constrained-delta.npz'),
        'affected_body_polygons':pids,'source_baseline_reproduced':True,'source_cases':before,'constrained_cases':after,
        'comparisons':rows,'new_contact_face_cases':new_faces,'new_contact_pair_cases':new_pairs,
        'source_unchanged':digest(SOURCE)==SOURCE_HASH,'rejected_unchanged':digest(REJECTED)==REJECTED_HASH,
        'scope':'Exact same 12 nearby fixtures. All affected Study01 cheek polygons. No universal movement clearance claim.'}
    if new_faces or new_pairs:
        report['status']='Rejected before saving. Added contact remains.'
        (OUT/'fit-and-build-report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        print('CHEEK02_NOT_SAVED '+json.dumps({'new_face_cases':len(new_faces),'new_pair_cases':len(new_pairs)}),flush=True)
        return
    verify_and_save(delta,preflight,report)
    S.TARGET=TARGET;S.OUT=OUT;S.render()

if __name__=='__main__':run()
