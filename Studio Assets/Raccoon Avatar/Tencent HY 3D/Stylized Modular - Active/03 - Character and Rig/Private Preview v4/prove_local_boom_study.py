"""Correct the nearby-arm sweep and compare frozen v4 with the shaft study."""
import importlib.util
import json
import math
from pathlib import Path

import bpy
from mathutils import Euler,Vector

BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
REVIEW=ACTIVE/'05 - Review Previews'/'Private Preview v4'
SOURCES=[('v4',BUILD/'Raccoon - Dressed Master v4.blend','a1b1373be0290da583b5004cd63fcc0f18a0a553b9d85649cd8afaa34161ff21'),
         ('study',BUILD/'Raccoon - Dressed Master v5 - Boom Fit Study.blend','b8801f2ecc695cfce6b31ff127f61a15a5c4380884294812e54ea71695adbe52')]
OUT=REVIEW/'Stage 5 - Local Boom Fit Study'/'Attempt 03'/'Corrected Proof'
VARIANTS=[('base',8,20,8,.73,.68),('yaw15',8,15,8,.73,.68),('yaw25',8,25,8,.73,.68),
          ('pitch4',4,20,8,.73,.68),('pitch12',12,20,8,.73,.68),('roll4',8,20,4,.73,.68),
          ('roll12',8,20,12,.73,.68),('arm-lower',8,20,8,.76,.65),('arm-higher',8,20,8,.70,.71)]


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def posed(c,rig,top,headset,variant):
    label,pitch,yaw,roll,ux,uz=variant;sign=-1 if headset==1 else 1;side='R' if headset==1 else 'L'
    c.controls(rig,{'Top':top,'Headset':headset,'Vest':int(top==1)});c.pose(rig,'right_arm_up' if headset==1 else 'left_arm_up')
    for name,factor in (('Neck',.22),('Head',.78)):
        rig.pose.bones[name].rotation_quaternion=Euler(tuple(math.radians(v)*factor for v in (pitch,yaw*sign,roll*sign)),'YXZ').to_quaternion()
    if label.startswith('arm-'):
        for name in ('UpperArm_','Forearm_'):rig.pose.bones[name+side].rotation_quaternion.identity()
        rig.update_tag();bpy.context.view_layer.update()
        c.aim_bone(rig,'UpperArm_'+side,(ux*sign,-.10,uz));c.aim_bone(rig,'Forearm_'+side,(.20*sign,-.58,.79))
    rig.update_tag();bpy.context.view_layer.update()
    actual=(rig.pose.bones['UpperArm_'+side].tail-rig.pose.bones['UpperArm_'+side].head).normalized()
    desired=Vector((ux*sign,-.10,uz)).normalized()
    if actual.dot(desired)<.99999:raise RuntimeError('Nearby arm direction does not match the intended world vector.')
    return actual


def boom_count(c,gear,tree):
    return sum(value for name,value in c.overlap_components(gear,tree).items() if name.startswith('Curved cheek boom'))


def ray_votes(tree,point):
    directions=[Vector(v).normalized() for v in ((1,0,0),(-1,0,0),(0,1,0),(0,-1,0),(0,0,1),(0,0,-1),(1,1,1),(-1,1,1),(1,-1,1))]
    votes=0
    for direction in directions:
        origin=point.copy();count=0;travel=0.
        for _ in range(64):
            hit,_,_,_=tree.ray_cast(origin,direction,2.-travel)
            if hit is None:break
            count+=1;distance=(hit-origin).length+.00002;travel+=distance;origin=hit+direction*.00002
            if travel>=2.:break
        votes+=count%2
    return votes


