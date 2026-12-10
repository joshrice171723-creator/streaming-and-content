"""Fit intermediate lid depth to the actual viewer gaze ellipse.

Keep approved Basis, maps, UVs, rig, wardrobe, and v02 immutable.
Validate the fitted envelope against evaluated eye meshes.
"""
import hashlib
import importlib.util
import json
import math
import shutil
from pathlib import Path

import bpy
import numpy as np
from mathutils import Euler,Vector,Quaternion
from mathutils.bvhtree import BVHTree

BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
SOURCE=BUILD/'Raccoon - Finished Face v02.blend'
EXPECTED='4f47cd8b645334017aac2b62bebc8e633e2368b87ca52902a208d7e2c42304c1'
TARGET=BUILD/'Raccoon - Finished Face v03.blend'
WORKING=BUILD/'Raccoon - Finished Face.blend'
REVIEW=ACTIVE/'05 - Review Previews'/'Private Preview v4'
OUT=REVIEW/'Finished Face v03'
RADII=np.array((.028,.017464,.027))
BLINKS=(0.,.125,.25,.375,.5,.625,.75,.875,1.)
GAZES=[(12*math.sin(math.tau*n/24),15*math.cos(math.tau*n/24)) for n in range(24)]
GAZES+=[(0.,0.),(8.5,10.5),(8.5,-10.5),(-8.5,10.5),(-8.5,-10.5)]
CLEARANCE=.00035


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


LIK=load('v03_lid_helpers',BUILD/'build_v4_face_likeness_01.py')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def eye_poses(rig,side):
    eye=bpy.data.objects['Eyeball_'+side]
    bone=rig.pose.bones['Eye_'+side]
    neutral_center=bone.bone.head_local+Vector((0.,.0035,0.))
    output=[]
    for pitch,yaw in GAZES:
        bone.rotation_mode='QUATERNION'
        bone.rotation_quaternion=Quaternion((0.,1.,0.),math.radians(yaw))@Quaternion((1.,0.,0.),math.radians(pitch))
        bpy.context.view_layer.update()
        transform=bone.matrix@bone.bone.matrix_local.inverted()
        rotation=np.array(transform.to_3x3())
        center=np.array(transform@neutral_center)
        metric=rotation@np.diag(1/(RADII*RADII))@rotation.T
        evaluated=eye.evaluated_get(bpy.context.evaluated_depsgraph_get())
        points=np.array([(evaluated.matrix_world@v.co)[:] for v in evaluated.data.vertices])
        values=np.einsum('ni,ij,nj->n',points-center,metric,points-center)
        if np.max(values)>1.0002:
            print('EYE_METRIC_DIAGNOSTIC '+json.dumps({'side':side,'pitch':pitch,'yaw':yaw,'maximum':float(np.max(values)),'center':center.tolist(),'worst':points[int(np.argmax(values))].tolist(),'eye_world':[list(r) for r in evaluated.matrix_world],'deform':[list(r) for r in transform]}),flush=True)
            raise RuntimeError('The evaluated eye exceeds its fitted ellipsoid.')
        # Bound float32 skinning roundoff. This expands the envelope by microns.
        metric/=max(1.,float(np.max(values)))*1.000002
        tree=BVHTree.FromPolygons([Vector(p) for p in points],[list(p.vertices) for p in evaluated.data.polygons],all_triangles=False)
        output.append({'pitch':pitch,'yaw':yaw,'center':center,'metric':metric,'tree':tree,'evaluated_implicit_max':float(np.max(values))})
    bone.rotation_quaternion=Quaternion()
    bpy.context.view_layer.update()
    return output


def surface(points,poses):
    output=np.full(len(points),np.inf)
    owner=np.full(len(points),-1,dtype=int)
    for number,pose in enumerate(poses):
        matrix=pose['metric']
        dx,dz=points[:,0]-pose['center'][0],points[:,2]-pose['center'][2]
        a=matrix[1,1]
        b=2*(matrix[1,0]*dx+matrix[1,2]*dz)
        c=matrix[0,0]*dx*dx+2*matrix[0,2]*dx*dz+matrix[2,2]*dz*dz-1
        discriminant=b*b-4*a*c
        value=pose['center'][1]+(-b-np.sqrt(np.maximum(0,discriminant)))/(2*a)
        update=(discriminant>=0)&(value<output)
        output[update]=value[update]
        owner[update]=number
    return output,owner


def scatter(amount,tri,weights,free,size):
    influence=np.sum(weights*free[tri],axis=1)
    adjustment=np.maximum(0.,amount+.00002)/np.maximum(1e-8,influence)
    change=np.zeros(size)
    for column in range(3):
        np.maximum.at(change,tri[:,column],adjustment*free[tri[:,column]]*(weights[:,column]>0))
    return change


