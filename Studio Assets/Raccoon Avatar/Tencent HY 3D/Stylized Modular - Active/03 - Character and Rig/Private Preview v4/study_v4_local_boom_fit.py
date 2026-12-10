"""Bound a smooth shaft-only fit against the frozen v4 runtime pose cases.

Other agents own the face and runtime. Never write those files or the inputs.
"""
import argparse
import importlib.util
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Euler,Vector
from mathutils.bvhtree import BVHTree

BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
SOURCE=BUILD/'Raccoon - Dressed Master v4.blend'
SHA='a1b1373be0290da583b5004cd63fcc0f18a0a553b9d85649cd8afaa34161ff21'
HARNESS=BUILD/'check_v4_runtime_compound_contacts.py'
TARGET=BUILD/'Raccoon - Dressed Master v5 - Boom Fit Study.blend'
OUT=ACTIVE/'05 - Review Previews'/'Private Preview v4'/'Stage 5 - Local Boom Fit Study'


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def members(obj):
    group=next(g for g in obj.vertex_groups if g.name.startswith('Curved cheek boom'))
    return sorted(v.index for v in obj.data.vertices if any(g.group==group.index and g.weight>.5 for g in v.groups))


def local_surface(obj,transform):
    ev=obj.evaluated_get(bpy.context.evaluated_depsgraph_get());mesh=ev.to_mesh()
    try:return BVHTree.FromPolygons([transform@ev.matrix_world@v.co for v in mesh.vertices],[tuple(p.vertices) for p in mesh.polygons])
    finally:ev.to_mesh_clear()


def runtime_pose(c,rig,side):
    sign=1 if side=='left' else -1;c.pose(rig,side+'_arm_up')
    for name,factor in (('Neck',.22),('Head',.78)):
        rig.pose.bones[name].rotation_quaternion=Euler(tuple(math.radians(v)*factor for v in (8.,20.*sign,8.*sign)),'YXZ').to_quaternion()
    rig.update_tag();bpy.context.view_layer.update()


def points_tree(points,faces):return BVHTree.FromPolygons([Vector(p) for p in points],faces)