def numeric(c,r,label,path,sha):
    if r.digest(path)!=sha:raise RuntimeError('A frozen comparison input changed.')
    bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False)
    rig=bpy.data.objects['RaccoonRig'];body=bpy.data.objects['RaccoonBody'];rows=[];gutters=[]
    muted=[(fc,fc.mute) for fc in body.animation_data.drivers if 'modifiers[' in fc.data_path and 'Hide under ' in fc.data_path]
    for fc,_ in muted:fc.mute=True
    for mod in body.modifiers:
        if mod.type=='MASK':mod.show_viewport=False;mod.show_render=False
    for headset,name in ((1,'Headset_Teal'),(2,'Headset_B')):
        gear=bpy.data.objects[name]
        for top in (1,2):
            for variant in VARIANTS:
                actual=posed(c,rig,top,headset,variant);cloth=bpy.data.objects['Hoodie' if top==1 else 'Crewneck']
                rows.append({'Top':top,'Headset':headset,'variant':variant[0],'actual_upper_world':list(actual),
                             'cloth_faces':boom_count(c,gear,c.evaluated_tree(cloth)),
                             'body_faces':boom_count(c,gear,c.evaluated_tree(body))})
        group=next(g for g in gear.vertex_groups if g.name.startswith('Curved cheek boom'))
        ids=sorted(v.index for v in gear.data.vertices if any(g.group==group.index and g.weight>.5 for g in v.groups))
        for pose,values in [('neutral',{}),('jaw-half',{'JawOpen':.5}),('jaw-smile',{'JawOpen':1.,'MouthSmile':.6})]:
            c.neutral();c.controls(rig,{'Top':0,'CargoPants':0,'Headset':headset});c.set_face(values);rig.update_tag();bpy.context.view_layer.update()
            tree=c.evaluated_tree(body);whisker=c.evaluated_tree(bpy.data.objects['Whiskers'])
            ev=gear.evaluated_get(bpy.context.evaluated_depsgraph_get());points=[ev.matrix_world@gear.data.vertices[i].co for i in ids]
            signed=[]
            for point in points:
                closest,normal,_,distance=tree.find_nearest(point)
                signed.append(distance if (point-closest).dot(normal)>=0 else -distance)
            centers=[sum(points[i:i+8],Vector())/8 for i in range(0,len(points),8)]
            votes=[{'ring':i,'inside_votes_of_9':ray_votes(tree,point)} for i,point in enumerate(centers) if 9<=i<=25] if pose=='neutral' else []
            gutters.append({'Headset':headset,'pose':pose,'minimum_signed_body_gap_mm':min(signed)*1000,
                            'minimum_unsigned_body_gap_mm':min(abs(v) for v in signed)*1000,
                            'negative_normal_samples':sum(v<-.00005 for v in signed),
                            'minimum_whisker_gap_mm':min(whisker.find_nearest(point)[3] for point in points)*1000,
                            'center_ray_parity':votes})
    for fc,state in muted:fc.mute=state
    return {'label':label,'source':str(path),'sha256':sha,'cases':rows,'gutters':gutters}


def choose_angle(c,rig,camera,review):
    posed(c,rig,2,1,VARIANTS[0]);gear=bpy.data.objects['Headset_Teal'];cloth=bpy.data.objects['Crewneck']
    face_ids={i for i,_ in c.evaluated_tree(gear).overlap(c.evaluated_tree(cloth))}
    ev=gear.evaluated_get(bpy.context.evaluated_depsgraph_get());mesh=ev.to_mesh()
    try:centers=[sum((ev.matrix_world@mesh.vertices[j].co for j in mesh.polygons[i].vertices),Vector())/len(mesh.polygons[i].vertices) for i in face_ids]
    finally:ev.to_mesh_clear()
    target=Vector((0,-.035,.84));dg=bpy.context.evaluated_depsgraph_get();rows=[]
    for yaw in (-150,-120,-100,-80,-60,-34,0,34,60,80,100,120,150,180):
        angle=math.radians(yaw);camera.location=target+Vector((2.7*math.sin(angle),-2.7*math.cos(angle),.15));review.aim(camera,target)
        direction=(target-camera.location).normalized();separations=[];own=0;near=0
        for center in centers:
            hit,point,_,_,obj,_=bpy.context.scene.ray_cast(dg,center-direction*3,direction,distance=3.02)
            if hit:
                distance=(point-center).length*1000;separations.append(distance);own+=obj.name==gear.name
                near+=obj.name==gear.name and distance<10.
        rows.append({'yaw':yaw,'first_headset_faces':own,'near_contact_headset_hits':near,'mean_occlusion_mm':sum(separations)/len(separations) if separations else 1e9})
    best=min(rows,key=lambda row:(-row['near_contact_headset_hits'],row['mean_occlusion_mm']))
    return best['yaw'],rows


