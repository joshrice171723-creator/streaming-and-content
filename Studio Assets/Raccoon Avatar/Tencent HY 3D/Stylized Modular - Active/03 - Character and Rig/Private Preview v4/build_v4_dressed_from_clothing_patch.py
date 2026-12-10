"""Apply the frozen clothing repair to an explicitly verified finished face.

Use new output paths. Preserve the face input and the repaired comparison master.
This builder exports no GLB and writes no runtime or OBS files.
"""
import argparse
import importlib.util
import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
REVIEW=ACTIVE/'05 - Review Previews'/'Private Preview v4'
REPAIR_SHA='18b33a86fa36663036b273e827d99ea1d3d305f1b1ba051e0a8e34a65315dfd7'
PATCH=REVIEW/'Stage 5 - Clothing Repair v2'/'Candidate 02'/'portable-clothing-patch.json'


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result);return result


def assign_rows(obj,bones,rows):
    ids=[row['id'] for row in rows]
    for group in obj.vertex_groups:
        if group.name in bones:group.remove(ids)
    for row in rows:
        if abs(sum(value for _,value in row['weights'])-1)>1e-6:raise RuntimeError('The portable weight row is not normalized.')
        for name,value in row['weights']:
            if name not in bones:raise RuntimeError('The portable weight uses an unknown bone.')
            group=obj.vertex_groups.get(name) or obj.vertex_groups.new(name=name)
            group.add([row['id']],value,'REPLACE')
    obj.data.update();obj.update_tag()


