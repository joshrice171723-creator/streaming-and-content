"""Integrate and check Stage 5 against explicit immutable input hashes.

The runtime export belongs to the runtime owner. This file creates no GLB.
Native pose checks do not establish exported or human acceptance.
"""
import argparse
import hashlib
import json
import math
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree


BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
REVIEW=ACTIVE/'05 - Review Previews'/'Private Preview v4'
GARMENTS=('Hoodie','Crewneck','Vest','CargoPants','Gloves')
SLOTS=('Goggles','Headset_Teal','Headset_B')
COVERAGE=ACTIVE/'04 - Wardrobe and Props'/'Wardrobe - Final Fit'/'garment-body-coverage.json'
PROVISIONAL='cf5bd7d3970b052e6bdd4e87febbad69e39b2b3ce3b7e06afc94767f2a019c21'


def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def vector_digest(points):
    return hashlib.sha256(np.asarray(points,dtype=np.float32).tobytes()).hexdigest()


def core_signature():
    report={}
    for obj in bpy.context.scene.objects:
        if obj.type!='MESH' or obj.name in GARMENTS+SLOTS:continue
        mesh=obj.data
        report[obj.name]={'basis':vector_digest([v.co[:] for v in mesh.vertices]),
                          'topology':hashlib.sha256(str([tuple(f.vertices) for f in mesh.polygons]).encode()).hexdigest(),
                          'uvs':hashlib.sha256(str([[tuple(v.uv) for v in layer.data] for layer in mesh.uv_layers]).encode()).hexdigest()}
        if mesh.shape_keys:
            report[obj.name]['shapes']={k.name:vector_digest([v.co[:] for v in k.data]) for k in mesh.shape_keys.key_blocks}
    return report


def bone_signature(rig):
    return [(b.name,b.parent.name if b.parent else None,list(b.head_local),list(b.tail_local)) for b in rig.data.bones]


def face_driver_signature():
    report={}
    for obj in bpy.context.scene.objects:
        if obj.type!='MESH' or not obj.data.shape_keys:continue
        data=obj.data.shape_keys
        if not data.animation_data:continue
        report[obj.name]=[(f.data_path,f.driver.type,f.driver.expression,
                         [(v.name,v.type,[(t.id.name if t.id else None,t.data_path,t.bone_target,t.transform_type,t.transform_space) for t in v.targets]) for v in f.driver.variables])
                         for f in data.animation_data.drivers]
    return report


def deform_weights(obj,rig):
    names={g.index:g.name for g in obj.vertex_groups if g.name in rig.data.bones}
    rows=[[(names[g.group],g.weight) for g in v.groups if g.group in names] for v in obj.data.vertices]
    return hashlib.sha256(str(rows).encode()).hexdigest(),sum(not row for row in rows)


def neutral():
    for obj in bpy.context.scene.objects:
        if obj.type=='ARMATURE':
            for bone in obj.pose.bones:
                bone.rotation_mode='QUATERNION'
                bone.rotation_quaternion.identity()
                bone.location=(0,0,0)
                bone.scale=(1,1,1)
        elif obj.type=='MESH' and obj.data.shape_keys:
            for key in list(obj.data.shape_keys.key_blocks)[1:]:key.value=0.
    bpy.context.view_layer.update()


def set_face(values):
    for obj in bpy.context.scene.objects:
        if obj.type=='MESH' and obj.data.shape_keys:
            for name,value in values.items():
                key=obj.data.shape_keys.key_blocks.get(name)
                if key:key.value=value
    bpy.context.view_layer.update()


def driver(obj,path,rig,variables,expression):
    try:obj.driver_remove(path)
    except TypeError:pass
    result=obj.driver_add(path).driver
    result.type='SCRIPTED'
    result.expression=expression
    for label,prop in variables:
        var=result.variables.new()
        var.name=label
        var.type='SINGLE_PROP'
        var.targets[0].id=rig
        var.targets[0].data_path='["'+prop+'"]'


RULES={
    'Hoodie':([('top','Top')],'top != 1'),
    'Crewneck':([('top','Top')],'top != 2'),
    'Vest':([('top','Top'),('enabled','Vest')],'not enabled or top == 0'),
    'Headset_Teal':([('choice','Headset')],'choice != 1'),
    'Headset_B':([('choice','Headset')],'choice != 2'),
    'Goggles':([('enabled','Goggles')],'not enabled'),
    'CargoPants':([('enabled','CargoPants')],'not enabled'),
    'Gloves':([('enabled','Gloves')],'not enabled')}