def run():
    c=load('corrected_boom_checks',BUILD/'check_v4_stage5_v1.py');r=load('corrected_boom_repair',BUILD/'repair_v4_dressed_v2.py')
    review=load('corrected_boom_camera',REVIEW/'render_v4_audit.py')
    if OUT.exists():raise RuntimeError('Preserve the corrected comparison proof.')
    OUT.mkdir(parents=True)
    numeric_rows=[numeric(c,r,*source) for source in SOURCES]
    before,after=numeric_rows
    comparisons=[]
    for old,new in zip(before['cases'],after['cases']):
        comparisons.append({'Top':old['Top'],'Headset':old['Headset'],'variant':old['variant'],
                            'v4_cloth_faces':old['cloth_faces'],'study_cloth_faces':new['cloth_faces'],
                            'v4_body_faces':old['body_faces'],'study_body_faces':new['body_faces']})
    before_total=sum(v['v4_cloth_faces'] for v in comparisons);after_total=sum(v['study_cloth_faces'] for v in comparisons)
    result={'sources':numeric_rows,'comparisons':comparisons,'v4_total_cloth_faces':before_total,'study_total_cloth_faces':after_total,
            'fraction_reduction':1-after_total/before_total if before_total else None,
            'new_cloth_contact_cases':[v for v in comparisons if not v['v4_cloth_faces'] and v['study_cloth_faces']],
            'setup_correction':'This report supersedes nearby rows in the initial fit-report. Arm variants reset their selected bones before aiming; all actual upper vectors are asserted.',
            'script_sha256':r.digest(Path(__file__)),'renders':[]}
    (OUT/'corrected-sweep.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print('CORRECTED_BOOM_SWEEP '+json.dumps({k:result[k] for k in ('v4_total_cloth_faces','study_total_cloth_faces','fraction_reduction','new_cloth_contact_cases')}),flush=True)
    chosen_yaw=None
    for label,path,sha in SOURCES:
        bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False);scene,_=review.setup(True);scene.cycles.samples=6
        rig=bpy.data.objects['RaccoonRig'];camera=bpy.data.objects['V4 camera three-quarter'];scene.camera=camera
        if chosen_yaw is None:chosen_yaw,sweep=choose_angle(c,rig,camera,review);result['less_occluded_camera_sweep']=sweep;result['chosen_yaw']=chosen_yaw
        for fixture in ('portrait','runtime-teal','runtime-burgundy','native-teal'):
            c.neutral()
            if fixture=='portrait':
                c.controls(rig);c.set_face({'JawOpen':.32,'MouthSmile':.72})
                for side in ('L','R'):rig.pose.bones['Eye_'+side].rotation_quaternion=Euler((0,math.radians(5),0)).to_quaternion()
                rig.update_tag();bpy.context.view_layer.update();target=Vector((0,-.035,.85));yaw=-34;scale=.63;exposure=-1.38
            else:
                headset=2 if fixture=='runtime-burgundy' else 1
                if fixture=='native-teal':c.controls(rig,{'Top':2,'Headset':1,'Vest':0});c.pose(rig,'right_arm_up')
                else:posed(c,rig,2,headset,VARIANTS[0])
                target=Vector((0,-.035,.84));yaw=-chosen_yaw if headset==2 else chosen_yaw;scale=.86;exposure=-.3
            angle=math.radians(yaw);camera.location=target+Vector((2.7*math.sin(angle),-2.7*math.cos(angle),.15));review.aim(camera,target)
            camera.data.ortho_scale=scale;scene.view_settings.exposure=exposure;frame=OUT/(label+'-'+fixture+'.png');scene.render.filepath=str(frame)
            bpy.ops.render.render(write_still=True)
            result['renders'].append({'file':frame.name,'sha256':r.digest(frame),'source_sha256':sha,'fixture':fixture,'yaw':yaw})
            (OUT/'comparison-manifest.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
            print('BOOM_COMPARISON_READY '+frame.name,flush=True)
    result['sources_unchanged']=all(r.digest(path)==sha for _,path,sha in SOURCES)
    (OUT/'comparison-manifest.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':run()