def run(args):
    checks=load('portable_stage5_checks',BUILD/'check_v4_stage5_v1.py')
    repair=load('portable_stage5_repair',BUILD/'repair_v4_dressed_v2.py')
    output=args.output.absolute();out=args.report_dir.absolute()
    output.relative_to(BUILD);out.relative_to(REVIEW)
    if output.exists() or out.exists():raise RuntimeError('Use a new master and report folder.')
    inputs={args.face.absolute():args.face_sha256.lower(),args.gear.absolute():args.gear_sha256.lower(),
            args.repair_master.absolute():REPAIR_SHA}
    if output in inputs:raise RuntimeError('Never replace a source asset.')
    for path,expected in inputs.items():
        if repair.digest(path)!=expected:raise RuntimeError('An explicitly pinned input SHA does not match: '+str(path))
    patch=json.loads(PATCH.read_text(encoding='utf-8'))
    if patch['output_sha256']!=REPAIR_SHA:raise RuntimeError('The portable patch is not the frozen clothing revision.')
    bpy.ops.wm.open_mainfile(filepath=str(args.face.absolute()),load_ui=False)
    rig=bpy.data.objects['RaccoonRig'];body=bpy.data.objects['RaccoonBody'];bones=[b.name for b in rig.data.bones]
    if len(bones)!=25:raise RuntimeError('The finished face must retain the shared 25-bone rig.')
    face_core=checks.core_signature();skeleton=checks.bone_signature(rig);drivers=checks.face_driver_signature()
    garment_uvs={name:checks.vector_digest([tuple(d.uv) for layer in bpy.data.objects[name].data.uv_layers for d in layer.data]) for name in checks.GARMENTS}
    # Body vertex coordinates guard every approved local skin-weight change.
    for row in patch['body_hand_weights']:
        if row['id']>=len(body.data.vertices) or (body.data.vertices[row['id']].co-Vector(row['expected_rest'])).length>1e-7:
            raise RuntimeError('The finished face changed a repaired hand coordinate.')
    assign_rows(body,bones,patch['body_hand_weights'])
    for name,data in patch['garments'].items():
        obj=bpy.data.objects[name]
        if len(obj.data.vertices)!=data['expected_vertices']:raise RuntimeError('The garment topology changed: '+name)
        if checks.vector_digest(repair.positions(obj))!=data['source_coordinate_sha256']:raise RuntimeError('The garment rest coordinates changed: '+name)
        assign_rows(obj,bones,data['weight_changes'])
        for row in data.get('hem_changes',[]):
            if (obj.data.vertices[row['id']].co-Vector(row['expected_rest'])).length>1e-7:raise RuntimeError('The source hem changed.')
            obj.data.vertices[row['id']].co=row['rest']
        obj.data.update()
    uv_report=repair.repair_cargo_uv(bpy.data.objects['CargoPants'])
    checks.neutral();checks.attach_gear(args.gear.absolute(),rig)
    coverage=checks.setup_masks(body,rig);checks.visibility(rig);checks.controls(rig)
    _,parity=repair.rebuild_mask_parity(body,rig)
    if face_core!=checks.core_signature() or skeleton!=checks.bone_signature(rig) or drivers!=checks.face_driver_signature():
        raise RuntimeError('Clothing transfer changed the approved face, rig, UVs or motion channels.')
    for name,expected in garment_uvs.items():
        obj=bpy.data.objects[name]
        if checks.vector_digest([tuple(d.uv) for layer in obj.data.uv_layers for d in layer.data])!=expected:raise RuntimeError('The repaired garment UVs changed.')
    out.mkdir(parents=True)
    native=checks.audit_scene(out/'Native 32 Cases')
    if native['visible_contact_flags']:raise RuntimeError('New face fit exposes a lens or microphone contact. Do not freeze this assembly.')
    pairs=[]
    for top in (1,2):
        for headset in (1,2):
            checks.controls(rig,{'Top':top,'Headset':headset});repair.viewer_pose(rig)
            name='Hoodie' if top==1 else 'Crewneck';active='Headset_Teal' if headset==1 else 'Headset_B'
            contacts=checks.overlap_components(bpy.data.objects[active],checks.evaluated_tree(bpy.data.objects[name]))
            pairs.append({'Top':top,'Headset':headset,'gear_to_top_contacts':contacts,
                          'top_strain':repair.edge_strain(bpy.data.objects[name],lambda p:.49<p.z<.81 and .04<abs(p.x)<.250)})
            if any(key.startswith(('Curved cheek boom','Short flat matte microphone capsule')) for key in contacts):
                raise RuntimeError('The exact viewer raised pose contacts the microphone and top.')
    checks.neutral();checks.controls(rig)
    if face_core!=checks.core_signature() or skeleton!=checks.bone_signature(rig):raise RuntimeError('Pose checks altered protected face data.')
    bpy.ops.file.pack_all();bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(output))
    report={'face':str(args.face.absolute()),'face_sha256':args.face_sha256.lower(),
            'gear':str(args.gear.absolute()),'gear_sha256':args.gear_sha256.lower(),
            'repair_master':str(args.repair_master.absolute()),'repair_sha256':REPAIR_SHA,
            'patch':str(PATCH),'patch_sha256':repair.digest(PATCH),'builder_sha256':repair.digest(Path(__file__)),
            'output':str(output),'output_sha256':repair.digest(output),'native_cases':native['case_count'],
            'shared_bones':25,'face_geometry_states_teeth_uvs_and_motion_channels_exact':True,
            'body_hand_weight_changes':len(patch['body_hand_weights']),'mask_source_fit':coverage,
            'native_export_mask_parity':parity,'cargo_uv':uv_report,'exact_viewer_pairs':pairs,
            'inputs_unchanged':all(repair.digest(path)==expected for path,expected in inputs.items()),
            'scope':'New native assembly only. Exact browser appearance, final GLB and OBS acceptance remain separate.'}
    (out/'integration-report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('PORTABLE_DRESSED_SAVED '+json.dumps(report),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--face',type=Path,required=True)
    parser.add_argument('--face-sha256',required=True)
    parser.add_argument('--gear',type=Path,required=True)
    parser.add_argument('--gear-sha256',required=True)
    parser.add_argument('--repair-master',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--report-dir',type=Path,required=True)
    run(parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []))