def controls(rig,values=None):
    settings={'Top':(1,0,2,'0 base / 1 hoodie / 2 crewneck'),
              'Headset':(1,0,2,'0 none / 1 teal / 2 burgundy'),
              'Vest':(1,0,1,'Show the vest over the selected top'),
              'Goggles':(1,0,1,'Show four-lens goggles'),
              'CargoPants':(1,0,1,'Show cargo pants'),
              'Gloves':(1,0,1,'Show gloves')}
    for name,(default,low,high,text) in settings.items():
        rig[name]=(values or {}).get(name,default)
        rig.id_properties_ui(name).update(min=low,max=high,description=text)
    rig.update_tag()
    for obj in bpy.context.scene.objects:
        if obj.animation_data:obj.update_tag()
    bpy.context.view_layer.update()


def visibility(rig):
    for name,(variables,expression) in RULES.items():
        obj=bpy.data.objects[name]
        obj.hide_set(False)
        for path in ('hide_render','hide_viewport'):driver(obj,path,rig,variables,expression)


def setup_masks(body,rig):
    source=json.loads(COVERAGE.read_text(encoding='utf-8-sig'))
    covered=set().union(*source['garments'].values())
    error=max((body.data.vertices[i].co-Vector(source['coordinates'][str(i)])).length for i in covered)
    if error>.000004:raise RuntimeError('The final face changed a wardrobe fit coordinate.')
    neighbors=[set() for _ in body.data.vertices]
    for face in body.data.polygons:
        members=set(face.vertices)
        for i in members:neighbors[i].update(members)
    for modifier in list(body.modifiers):
        if modifier.type=='MASK' and modifier.name.startswith('Hide under '):body.modifiers.remove(modifier)
    cover_sets={name:set(values) for name,values in source['garments'].items() if values}
    for name,indices in cover_sets.items():
        group=body.vertex_groups.get('Covered by '+name) or body.vertex_groups.new(name='Covered by '+name)
        group.remove(list(range(len(body.data.vertices))))
        inside=sorted(i for i in indices if neighbors[i].issubset(indices))
        group.add(inside,1.,'REPLACE')
        modifier=body.modifiers.new('Hide under '+name,'MASK')
        modifier.vertex_group=group.name
        modifier.invert_vertex_group=True
        variables,condition=RULES[name]
        for path in ('show_viewport','show_render'):driver(modifier,path,rig,variables,'not ('+condition+')')
    # Keep export mask tags in material names. New copies retain the final atlas.
    tagged={}
    base=body.data.materials[0]
    for face in body.data.polygons:
        members=set(face.vertices)
        names=tuple(name for name in GARMENTS if name in cover_sets and members.issubset(cover_sets[name]))
        if not names:continue
        if names not in tagged:
            material=base.copy()
            material.name='BodyCover_'+'_'.join(names)
            material['Stage 5 covered garments']='|'.join(names)
            body.data.materials.append(material)
            tagged[names]=len(body.data.materials)-1
        face.material_index=tagged[names]
    return {'coverage_sha256':digest(COVERAGE),'fit_points':len(covered),'maximum_world_error_m':error,
            'masked_slots':sorted(cover_sets),'export_cover_materials':[body.data.materials[i].name for i in tagged.values()]}


def attach_gear(gear_path,rig):
    for name in SLOTS:
        existing=bpy.data.objects.get(name)
        if existing:bpy.data.objects.remove(existing,do_unlink=True)
    with bpy.data.libraries.load(str(gear_path),link=False) as (available,target):
        if set(SLOTS)-set(available.objects):raise RuntimeError('The standalone asset is missing a slot.')
        target.objects=list(SLOTS)
    for obj in target.objects:
        bpy.context.scene.collection.objects.link(obj)
        rest=obj.matrix_world.copy()
        if obj.parent is not None:raise RuntimeError('Standalone gear already has a parent.')
        obj.parent=rig
        obj.parent_type='BONE'
        obj.parent_bone='Head'
        bpy.context.view_layer.update()
        obj.matrix_world=rest
        bpy.context.view_layer.update()
        if max(abs(obj.matrix_world[i][j]-rest[i][j]) for i in range(4) for j in range(4))>1e-6:
            raise RuntimeError('Rigid binding changed the gear rest placement.')


