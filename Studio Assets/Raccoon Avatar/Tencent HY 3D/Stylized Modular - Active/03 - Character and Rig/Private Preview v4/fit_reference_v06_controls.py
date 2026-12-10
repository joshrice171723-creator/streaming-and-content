"""Refit the V06 opening against actual evaluated eyes. Keep C02 immutable."""
import hashlib,importlib.util,json,math
from pathlib import Path
import bpy,numpy as np
from mathutils import Vector

BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
SOURCE=BUILD/'Raccoon - Finished Face v06 Candidate 03.blend'
EXPECTED='807c8211ff02cb967b09be85efdd6b5019c740e47e645ebe0a2b5e624f09ceee'
TARGET=BUILD/'Raccoon - Face v06 Motion Study.blend'
OUT=ACTIVE/'05 - Review Previews'/'Private Preview v4'/'Reference Face v06'/'Motion Study'
def load(name,path):
    s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
G=load('v06_envelope_helpers',BUILD/'finish_v4_face_v03.py')
V6=load('v06_contract_helpers',BUILD/'build_reference_v06.py')
G.RADII=np.array((.028,.017464,.027))
FINAL_TURN=14.

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def build():
    if TARGET.exists() or digest(SOURCE)!=EXPECTED:raise RuntimeError('C02 changed or the motion study exists.')
    OUT.mkdir(parents=True,exist_ok=True)
    v05=BUILD/'Raccoon - Finished Face v05.blend'
    if digest(v05)!='80aad719b629ed31cf26e6e628f6af8389c1449d9ca0105e23d03b9a2f2bc330':raise RuntimeError('Frozen V05 changed.')
    bpy.ops.wm.open_mainfile(filepath=str(v05),load_ui=False)
    globes={s:np.array([v.co[:] for v in bpy.data.objects['Eyeball_'+s].data.vertices]) for s in ('L','R')}
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE),load_ui=False)
    body,rig=bpy.data.objects['RaccoonBody'],bpy.data.objects['RaccoonRig'];mesh=body.data
    before=V6.source_snapshot(body,rig)
    original={k.name:np.array([v.co[:] for v in k.data]) for k in mesh.shape_keys.key_blocks}
    states={name:p.copy() for name,p in original.items()};mesh.calc_loop_triangles();reports={}
    for side,rs in [('L',10230),('R',10678)]:
        center=np.array(rig.data.bones['Eye_'+side].head_local[:])+np.array((0.,.0035,0.));sign=np.sign(center[0]-.0003)
        rim=list(body['V4 eye rim '+side]);start=min(rim)-320;weight=np.zeros(len(mesh.vertices))
        for row,w in enumerate((0.,.24,.48,.72,.89,1.)):weight[start+row*64:start+(row+1)*64]=w
        for row in range(7):weight[rs+row*64:rs+(row+1)*64]=1-(row+1)/7
        theta=sign*math.radians(FINAL_TURN-20)*weight;c,s=np.cos(theta),np.sin(theta)
        for points in states.values():
            dx,dy=points[:,0]-center[0],points[:,1]-center[1]
            points[:,0]=center[0]+c*dx-s*dy;points[:,1]=center[1]+s*dx+c*dy
        eye=bpy.data.objects['Eyeball_'+side]
        for vertex,p in zip(eye.data.vertices,globes[side]):vertex.co=p
        eye.data.update()
    for side,rs in [('L',10230),('R',10678)]:
        rim=list(body['V4 eye rim '+side]);start=min(rim)-320;patch=set(range(start,start+384))
        pids={p.index for p in mesh.polygons if any(i in patch for i in p.vertices) and all(i<10230 for i in p.vertices)}
        tri,weights=G.LIK.sample_table([list(t.vertices) for t in mesh.loop_triangles if t.polygon_index in pids])
        free=np.array([i in patch for i in range(len(mesh.vertices))]);poses=G.eye_poses(rig,side)
        # Keep the open neutral seat clear at every horizontal gaze.
        basis=states['Basis'].copy();old_basis=basis.copy()
        flat=[p for p in poses if abs(p['pitch'])<1e-6]
        for _ in range(12):
            sample=np.sum(basis[tri]*weights[:,:,None],axis=1);front,_=G.surface(sample,flat)
            violation=sample[:,1]-front+.00028
            change=G.scatter(np.where(np.isfinite(front),violation,-1.),tri,weights,free,len(mesh.vertices))
            basis[:,1]-=change
            if np.max(np.where(np.isfinite(front),violation,0.))<1e-7:break
        neutral_delta=basis[:,1]-old_basis[:,1]
        if np.max(np.abs(neutral_delta))>.004:
            worst=int(np.argmax(np.abs(neutral_delta)))
            diagnostic={'side':side,'vertex':worst,'source':old_basis[worst].tolist(),'fitted':basis[worst].tolist(),'delta_y_m':float(neutral_delta[worst]),
                'samples':[{'tri':tri[i].tolist(),'weights':weights[i].tolist(),'source_point':np.sum(old_basis[tri[i]]*weights[i,:,None],axis=0).tolist()} for i in np.flatnonzero(np.any(tri==worst,axis=1))[:12]]}
            (OUT/'neutral-depth-blocker.json').write_text(json.dumps(diagnostic,indent=2)+'\n',encoding='utf-8')
            print('V06_NEUTRAL_DEPTH_BLOCKER '+json.dumps(diagnostic),flush=True)
            raise RuntimeError('The new neutral opening exceeds the 4mm depth budget.')
        for name in states:states[name][:,1]+=neutral_delta
        # The inner return stays attached to the exact parent rim.
        for row in range(7):
            f=1-(row+1)/7
            for col,ri in enumerate(rim):
                i=rs+row*64+col
                for name in states:states[name][i,1]+=neutral_delta[ri]*f
        basis=states['Basis'].copy();full=states['Blink_'+side].copy();full_before=full.copy()
        arc=states['BlinkArc_'+side]-basis;arc_before=arc.copy()
        fronts={}
        for blink in G.BLINKS:
            posed=basis+blink*(full-basis)+4*blink*(1-blink)*arc
            points=np.sum(posed[tri]*weights[:,:,None],axis=1)
            fronts[blink]=np.array([G.surface(points,[pose])[0] for pose in poses])
        gaze={name:np.zeros(len(mesh.vertices)) for name in ('Up','Down')}
        base_samples=np.sum(basis[tri]*weights[:,:,None],axis=1)
        for _ in range(14):
            maximum=0.
            for n,pose in enumerate(poses):
                factor=abs(pose['pitch'])/12
                if factor<1e-6:continue
                direction='Up' if pose['pitch']<0 else 'Down'
                y=base_samples[:,1]+factor*np.sum(gaze[direction][tri]*weights,axis=1)
                front=fronts[0.][n];violation=y-front+.00028
                change=G.scatter(np.where(np.isfinite(front),violation,-1.),tri,weights,free,len(mesh.vertices))
                gaze[direction]-=change/factor
                maximum=max(maximum,float(np.max(np.where(np.isfinite(front),violation,0.))))
            if maximum<1e-7:break
        up=np.sum(gaze['Up'][tri]*weights,axis=1);down=np.sum(gaze['Down'][tri]*weights,axis=1)
        factors_up=np.array([max(0.,-p['pitch']/12) for p in poses]);factors_down=np.array([max(0.,p['pitch']/12) for p in poses])
        bound={blink:np.min(fronts[blink]-factors_up[:,None]*up-factors_down[:,None]*down,axis=0) for blink in G.BLINKS}
        for _ in range(16):
            points=np.sum(full[tri]*weights[:,:,None],axis=1);front=bound[1.];violation=points[:,1]-front+.00035
            change=G.scatter(np.where(np.isfinite(front),violation,-1.),tri,weights,free,len(mesh.vertices));full[:,1]-=change
            if np.max(np.where(np.isfinite(front),violation,0.))<1e-7:break
        for _ in range(12):
            maximum=0.
            for blink in G.BLINKS[1:-1]:
                factor=4*blink*(1-blink);posed=basis+blink*(full-basis)+factor*arc
                points=np.sum(posed[tri]*weights[:,:,None],axis=1);front=bound[blink];violation=points[:,1]-front+.00035
                change=G.scatter(np.where(np.isfinite(front),violation,-1.),tri,weights,free,len(mesh.vertices));arc[:,1]-=change/factor
                maximum=max(maximum,float(np.max(np.where(np.isfinite(front),violation,0.))))
            if maximum<1e-7:break
        checks={}
        for blink in G.BLINKS:
            posed=basis+blink*(full-basis)+4*blink*(1-blink)*arc
            points=np.sum(posed[tri]*weights[:,:,None],axis=1);front=bound[blink];valid=np.isfinite(front)
            minimum=float(np.min(front[valid]-points[valid,1]));required=.00015 if blink==0 else .000347
            if minimum<required:raise RuntimeError('Eye depth did not converge '+str((side,blink,minimum)))
            # The analytic bound uses actual evaluated globe matrices.
            checks[str(blink)]={'minimum_analytic_clearance_m':minimum}
        states['Blink_'+side]=full;states['BlinkArc_'+side]=basis+arc
        for direction in ('Up','Down'):
            states['GazePitch'+direction+'_'+side]=basis.copy()
            states['GazePitch'+direction+'_'+side][:,1]+=gaze[direction]
        for row in range(7):
            f=1-(row+1)/7
            for col,ri in enumerate(rim):
                i=rs+row*64+col
                states['Blink_'+side][i,1]+=(full[ri,1]-full_before[ri,1])*f
                states['BlinkArc_'+side][i,1]+=(arc[ri,1]-arc_before[ri,1])*f
                for direction in ('Up','Down'):states['GazePitch'+direction+'_'+side][i,1]+=gaze[direction][ri]*f
        reports[side]={'pose_count':len(poses),'samples_per_pose':len(tri),'checks':checks,
            'max_neutral_y_refit_m':float(np.max(np.abs(neutral_delta))),
            'max_full_y_refit_m':float(np.max(np.abs(full[:,1]-full_before[:,1]))),
            'max_arc_y_refit_m':float(np.max(np.abs(arc[:,1]-arc_before[:,1]))),
            'pitch_depth_max_m':{n:float(np.max(np.abs(v))) for n,v in gaze.items()}}
        print('V06_EYE_FITTED '+side+' '+json.dumps(reports[side]),flush=True)
    for name,points in states.items():
        for entry,p in zip(mesh.shape_keys.key_blocks[name].data,points):entry.co=p
    for vertex,p in zip(mesh.vertices,states['Basis']):vertex.co=p
    mesh.update();V6.V5.neutral()
    after=V6.source_snapshot(body,rig)
    for name in ('topology','weights','bones','other','covers'):
        if before[name]!=after[name]:raise RuntimeError('An unrelated contract changed '+name)
    if not all(np.array_equal(a,b) for a,b in zip(before['uv'],after['uv'])):raise RuntimeError('UV changed.')
    mask=json.loads((ACTIVE/'04 - Wardrobe and Props'/'Wardrobe - Final Fit'/'garment-body-coverage.json').read_text(encoding='utf-8-sig'))
    protected=sorted(set().union(*mask['garments'].values()))
    for key in mesh.shape_keys.key_blocks:
        if not np.array_equal(np.array([v.co[:] for v in key.data])[protected],original[key.name][protected]):raise RuntimeError('A protected point changed.')
    body['V06 checkpoint']='Motion envelope fitted. Paint checkpoint remains separate.'
    bpy.context.preferences.filepaths.save_version=0;bpy.ops.wm.save_as_mainfile(filepath=str(TARGET))
    report={'source':str(SOURCE),'source_sha256':EXPECTED,'target':str(TARGET),'sha256':digest(TARGET),'eyes':reports,'protected_points':len(protected),'source_unchanged':digest(SOURCE)==EXPECTED,
        'globe_geometry_exact_V05':True,'aperture_turn_degrees':FINAL_TURN,
        'runtime':{'BlinkArc':'4*b*(1-b)','GazePitchUp_L':'clamp(-actualLeftPitchDegrees/12,0,1)','GazePitchDown_L':'clamp(actualLeftPitchDegrees/12,0,1)',
        'GazePitchUp_R':'clamp(-actualRightPitchDegrees/12,0,1)','GazePitchDown_R':'clamp(actualRightPitchDegrees/12,0,1)','gaze_order':'Q_y(yaw) @ Q_x(pitch), rest-relative THREE YXZ'}}
    (OUT/'build-report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('V06_MOTION_STUDY_SAVED '+json.dumps(report),flush=True)

if __name__=='__main__':build()