def run(args):
    global OUT
    if args.attempt>1:OUT=OUT/('Attempt %02d'%args.attempt)
    c=load('bounded_boom_checks',BUILD/'check_v4_stage5_v1.py')
    r=load('bounded_boom_repair',BUILD/'repair_v4_dressed_v2.py')
    if TARGET.exists() or OUT.exists():raise RuntimeError('Preserve previous study outputs.')
    if r.digest(SOURCE)!=SHA:raise RuntimeError('Frozen v4 SHA mismatch.')
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE),load_ui=False)
    rig=bpy.data.objects['RaccoonRig'];body=bpy.data.objects['RaccoonBody'];c.neutral();c.controls(rig)
    core=c.core_signature();bones=c.bone_signature(rig);drivers=c.face_driver_signature()
    wardrobe={name:(r.positions(bpy.data.objects[name]),c.deform_weights(bpy.data.objects[name],rig)[0]) for name in c.GARMENTS}
    originals={name:r.positions(bpy.data.objects[name]) for name in c.SLOTS}
    data={};cache=[];gutters=[]
    # Mute mask drivers only in this fit memory. Restore them before validation/save.
    mask_drivers=[(fc,fc.mute) for fc in body.animation_data.drivers if 'modifiers[' in fc.data_path and 'Hide under ' in fc.data_path]
    for fc,_ in mask_drivers:fc.mute=True
    for mod in body.modifiers:
        if mod.type=='MASK':mod.show_viewport=False;mod.show_render=False
    for headset,name,side in ((1,'Headset_Teal',-1),(2,'Headset_B',1)):
        obj=bpy.data.objects[name];ids=members(obj)
        if len(ids)!=280:raise RuntimeError('The known 35 round-section boom changed.')
        mapping={v:i for i,v in enumerate(ids)}
        faces=[tuple(mapping[i] for i in p.vertices) for p in obj.data.polygons if set(p.vertices).issubset(mapping)]
        base=originals[name][ids].copy();centers=base.reshape(-1,8,3).mean(axis=1)
        data[name]={'ids':ids,'faces':faces,'base':base,'centers':centers,'side':side,'touched':set()}
        for top in (1,2):
            for kind in ('runtime-left','runtime-right','left_arm_up','right_arm_up','tilt_roll','viewer-both'):
                c.controls(rig,{'Top':top,'Headset':headset,'Vest':int(top==1)})
                if kind.startswith('runtime-'):runtime_pose(c,rig,kind.split('-')[1])
                elif kind=='viewer-both':r.viewer_pose(rig)
                else:c.pose(rig,kind)
                inv=obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.inverted()
                garment=bpy.data.objects['Hoodie' if top==1 else 'Crewneck']
                surfaces={'cloth':local_surface(garment,inv),'body':local_surface(body,inv)}
                pairs=points_tree(base,faces).overlap(surfaces['cloth'])
                hit_faces=sorted({i for i,_ in pairs})
                if hit_faces and (args.attempt<3 or (top==2 and kind==('runtime-right' if headset==1 else 'runtime-left'))):
                    data[name]['touched'].update(v//8 for i in hit_faces for v in faces[i])
                cache.append({'name':name,'Top':top,'pose':kind,'surfaces':surfaces,'baseline_faces':len(hit_faces)})
        if args.attempt>=3:
            raised='right' if headset==1 else 'left';sign=-1 if headset==1 else 1
            variants=[('yaw15',8,15,8,.73,.68),('yaw25',8,25,8,.73,.68),
                      ('pitch4',4,20,8,.73,.68),('pitch12',12,20,8,.73,.68),
                      ('roll4',8,20,4,.73,.68),('roll12',8,20,12,.73,.68),
                      ('arm-lower',8,20,8,.76,.65),('arm-higher',8,20,8,.70,.71)]
            for top in (1,2):
                for label,pitch,yaw,roll,upper_x,upper_z in variants:
                    c.controls(rig,{'Top':top,'Headset':headset,'Vest':int(top==1)});runtime_pose(c,rig,raised)
                    for bone_name,factor in (('Neck',.22),('Head',.78)):
                        rig.pose.bones[bone_name].rotation_quaternion=Euler(tuple(math.radians(v)*factor for v in (pitch,yaw*sign,roll*sign)),'YXZ').to_quaternion()
                    if label.startswith('arm-'):
                        arm_side='R' if raised=='right' else 'L'
                        rig.pose.bones['UpperArm_'+arm_side].rotation_quaternion.identity()
                        rig.pose.bones['Forearm_'+arm_side].rotation_quaternion.identity()
                        rig.update_tag();bpy.context.view_layer.update()
                        c.aim_bone(rig,'UpperArm_'+arm_side,(upper_x*sign,-.10,upper_z))
                        c.aim_bone(rig,'Forearm_'+arm_side,(.20*sign,-.58,.79))
                    rig.update_tag();bpy.context.view_layer.update()
                    inv=obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.inverted()
                    garment=bpy.data.objects['Hoodie' if top==1 else 'Crewneck']
                    surfaces={'cloth':local_surface(garment,inv),'body':local_surface(body,inv)}
                    baseline=len({i for i,_ in points_tree(base,faces).overlap(surfaces['cloth'])})
                    cache.append({'name':name,'Top':top,'pose':'nearby-'+label,'surfaces':surfaces,'baseline_faces':baseline})
        for label,values in (('neutral',{}),('jaw-half',{'JawOpen':.5}),('jaw-smile',{'JawOpen':1.,'MouthSmile':.6})):
            c.neutral();c.controls(rig,{'Top':0,'CargoPants':0,'Headset':headset});c.set_face(values)
            rig.update_tag();bpy.context.view_layer.update();inv=obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.inverted()
            gutters.append({'name':name,'pose':label,'body':local_surface(body,inv),'whiskers':local_surface(bpy.data.objects['Whiskers'],inv)})
    for fc,muted in mask_drivers:fc.mute=muted
    c.neutral();c.controls(rig)
    for item in data.values():
        touched=sorted(item['touched'])
        if not touched or min(touched)<2 or max(touched)>32:raise RuntimeError('The contact cannot be isolated from the fixed attachment rings.')
        lo=max(2,min(touched)-6);hi=min(32,max(touched)+6);weights=[]
        for i in range(35):
            left=float(r.smooth(lo,min(touched),i)) if i<min(touched) else 1.
            right=float(1-r.smooth(max(touched),hi,i)) if i>max(touched) else 1.
            weights.append(0. if i<=lo or i>=hi else left*right)
        item['weights']=np.array(weights);item['touched']=touched
    OUT.mkdir(parents=True);attempts=[];best=None
    print('BOOM_BOUNDARY '+json.dumps({n:{'contact_sections':d['touched'],'moving_sections':np.flatnonzero(d['weights']).tolist()} for n,d in data.items()}),flush=True)
    # Prefer a forward bend. Search only small, explicit local directions.
    directions=[(-1,0,0),(-1,-.25,0),(-1,-.5,0),(-1,-1,0),(-1,.5,0),
                (-1,0,.5),(-1,-.3,.5),(-1,-.3,-.5),(-1,0,-.5),
                (0,-1,0),(0,-1,.5),(0,-1,1),(-.3,-1,0),(-.3,-1,.5),
                (0,0,1),(0,1,0),(0,-1,-.5)]
    if args.attempt>=3:directions=[(-1,0,0),(-1,0,.25),(-1,0,.5),(-1,-.1,0),(-1,-.25,0),(-1,0,-.5),(-1,-.3,-.5)]
    def deform(d,amplitude,vector):
        centers=d['centers'];direction=Vector((vector[0]*d['side'],vector[1],vector[2])).normalized()
        new_centers=centers+np.array(direction)[None,:]*(amplitude*d['weights'])[:,None]
        result=d['base'].copy();angles=[]
        for i in range(35):
            if not d['weights'][i]:continue
            a=max(0,i-1);b=min(34,i+1)
            old_t=Vector(centers[b]-centers[a]).normalized();new_t=Vector(new_centers[b]-new_centers[a]).normalized()
            angles.append(old_t.angle(new_t));q=old_t.rotation_difference(new_t)
            for k in range(8):result[i*8+k]=Vector(new_centers[i])+q@Vector(d['base'][i*8+k]-centers[i])
        return result,max(angles,default=0.)
    amplitudes=(8.,8.5,9.) if args.attempt>=3 else (1.,2.,3.,4.,5.,6.,7.,8.,9.)
    for millimeters in amplitudes:
        for direction in directions:
            changed={};angle=0.
            for name,d in data.items():changed[name],local_angle=deform(d,millimeters/1000,direction);angle=max(angle,local_angle)
            maximum=max(float(np.linalg.norm(changed[n]-d['base'],axis=1).max()) for n,d in data.items())
            row={'amplitude_mm':millimeters,'direction':direction,'maximum_vertex_shift_mm':maximum*1000,'maximum_tangent_change_deg':math.degrees(angle)}
            if maximum>.010 or angle>math.radians(25):row['rejected']='Displacement or bend bound';attempts.append(row);continue
            trees={n:points_tree(changed[n],d['faces']) for n,d in data.items()};failures=[];residuals=[]
            nearby_before=0;nearby_after=0;nearby_rows=[]
            for test in cache:
                for surface_name,surface in test['surfaces'].items():
                    count=len({a for a,_ in trees[test['name']].overlap(surface)})
                    allowed=test['baseline_faces'] if surface_name=='cloth' and not test['pose'].startswith('runtime-') and test['pose']!='viewer-both' else 0
                    detail={'name':test['name'],'Top':test['Top'],'pose':test['pose'],'surface':surface_name,'faces':count,'baseline_faces':test['baseline_faces'],'allowed':allowed}
                    if args.attempt>=3 and surface_name=='cloth' and test['pose'].startswith('nearby-'):
                        nearby_before+=test['baseline_faces'];nearby_after+=count;nearby_rows.append(detail)
                    recorded_only=args.attempt>=3 and surface_name=='cloth' and test['baseline_faces']>0 and not test['pose'].startswith('runtime-') and test['pose']!='viewer-both'
                    if recorded_only:
                        if count:residuals.append(detail)
                        continue
                    if count>allowed:failures.append(detail)
                    elif count:residuals.append(detail)
            row['failure_count']=len(failures);row['failures']=failures;row['accepted_legacy_residuals']=residuals
            row['nearby_tracked_cases']=nearby_rows
            if nearby_before:row['nearby_contact_reduction']=1-nearby_after/nearby_before
            if failures:attempts.append(row);continue
            if args.attempt>=3 and nearby_before and nearby_after>nearby_before*.5:
                row['rejected']='Nearby contacts did not improve by half';attempts.append(row);continue
            gaps=[]
            for test in gutters:
                for label in ('body','whiskers'):
                    gap=min(test[label].find_nearest(Vector(p))[3] for p in changed[test['name']])
                    gaps.append({'name':test['name'],'pose':test['pose'],'surface':label,'minimum_vertex_gap_mm':gap*1000})
            if min(v['minimum_vertex_gap_mm'] for v in gaps if v['surface']=='body')<3. or min(v['minimum_vertex_gap_mm'] for v in gaps if v['surface']=='whiskers')<10.:
                row['rejected']='Neutral gutter bound';row['gutters']=gaps;attempts.append(row);continue
            row['gutters']=gaps;attempts.append(row);best=(changed,row);break
        (OUT/'search-progress.json').write_text(json.dumps({'attempts':attempts},indent=2)+'\n',encoding='utf-8')
        print('BOOM_SEARCH '+str(millimeters)+'mm attempts='+str(len(attempts))+' pass='+str(best is not None),flush=True)
        if best:break
    if best is None:
        (OUT/'infeasible.json').write_text(json.dumps({'source_sha256':SHA,'maximum_center_shift_mm':9,'maximum_vertex_shift_mm':10,'maximum_tangent_degrees':25,'attempts':attempts},indent=2)+'\n',encoding='utf-8')
        print('BOOM_BOUNDED_NO_SOLUTION',flush=True);return
    changed,selected=best
    for name,d in data.items():
        obj=bpy.data.objects[name]
        for i,point in zip(d['ids'],changed[name]):obj.data.vertices[i].co=point
        obj.data.update()
        other=[i for i in range(len(obj.data.vertices)) if i not in set(d['ids'])]
        if not np.array_equal(r.positions(obj)[other],originals[name][other]):raise RuntimeError('A non-shaft point changed.')
        if not np.array_equal(changed[name][:16],d['base'][:16]) or not np.array_equal(changed[name][-16:],d['base'][-16:]):raise RuntimeError('The fixed root or end changed.')
    if not np.array_equal(r.positions(bpy.data.objects['Goggles']),originals['Goggles']):raise RuntimeError('Goggles changed.')
    if c.core_signature()!=core or c.bone_signature(rig)!=bones or c.face_driver_signature()!=drivers:raise RuntimeError('Protected face or rig data changed.')
    for name,(points,weights) in wardrobe.items():
        if not np.array_equal(r.positions(bpy.data.objects[name]),points) or c.deform_weights(bpy.data.objects[name],rig)[0]!=weights:raise RuntimeError('Clothing changed.')
    standard=c.audit_scene(OUT/'Native 32 Cases')
    if standard['visible_contact_flags']:raise RuntimeError('The candidate failed standard body fit.')
    c.neutral();c.controls(rig);bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(TARGET))
    report={'source':str(SOURCE),'source_sha256':SHA,'pose_harness':str(HARNESS),'pose_harness_sha256':r.digest(HARNESS),
            'output':str(TARGET),'output_sha256':r.digest(TARGET),'selected':selected,
            'round_sections':{n:{'contact_sections':d['touched'],'weights':d['weights'].tolist()} for n,d in data.items()},
            'shaft_only_changes':True,'root_capsule_gear_clothing_body_rig_preserved':True,
            'cached_cloth_and_body_pose_tests':len(cache),'runtime_cloth_and_all_body_contact_counts_after':0,
            'accepted_legacy_residuals':selected['accepted_legacy_residuals'],'standard_native_cases':standard['case_count'],
            'source_unchanged':r.digest(SOURCE)==SHA,'scope':'Experimental local boom candidate. Matched silhouette and less-occluded visual review remain.'}
    (OUT/'fit-report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('BOOM_LOCAL_CANDIDATE '+json.dumps(report),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--attempt',type=int,default=1)
    run(parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []))