def evaluated_tree(obj):
    depsgraph=bpy.context.evaluated_depsgraph_get()
    evaluated=obj.evaluated_get(depsgraph)
    mesh=evaluated.to_mesh()
    try:
        return BVHTree.FromPolygons([evaluated.matrix_world@v.co for v in mesh.vertices],[tuple(f.vertices) for f in mesh.polygons])
    finally:evaluated.to_mesh_clear()


def overlap_components(gear,body_tree):
    pairs=evaluated_tree(gear).overlap(body_tree)
    group_labels={g.index:g.name for g in gear.vertex_groups}
    report={}
    for polygon in {p for p,_ in pairs}:
        face=gear.data.polygons[polygon]
        labels={group_labels[g.group] for i in face.vertices for g in gear.data.vertices[i].groups if g.weight>.5}
        label=next(iter(sorted(labels))) if labels else 'Unlabelled contact'
        report[label]=report.get(label,0)+1
    return report


def aim_bone(rig,name,direction):
    bpy.context.view_layer.update()
    bone=rig.pose.bones[name]
    local=bone.matrix.to_quaternion().inverted()@Vector(direction).normalized()
    bone.rotation_quaternion=Vector((0,1,0)).rotation_difference(local)


def pose(rig,name):
    neutral()
    if name=='neutral':return
    if name=='yaw_left_55':rig.pose.bones['Head'].rotation_quaternion=Euler((0,math.radians(55),0)).to_quaternion()
    if name=='yaw_right_55':rig.pose.bones['Head'].rotation_quaternion=Euler((0,math.radians(-55),0)).to_quaternion()
    if name=='tilt_roll':
        rig.pose.bones['Head'].rotation_quaternion=Euler((math.radians(15),0,math.radians(-15))).to_quaternion()
        rig.pose.bones['Chest'].rotation_quaternion=Euler((0,math.radians(12),0)).to_quaternion()
    if name in ('left_arm_up','right_arm_up'):
        side='L' if name=='left_arm_up' else 'R'
        sign=1 if side=='L' else -1
        rig.pose.bones['Chest'].rotation_quaternion=Euler((0,math.radians(-10*sign),0)).to_quaternion()
        rig.pose.bones['Head'].rotation_quaternion=Euler((math.radians(8),math.radians(20*sign),math.radians(8*sign))).to_quaternion()
        aim_bone(rig,'UpperArm_'+side,(.73*sign,-.10,.68))
        aim_bone(rig,'Forearm_'+side,(.20*sign,-.58,.79))
    if name=='jaw_smile':set_face({'JawOpen':1.,'MouthSmile':.6})
    if name=='gaze_half_blink':
        set_face({'Blink_L':.5,'Blink_R':.5})
        for side in ('L','R'):rig.pose.bones['Eye_'+side].rotation_quaternion=Euler((math.radians(12),math.radians(15),0)).to_quaternion()
    rig.update_tag()
    bpy.context.view_layer.update()


