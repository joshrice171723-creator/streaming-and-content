"""Close only paired Full Blink seam coordinates and their pitch deltas."""
import hashlib,importlib.util,json
from pathlib import Path
import bpy,numpy as np
BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
SOURCE=BUILD/'Raccoon - Face v06 Motion Study.blend'
EXPECTED='f522c9003d102b12d9ebc62e0e767f7328ef854f60a6ec72287ca8903a193a7f'
TARGET=BUILD/'Raccoon - Finished Face v06 Candidate 04.blend'
OUT=ACTIVE/'05 - Review Previews'/'Private Preview v4'/'Reference Face v06'/'Candidate 04'
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(name,path):
    s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
V6=load('v06_closed_seam_helpers',BUILD/'build_reference_v06.py')

def build():
    if TARGET.exists() or digest(SOURCE)!=EXPECTED:raise RuntimeError('Motion source changed or C04 exists.')
    OUT.mkdir(parents=True,exist_ok=True);bpy.ops.wm.open_mainfile(filepath=str(SOURCE),load_ui=False)
    body,rig=bpy.data.objects['RaccoonBody'],bpy.data.objects['RaccoonRig'];mesh=body.data
    before=V6.source_snapshot(body,rig);original={k.name:np.array([v.co[:] for v in k.data]) for k in mesh.shape_keys.key_blocks}
    states={name:p.copy() for name,p in original.items()};basis=states['Basis'];reports={}
    for side,rs in [('L',10230),('R',10678)]:
        rim=list(body['V4 eye rim '+side]);full=states['Blink_'+side]
        pairs=[]
        for col in range(1,32):
            a,b=rim[col],rim[64-col];p=(full[a]+full[b])*.5
            p[1]=min(full[a,1],full[b,1])-.00004
            pairs.append({'vertices':[a,b],'old_gap_xyz_m':(full[a]-full[b]).tolist()})
            full[a]=full[b]=p
            for direction in ('Up','Down'):
                name='GazePitch'+direction+'_'+side
                delta=states[name]-basis
                if np.any(np.abs(delta[[a,b]][:,[0,2]])>1e-10):raise RuntimeError('Pitch contains an unexpected XZ delta.')
                depth=min(delta[a,1],delta[b,1])
                states[name][a,1]=basis[a,1]+depth;states[name][b,1]=basis[b,1]+depth
        # Preserve continuity between each rim and its attached return rows.
        for row in range(7):
            f=1-(row+1)/7
            for col,ri in enumerate(rim):
                i=rs+row*64+col
                full[i]+=(full[ri]-original['Blink_'+side][ri])*f
                for direction in ('Up','Down'):
                    name='GazePitch'+direction+'_'+side
                    states[name][i,1]+=(states[name][ri,1]-original[name][ri,1])*f
        reports[side]={'pairs':pairs,'max_full_change_xyz_m':np.max(np.abs(full-original['Blink_'+side]),axis=0).tolist(),
            'pitch_max_change_m':{d:float(np.max(np.abs(states['GazePitch'+d+'_'+side]-original['GazePitch'+d+'_'+side]))) for d in ('Up','Down')}}
    allowed={'Blink_L','Blink_R','GazePitchUp_L','GazePitchDown_L','GazePitchUp_R','GazePitchDown_R'}
    for name,points in states.items():
        if name not in allowed and not np.array_equal(points,original[name]):raise RuntimeError('An unowned state changed.')
        for entry,p in zip(mesh.shape_keys.key_blocks[name].data,points):entry.co=p
    mesh.update();V6.V5.neutral()
    after=V6.source_snapshot(body,rig)
    for name in ('topology','weights','bones','other','covers'):
        if before[name]!=after[name]:raise RuntimeError('An unrelated contract changed '+name)
    if not all(np.array_equal(a,b) for a,b in zip(before['uv'],after['uv'])):raise RuntimeError('UV changed.')
    if not np.array_equal(original['Basis'],np.array([v.co[:] for v in mesh.shape_keys.key_blocks['Basis'].data])):raise RuntimeError('Basis changed.')
    bpy.context.preferences.filepaths.save_version=0;bpy.ops.wm.save_as_mainfile(filepath=str(TARGET))
    report={'source':str(SOURCE),'source_sha256':EXPECTED,'target':str(TARGET),'sha256':digest(TARGET),'basis_exact':True,
        'unchanged_states':[n for n in states if n not in allowed],'eyes':reports,'source_unchanged':digest(SOURCE)==EXPECTED}
    (OUT/'build-report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');print('V06_C04_SEAM_CLOSED '+json.dumps(report),flush=True)

if __name__=='__main__':build()