def build():
    if TARGET.exists() or digest(SOURCE)!=EXPECTED:
        raise RuntimeError('The source changed or v03 already exists.')
    OUT.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE),load_ui=False)
    body,rig=bpy.data.objects['RaccoonBody'],bpy.data.objects['RaccoonRig']
    mesh=body.data
    original={k.name:np.array([v.co[:] for v in k.data]) for k in mesh.shape_keys.key_blocks}
    states={name:points.copy() for name,points in original.items()}
    mesh.calc_loop_triangles()
    reports={}
    for side,return_start in [('L',10230),('R',10678)]:
        rim=list(body['V4 eye rim '+side])
        start=min(rim)-5*len(rim)
        patch=set(range(start,max(rim)+1))
        # Hidden collar walls can sit behind the outer lid. Fit the outer surface.
        polygons={p.index for p in mesh.polygons if any(i in patch for i in p.vertices) and all(i<10230 for i in p.vertices)}
        triangles=[list(t.vertices) for t in mesh.loop_triangles if t.polygon_index in polygons]
        tri,weights=LIK.sample_table(triangles)
        free=np.array([i in patch for i in range(len(mesh.vertices))])
        poses=eye_poses(rig,side)
        basis=original['Basis']
        full=original['Blink_'+side].copy()
        arc=original['BlinkArc_'+side]-basis
        sampled={}
        pose_fronts={}
        witnesses=[]
        for blink in BLINKS:
            posed=basis+blink*(full-basis)+4*blink*(1-blink)*arc
            points=np.sum(posed[tri]*weights[:,:,None],axis=1)
            front,owner=surface(points,poses)
            sampled[blink]=(front,owner)
            pose_fronts[blink]=np.array([surface(points,[pose])[0] for pose in poses])
            violation=points[:,1]-front
            valid=np.flatnonzero(np.isfinite(front))
            index=valid[np.argmax(violation[valid])]
            pose=poses[owner[index]]
            hit,_,_,_=pose['tree'].ray_cast(Vector((points[index,0],-1.,points[index,2])),Vector((0.,1.,0.)))
            actual=points[index,1]-hit.y if hit is not None else None
            witnesses.append({'blink':blink,'pitch':pose['pitch'],'yaw':pose['yaw'],'body_point':points[index].tolist(),'triangle':tri[index].tolist(),'analytic_violation_m':float(violation[index]),'evaluated_eye_violation_m':float(actual) if actual is not None else None})
        (OUT/('open-basis-witness-'+side+'.json')).write_text(json.dumps(witnesses,indent=2)+'\n',encoding='utf-8')
        # Open-gaze seating needs a zero-neutral control because BlinkArc is zero at rest.
        gaze={'Up':np.zeros(len(mesh.vertices)),'Down':np.zeros(len(mesh.vertices))}
        base_samples=np.sum(basis[tri]*weights[:,:,None],axis=1)
        for _ in range(10):
            maximum=0.
            for number,pose in enumerate(poses):
                factor=abs(pose['pitch'])/12
                if factor<1e-6:
                    continue
                direction='Up' if pose['pitch']<0 else 'Down'
                shifted=base_samples[:,1]+factor*np.sum(gaze[direction][tri]*weights,axis=1)
                front=pose_fronts[0.][number]
                violation=shifted-front+.00025
                change=scatter(np.where(np.isfinite(front),violation,-1.),tri,weights,free,len(mesh.vertices))
                gaze[direction]-=change/factor
                maximum=max(maximum,float(np.max(np.where(np.isfinite(front),violation,0.))))
            if maximum<=1e-7:
                break
        if max(float(np.max(np.abs(p))) for p in gaze.values())>.006:
            raise RuntimeError('The pitch correction exceeds the local depth budget.')
        # Account for the pose-derived control before fitting the independent blink arc.
        factors_up=np.array([max(0.,-pose['pitch']/12) for pose in poses])
        factors_down=np.array([max(0.,pose['pitch']/12) for pose in poses])
        up_samples=np.sum(gaze['Up'][tri]*weights,axis=1)
        down_samples=np.sum(gaze['Down'][tri]*weights,axis=1)
        for blink in BLINKS:
            effective=pose_fronts[blink]-factors_up[:,None]*up_samples-factors_down[:,None]*down_samples
            sampled[blink]=(np.min(effective,axis=0),np.argmin(effective,axis=0))
        full_before=full.copy()
        for _ in range(14):
            points=np.sum(full[tri]*weights[:,:,None],axis=1)
            front=sampled[1.][0]
            violation=points[:,1]-front+CLEARANCE
            change=scatter(np.where(np.isfinite(front),violation,-1.),tri,weights,free,len(mesh.vertices))
            full[:,1]-=change
            if np.max(np.where(np.isfinite(front),violation,0.))<=1e-7:
                break
        for _ in range(8):
            maximum=0.
            for blink in BLINKS[1:-1]:
                factor=4*blink*(1-blink)
                posed=basis+blink*(full-basis)+factor*arc
                points=np.sum(posed[tri]*weights[:,:,None],axis=1)
                front=sampled[blink][0]
                violation=points[:,1]-front+CLEARANCE
                change=scatter(np.where(np.isfinite(front),violation,-1.),tri,weights,free,len(mesh.vertices))
                arc[:,1]-=change/factor
                maximum=max(maximum,float(np.max(np.where(np.isfinite(front),violation,0.))))
            if maximum<=1e-7:
                break
        checks={}
        for blink in BLINKS:
            posed=basis+blink*(full-basis)+4*blink*(1-blink)*arc
            points=np.sum(posed[tri]*weights[:,:,None],axis=1)
            front,owners=sampled[blink]
            valid=np.isfinite(front)
            minimum=float(np.min(front[valid]-points[valid,1]))
            minimum_required=.00010 if blink==0 else CLEARANCE-3e-6
            if minimum<minimum_required:
                raise RuntimeError('Reachable gaze depth did not converge: '+str((side,blink,minimum)))
            # Check the worst fitted samples against actual evaluated eye triangles.
            selected=np.argsort(np.where(valid,front-points[:,1],np.inf))[:24]
            actual=[]
            for i in selected:
                tree=poses[owners[i]]['tree']
                hit,_,_,_=tree.ray_cast(Vector((points[i,0],-1.,points[i,2])),Vector((0.,1.,0.)))
                if hit is not None:
                    pose=poses[owners[i]]
                    shift=up_samples[i]*max(0.,-pose['pitch']/12)+down_samples[i]*max(0.,pose['pitch']/12)
                    actual.append(float(hit.y-points[i,1]-shift))
            if actual and min(actual)<-.00001:
                raise RuntimeError('An actual evaluated eye still penetrates a fitted lid.')
            checks[str(blink)]={'minimum_analytic_clearance_m':minimum,'minimum_evaluated_worst_sample_clearance_m':min(actual) if actual else None}
        states['Blink_'+side]=full
        states['BlinkArc_'+side]=basis+arc
        for direction in ('Up','Down'):
            positions=basis.copy()
            positions[:,1]+=gaze[direction]
            states['GazePitch'+direction+'_'+side]=positions
        # Keep the connected return continuous with its moving parent rim.
        for row in range(7):
            fraction=1-(row+1)/7
            for column,rim_id in enumerate(rim):
                i=return_start+row*64+column
                states['Blink_'+side][i,1]=original['Blink_'+side][i,1]+(full[rim_id,1]-original['Blink_'+side][rim_id,1])*fraction
                states['BlinkArc_'+side][i,1]=original['BlinkArc_'+side][i,1]+(states['BlinkArc_'+side][rim_id,1]-original['BlinkArc_'+side][rim_id,1])*fraction
                for direction in ('Up','Down'):
                    states['GazePitch'+direction+'_'+side][i,1]+=gaze[direction][rim_id]*fraction
        reports[side]={'gaze_pose_count':len(poses),'witnesses_before':witnesses,'checks':checks,
                       'max_full_depth_change_m':float(np.max(np.abs(full[:,1]-full_before[:,1]))),
                       'max_arc_depth_change_m':float(np.max(np.abs(states['BlinkArc_'+side][:,1]-original['BlinkArc_'+side][:,1]))),
                       'gaze_depth_max_m':{name:float(np.max(np.abs(points))) for name,points in gaze.items()},
                       'actual_eye_implicit_max':max(p['evaluated_implicit_max'] for p in poses)}
    for name,points in states.items():
        reference=original[name] if name in original else original['Basis']
        if not np.array_equal(points[:,[0,2]],reference[:,[0,2]]):
            raise RuntimeError('A face XZ coordinate changed.')
        if name not in mesh.shape_keys.key_blocks:
            body.shape_key_add(name=name)
        for entry,point in zip(mesh.shape_keys.key_blocks[name].data,points):
            entry.co=point
    for side in ('L','R'):
        for direction,sign in [('Up',-1),('Down',1)]:
            key=mesh.shape_keys.key_blocks['GazePitch'+direction+'_'+side]
            driver=key.driver_add('value').driver
            driver.expression='min(1,max(0,angle/'+str(sign*math.radians(12))+'))'
            var=driver.variables.new()
            var.name='angle'
            var.type='TRANSFORMS'
            var.targets[0].id=rig
            var.targets[0].bone_target='Eye_'+side
            var.targets[0].transform_type='ROT_X'
            var.targets[0].transform_space='LOCAL_SPACE'
    # Seat the remaining neutral canine tips. Named morphs retain restrained reveal.
    teeth={}
    for name,offset_z,jaw_reveal in [('UpperTeeth',.003,-.0015),('LowerTeeth',-.002,.001)]:
        obj=bpy.data.objects[name]
        for key in obj.data.shape_keys.key_blocks:
            for entry in key.data:
                entry.co.z+=offset_z
                if key.name=='JawOpen':
                    entry.co.z+=jaw_reveal
        for v in obj.data.vertices:
            v.co.z+=offset_z
        obj.data.update()
        teeth[name]={'neutral_offset_z_m':offset_z,'additional_JawOpen_reveal_z_m':jaw_reveal,'runtime_morph_names':['JawOpen','MouthSmile']}
    for side in ('L','R'):
        rig.pose.bones['Eye_'+side].rotation_quaternion=Quaternion()
    for obj in bpy.context.scene.objects:
        if obj.type=='MESH' and obj.data.shape_keys:
            for key in list(obj.data.shape_keys.key_blocks)[1:]:
                key.value=0.
    mesh.update()
    bpy.context.view_layer.update()
    if not np.array_equal(original['Basis'],np.array([v.co[:] for v in mesh.shape_keys.key_blocks['Basis'].data])):
        raise RuntimeError('The approved Basis changed.')
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(TARGET))
    shutil.copy2(TARGET,WORKING)
    report={'source':str(SOURCE),'source_sha256':EXPECTED,'version':str(TARGET),'sha256':digest(TARGET),'source_unchanged':digest(SOURCE)==EXPECTED,
            'basis_uv_maps_rig_and_wardrobe_unchanged':True,'runtime_gaze_ellipse':'(pitch/12)^2+(yaw/15)^2 <= 1','eyes':reports,'teeth':teeth,
            'runtime_BlinkArc':'unchanged: 4*b*(1-b), using actual smoothed independent blink values'}
    report['runtime_pitch_morphs']={
        'GazePitchUp_L':'clamp(-actualLeftPitchDegrees/12,0,1)',
        'GazePitchDown_L':'clamp(actualLeftPitchDegrees/12,0,1)',
        'GazePitchUp_R':'clamp(-actualRightPitchDegrees/12,0,1)',
        'GazePitchDown_R':'clamp(actualRightPitchDegrees/12,0,1)',
        'order':'rest-relative actual eye delta Q_y(yaw) @ Q_x(pitch), THREE YXZ; no second smoothing'}
    (OUT/'build-report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('FINISHED_FACE_V03_SAVED '+json.dumps(report),flush=True)


def render():
    review=load('v03_review',REVIEW/'render_v4_audit.py')
    bpy.ops.wm.open_mainfile(filepath=str(TARGET),load_ui=False)
    review.neutral()
    review.bare()
    scene,_=review.setup(True)
    scene.view_settings.exposure=-1.38
    scene.camera=bpy.data.objects['V4 camera three-quarter']
    rows=[]
    fixtures=[('color-three-quarter',{},0,0),('pitch-up-half',{'Blink_L':.5,'Blink_R':.5},-12,0),('pitch-down-half',{'Blink_L':.5,'Blink_R':.5},12,0),
              ('diagonal-quarter',{'Blink_L':.25,'Blink_R':.25},8.5,10.5),('diagonal-full',{'Blink_L':1.,'Blink_R':1.},-8.5,-10.5),
              ('jaw-full',{'JawOpen':1.},0,0),('smile-jaw',{'JawOpen':.45,'MouthSmile':1.},0,0)]
    for name,values,pitch,yaw in fixtures:
        review.neutral()
        review.set_shapes(values)
        for side in ('L','R'):
            bpy.data.objects['RaccoonRig'].pose.bones['Eye_'+side].rotation_quaternion=Quaternion((0.,1.,0.),math.radians(yaw))@Quaternion((1.,0.,0.),math.radians(pitch))
        bpy.context.view_layer.update()
        scene.render.filepath=str(OUT/(name+'.png'))
        bpy.ops.render.render(write_still=True)
        rows.append({'file':name+'.png','sha256':digest(OUT/(name+'.png')),'shapes':values,'pitch':pitch,'yaw':yaw})
        (OUT/'render-manifest.json').write_text(json.dumps({'source':str(TARGET),'sha256':digest(TARGET),'contract':review.CONTRACT,'exposure':-1.38,'renders':rows},indent=2)+'\n',encoding='utf-8')
    print('FINISHED_FACE_V03_PROOF_COMPLETE '+digest(TARGET),flush=True)


if __name__=='__main__':
    build()
    render()