def audit_scene(report_dir):
    started=time.perf_counter()
    rig,body=bpy.data.objects['RaccoonRig'],bpy.data.objects['RaccoonBody']
    if len(rig.data.bones)!=25:raise RuntimeError('The shared rig must retain 25 bones.')
    if len([o for o in bpy.context.scene.objects if o.type=='ARMATURE'])!=1:raise RuntimeError('The dressed scene has duplicate rigs.')
    weights={}
    for name in GARMENTS:
        obj=bpy.data.objects.get(name)
        if obj is None:raise RuntimeError('The finished face did not carry the bound garment '+name)
        skin=[m for m in obj.modifiers if m.type=='ARMATURE']
        if len(skin)!=1 or skin[0].object!=rig:raise RuntimeError('The garment uses a different rig: '+name)
        signature,unweighted=deform_weights(obj,rig)
        if unweighted:raise RuntimeError('The garment has unweighted vertices: '+name)
        weights[name]=signature
    neutral();controls(rig,{k:0 for k in ('Top','Headset','Vest','Goggles','CargoPants','Gloves')})
    evaluated_body=body.evaluated_get(bpy.context.evaluated_depsgraph_get())
    if any(m.show_viewport or m.show_render for m in evaluated_body.modifiers if m.type=='MASK' and m.name.startswith('Hide under ')):
        raise RuntimeError('Removing the wardrobe does not restore the full body.')
    evaluated_rig=rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
    rest_head=evaluated_rig.matrix_world@evaluated_rig.pose.bones['Head'].matrix.copy()
    rest_gear={name:bpy.data.objects[name].matrix_world.copy() for name in SLOTS}
    cases=[]
    for top in (1,2):
        for headset in (1,2):
            controls(rig,{'Top':top,'Headset':headset})
            for name in ('neutral','yaw_left_55','yaw_right_55','tilt_roll','left_arm_up','right_arm_up','jaw_smile','gaze_half_blink'):
                before=time.perf_counter();pose(rig,name)
                depsgraph=bpy.context.evaluated_depsgraph_get()
                evaluated_rig=rig.evaluated_get(depsgraph)
                delta=(evaluated_rig.matrix_world@evaluated_rig.pose.bones['Head'].matrix)@rest_head.inverted()
                errors={}
                active='Headset_Teal' if headset==1 else 'Headset_B'
                for slot in ('Goggles',active):
                    obj=bpy.data.objects[slot]
                    if obj.parent!=rig or obj.parent_type!='BONE' or obj.parent_bone!='Head':raise RuntimeError('The gear is not rigidly head-bound.')
                    expected=delta@rest_gear[slot]
                    actual=obj.evaluated_get(depsgraph).matrix_world
                    errors[slot]=max(abs(actual[i][j]-expected[i][j]) for i in range(4) for j in range(4))
                    if errors[slot]>2e-5:raise RuntimeError('Rigid check failed: '+str((slot,name,top,headset,errors[slot])))
                body_tree=evaluated_tree(body)
                contacts={slot:overlap_components(bpy.data.objects[slot],body_tree) for slot in ('Goggles',active)}
                severe={slot:{k:v for k,v in counts.items() if k.startswith(('Recessed optic','Curved cheek boom','Short flat matte microphone capsule'))} for slot,counts in contacts.items()}
                cases.append({'top':top,'headset':headset,'pose':name,'rigid_matrix_errors':errors,'body_contact_components':contacts,
                              'visible_component_contact_flags':severe,
                              'gaze_pitch_values':{k.name:k.value for k in body.data.shape_keys.key_blocks if k.name.startswith('GazePitch')},
                              'seconds':time.perf_counter()-before})
    neutral();controls(rig)
    if any(deform_weights(bpy.data.objects[name],rig)[0]!=signature for name,signature in weights.items()):
        raise RuntimeError('The pose test changed garment weights.')
    result={'pose_cases':cases,'case_count':len(cases),'tops':2,'headsets':2,'bones':25,
            'full_body_restore_pass':True,'garment_weight_hashes':weights,
            'maximum_rigid_matrix_error':max(v for case in cases for v in case['rigid_matrix_errors'].values()),
            'visible_contact_flags':sum(sum(sum(v.values()) for v in case['visible_component_contact_flags'].values()) for case in cases),
            'elapsed_seconds':time.perf_counter()-started,
            'scope':'Native scene only. Contact flags require surface review. Runtime owns both arm-up swaps in the exact GLB.'}
    report_dir.mkdir(parents=True,exist_ok=True)
    (report_dir/'native-pose-checks.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    return result


def build_dressed(face,face_sha,gear,gear_sha,output,report_dir):
    output=Path(output).absolute();output.relative_to(BUILD)
    if face_sha==PROVISIONAL:raise RuntimeError('Dressed mode requires the verified finished Stage 4 face SHA.')
    if digest(face)!=face_sha or digest(gear)!=gear_sha:raise RuntimeError('An input changed before integration.')
    if output.exists() or output in (face,gear):raise RuntimeError('Use a new dressed output. Existing files are immutable.')
    bpy.ops.wm.open_mainfile(filepath=str(face),load_ui=False)
    core=core_signature()
    face_drivers=face_driver_signature()
    rig,body=bpy.data.objects['RaccoonRig'],bpy.data.objects['RaccoonBody']
    skeleton=bone_signature(rig)
    body_weights,_=deform_weights(body,rig)
    for name in GARMENTS:
        if name not in bpy.data.objects:raise RuntimeError('Missing bound final-face garment: '+name)
    neutral()
    attach_gear(gear,rig)
    mask_report=setup_masks(body,rig)
    visibility(rig);controls(rig)
    pose_report=audit_scene(report_dir)
    if core_signature()!=core or bone_signature(rig)!=skeleton or deform_weights(body,rig)[0]!=body_weights or face_driver_signature()!=face_drivers:
        raise RuntimeError('Integration changed approved face geometry, UVs, or binding.')
    if pose_report['visible_contact_flags']:
        raise RuntimeError('Resolve the named lens or microphone contact flags before saving the dressed master.')
    neutral();controls(rig)
    bpy.ops.file.pack_all()
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(output))
    result={'face':str(face),'face_sha256':face_sha,'gear':str(gear),'gear_sha256':gear_sha,
            'output':str(output),'output_sha256':digest(output),'face_geometry_uv_and_deform_weights_exact':True,
            'skeleton_exact':True,'face_driver_contract_exact':True,'mask_controls':mask_report,'native_case_count':pose_report['case_count'],
            'maximum_rigid_matrix_error':pose_report['maximum_rigid_matrix_error'],
            'inputs_unchanged':digest(face)==face_sha and digest(gear)==gear_sha,
            'scope':'Dressed Blender master. No runtime export, OBS changes, or human acceptance.'}
    (report_dir/'integration-report.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print('STAGE5_DRESSED_SAVED '+json.dumps(result),flush=True)
    return output


def reopen_receipt(source,source_sha,report_dir):
    if digest(source)!=source_sha:raise RuntimeError('The saved master changed.')
    bpy.ops.wm.open_mainfile(filepath=str(source),load_ui=False)
    rig=bpy.data.objects['RaccoonRig']
    startup={obj.name:{k.name:k.value for k in list(obj.data.shape_keys.key_blocks)[1:]}
             for obj in bpy.context.scene.objects if obj.type=='MESH' and obj.data.shape_keys}
    if any(abs(value)>1e-6 for values in startup.values() for value in values.values()):
        raise RuntimeError('The saved master does not reopen with neutral facial values.')
    garment_contacts=[]
    for top in (1,2):
        garment='Hoodie' if top==1 else 'Crewneck'
        for headset in (1,2):
            active='Headset_Teal' if headset==1 else 'Headset_B'
            controls(rig,{'Top':top,'Headset':headset})
            for case in ('tilt_roll','left_arm_up','right_arm_up'):
                pose(rig,case)
                contacts=overlap_components(bpy.data.objects[active],evaluated_tree(bpy.data.objects[garment]))
                garment_contacts.append({'top':top,'headset':headset,'pose':case,'gear_to_top_contacts':contacts})
    result={'source':str(source),'source_sha256':source_sha,'saved_facial_values':startup,'saved_face_neutral':True,
            'posed_gear_to_top_checks':garment_contacts,'source_unchanged':digest(source)==source_sha,
            'scope':'Saved startup and twelve native clothing contact checks. Contact counts require visible-surface review.'}
    report_dir.mkdir(parents=True,exist_ok=True)
    (report_dir/'saved-master-receipt.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print('STAGE5_REOPEN_RECEIPT '+json.dumps(result),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--source-sha256',required=True)
    parser.add_argument('--report-dir',type=Path,required=True)
    parser.add_argument('--receipt-only',action='store_true')
    args=parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    if digest(args.source)!=args.source_sha256.lower():raise RuntimeError('The dressed source SHA256 does not match.')
    if args.receipt_only:
        reopen_receipt(args.source,args.source_sha256.lower(),args.report_dir)
        raise SystemExit(0)
    bpy.ops.wm.open_mainfile(filepath=str(args.source),load_ui=False)
    result=audit_scene(args.report_dir)
    result['source']=str(args.source)
    result['source_sha256']=args.source_sha256.lower()
    result['source_unchanged']=digest(args.source)==args.source_sha256.lower()
    (args.report_dir/'native-pose-checks.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print('STAGE5_NATIVE_CHECKS '+json.dumps({k:v for k,v in result.items() if k!='pose_cases'}),flush=True)
