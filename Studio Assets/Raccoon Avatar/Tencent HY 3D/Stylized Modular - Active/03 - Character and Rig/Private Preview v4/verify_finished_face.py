"""Verify the finished face without saving changes to the asset."""
import hashlib
import importlib.util
import json
import math
from pathlib import Path

import bpy
import numpy as np
from mathutils import Euler

BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
OUT=ACTIVE/'05 - Review Previews'/'Private Preview v4'/'Finished Face v01'
SOURCE=BUILD/'Raccoon - Face Proof Likeness 02.blend'
TARGET=BUILD/'Raccoon - Finished Face v01.blend'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    report=json.loads((OUT/'build-report.json').read_text(encoding='utf-8'))
    expected=report['sha256']
    if digest(TARGET)!=expected:
        raise RuntimeError('The frozen finished face changed.')
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE),load_ui=False)
    old=bpy.data.objects['RaccoonBody'].data
    original={k.name:np.array([v.co[:] for v in k.data]) for k in old.shape_keys.key_blocks}
    original_uv=np.array([v.uv[:] for v in old.uv_layers[0].data])
    original_cover={p.index:old.materials[p.material_index].name for p in old.polygons if old.materials[p.material_index].name.startswith('BodyCover_')}
    masks=json.loads((ACTIVE/'04 - Wardrobe and Props'/'Wardrobe - Final Fit'/'garment-body-coverage.json').read_text(encoding='utf-8-sig'))
    protected=sorted(set().union(*masks['garments'].values()))
    bpy.ops.wm.open_mainfile(filepath=str(TARGET),load_ui=False)
    body,rig=bpy.data.objects['RaccoonBody'],bpy.data.objects['RaccoonRig']
    mesh=body.data
    checks={'source_sha256':expected,'source_basis_exact':np.array_equal(original['Basis'],np.array([v.co[:] for v in mesh.shape_keys.key_blocks['Basis'].data])),
            'source_uv_exact':np.array_equal(original_uv,np.array([v.uv[:] for v in mesh.uv_layers[0].data])),
            'BodyCover_exact':all(mesh.materials[mesh.polygons[i].material_index].name==name for i,name in original_cover.items()),
            'bones':len(rig.data.bones),'covered_points':len(protected),'covered_states_exact':{},'shape_states_exact_except_smile':{},
            'saved_nonzero':[],'packed_images':[]}
    for key in mesh.shape_keys.key_blocks:
        points=np.array([v.co[:] for v in key.data])
        checks['covered_states_exact'][key.name]=np.array_equal(points[protected],original[key.name][protected])
        if key.name!='MouthSmile':
            checks['shape_states_exact_except_smile'][key.name]=np.array_equal(points,original[key.name])
    for obj in bpy.context.scene.objects:
        if obj.type=='MESH' and obj.data.shape_keys:
            for key in list(obj.data.shape_keys.key_blocks)[1:]:
                if abs(key.value)>1e-8:
                    checks['saved_nonzero'].append((obj.name,key.name,key.value))
    for image in bpy.data.images:
        if image.name.startswith('Raccoon finished') or image.name.startswith('Raccoon retained'):
            checks['packed_images'].append({'name':image.name,'size':list(image.size),'packed':bool(image.packed_file)})
    deps=bpy.context.evaluated_depsgraph_get()
    neutral=np.array([v.co[:] for v in body.evaluated_get(deps).data.vertices])
    rig['TailSway']=.6
    rig['TailCurl']=-.4
    rig.update_tag()
    bpy.context.view_layer.update()
    posed=np.array([v.co[:] for v in body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.vertices])
    checks['tail_test']={'sway':.6,'curl':-.4,'max_vertex_motion_m':float(np.max(np.linalg.norm(posed-neutral,axis=1))),
                         'evaluated_local_euler':{n:list(rig.pose.bones[n].rotation_euler) for n in ('Tail_1','Tail_2','Tail_3')}}
    rig['TailSway']=rig['TailCurl']=0.
    bpy.context.view_layer.update()
    if not checks['source_basis_exact'] or not checks['source_uv_exact'] or not checks['BodyCover_exact'] or checks['bones']!=25 or checks['saved_nonzero']:
        raise RuntimeError('A source or neutral-state check failed.')
    if not all(checks['covered_states_exact'].values()) or not all(checks['shape_states_exact_except_smile'].values()) or not all(i['packed'] for i in checks['packed_images']):
        raise RuntimeError('A coordinate or packed-image check failed.')
    if checks['tail_test']['max_vertex_motion_m']<.005:
        raise RuntimeError('The tail controls did not move the bound tail.')
    spec=importlib.util.spec_from_file_location('finished_qa_review',OUT.parent/'render_v4_audit.py')
    review=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(review)
    review.neutral()
    review.bare()
    scene,_=review.setup(True)
    scene.view_settings.exposure=-1.38
    scene.camera=bpy.data.objects['V4 camera three-quarter']
    checks['paired_gaze_frames']=[]
    for name,pitch,yaw in [('paired-gaze-up-half-blink',-10,12),('paired-gaze-down-half-blink',10,-12)]:
        review.neutral()
        review.set_shapes({'Blink_L':.5,'Blink_R':.5})
        for side in ('L','R'):
            rig.pose.bones['Eye_'+side].rotation_quaternion=Euler((math.radians(pitch),math.radians(yaw),0.)).to_quaternion()
        bpy.context.view_layer.update()
        scene.render.filepath=str(OUT/(name+'.png'))
        bpy.ops.render.render(write_still=True)
        checks['paired_gaze_frames'].append({'file':name+'.png','pitch':pitch,'yaw':yaw,'blink':.5,'sha256':digest(OUT/(name+'.png'))})
    checks['asset_unchanged']=digest(TARGET)==expected
    (OUT/'face-qa.json').write_text(json.dumps(checks,indent=2)+'\n',encoding='utf-8')
    print('FINISHED_FACE_QA '+json.dumps(checks),flush=True)


if __name__=='__main__':
    main()
