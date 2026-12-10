"""Verify the selected clothing repair and preserved face contracts."""
import argparse
import importlib.util
import json
import sys
from collections import Counter
from pathlib import Path

import bpy
import numpy as np

BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
REVIEW=ACTIVE/'05 - Review Previews'/'Private Preview v4'


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result);return result


def boundary_loops(obj):
    counts=Counter()
    for face in obj.data.polygons:
        for edge in face.edge_keys:counts[tuple(sorted(edge))]+=1
    graph={}
    for (a,b),count in counts.items():
        if count==1:graph.setdefault(a,set()).add(b);graph.setdefault(b,set()).add(a)
    unseen=set(graph);result=[]
    while unseen:
        seed=unseen.pop();members={seed};stack=[seed]
        while stack:
            for i in graph[stack.pop()]:
                if i in unseen:unseen.remove(i);members.add(i);stack.append(i)
        if any(len(graph[i])!=2 for i in members):raise RuntimeError('The garment has an open boundary branch.')
        points=np.array([obj.data.vertices[i].co[:] for i in members])
        result.append({'vertices':len(members),'minimum':points.min(axis=0).tolist(),
                       'maximum':points.max(axis=0).tolist()})
    return sorted(result,key=lambda row:row['minimum'][2])


def run(args):
    checks=load('clothing_final_checks',BUILD/'check_v4_stage5_v1.py')
    repair=load('clothing_final_repair',BUILD/'repair_v4_dressed_v2.py')
    source=args.source.absolute();out=args.report_dir.absolute();out.relative_to(REVIEW)
    if repair.digest(source)!=args.source_sha256.lower():raise RuntimeError('Source SHA mismatch.')
    if repair.digest(repair.SOURCE)!=repair.SOURCE_SHA:raise RuntimeError('The v1 source changed.')
    bpy.ops.wm.open_mainfile(filepath=str(repair.SOURCE),load_ui=False)
    baseline={'core':checks.core_signature(),'bones':checks.bone_signature(bpy.data.objects['RaccoonRig']),
              'drivers':checks.face_driver_signature(),'gear':{name:repair.positions(bpy.data.objects[name]) for name in checks.SLOTS},
              'crew_boundaries':boundary_loops(bpy.data.objects['Crewneck'])}
    bpy.ops.wm.open_mainfile(filepath=str(source),load_ui=False)
    rig=bpy.data.objects['RaccoonRig'];body=bpy.data.objects['RaccoonBody'];bones=[b.name for b in rig.data.bones]
    if checks.core_signature()!=baseline['core']:raise RuntimeError('Protected geometry, face states or UVs changed.')
    if checks.bone_signature(rig)!=baseline['bones']:raise RuntimeError('Bone joints changed.')
    if checks.face_driver_signature()!=baseline['drivers']:raise RuntimeError('Face drivers changed.')
    if any(not np.array_equal(repair.positions(bpy.data.objects[name]),points) for name,points in baseline['gear'].items()):raise RuntimeError('Headgear changed.')
    loops=boundary_loops(bpy.data.objects['Crewneck'])
    if len(loops)!=4:raise RuntimeError('Expected neck, hem and two cuff boundaries only.')
    for old,new in zip(baseline['crew_boundaries'],loops):
        if old['vertices']!=new['vertices']:raise RuntimeError('A garment boundary changed topology.')
    repair_report=json.loads((out.parent/'repair-report.json').read_text(encoding='utf-8'))
    patch=json.loads((out.parent/'portable-clothing-patch.json').read_text(encoding='utf-8'))
    portable_error=0.
    for name,rows in [('RaccoonBody',patch['body_hand_weights'])]+[(n,v['weight_changes']) for n,v in patch['garments'].items()]:
        weights=repair.weight_matrix(bpy.data.objects[name],bones)
        for row in rows:
            expected=np.zeros(len(bones))
            for bone,value in row['weights']:expected[bones.index(bone)]=value
            portable_error=max(portable_error,float(np.max(np.abs(weights[row['id']]-expected))))
    if portable_error>1e-6:raise RuntimeError('The portable weight patch differs from the saved weights.')
    # The existing native audit tests all 32 top/headset/pose combinations.
    pose_report=checks.audit_scene(out/'Native 32 Cases')
    if pose_report['visible_contact_flags']:raise RuntimeError('A lens or microphone body contact remains.')
    pair_cases=[]
    for top in (1,2):
        for headset in (1,2):
            checks.controls(rig,{'Top':top,'Headset':headset});repair.viewer_pose(rig)
            active='Headset_Teal' if headset==1 else 'Headset_B'
            garment='Hoodie' if top==1 else 'Crewneck'
            pair_cases.append({'Top':top,'Headset':headset,
                'boom_body_contacts':checks.overlap_components(bpy.data.objects[active],checks.evaluated_tree(body)),
                'gear_to_top_contacts':checks.overlap_components(bpy.data.objects[active],checks.evaluated_tree(bpy.data.objects[garment])),
                'top_edge_strain':repair.edge_strain(bpy.data.objects[garment],lambda p:.49<p.z<.81 and .04<abs(p.x)<.250)})
    checks.neutral();checks.controls(rig,{name:0 for name in ('Top','Headset','Vest','Goggles','CargoPants','Gloves')})
    restored=body.evaluated_get(bpy.context.evaluated_depsgraph_get())
    if len(restored.data.polygons)!=len(body.data.polygons):raise RuntimeError('All-off does not restore the full body.')
    for mat in bpy.data.objects['CargoPants'].data.materials:
        for node in mat.node_tree.nodes if mat and mat.use_nodes else []:
            if node.type=='TEX_IMAGE' and node.image:
                uv=node.inputs['Vector'].links[0].from_node
                if uv.type!='UVMAP' or uv.uv_map!='UVMap':raise RuntimeError('Cargo texture lacks its explicit existing UV set.')
    result={'source':str(source),'source_sha256':args.source_sha256.lower(),
            'frozen_face_v04_geometry_states_teeth_uvs_exact':True,'headgear_v3_geometry_exact':True,
            'shared_bones':len(rig.data.bones),'bone_joints_and_face_drivers_exact':True,
            'crewneck_boundaries':loops,'new_topology_holes':False,
            'portable_weight_maximum_error':portable_error,'native_case_count':pose_report['case_count'],
            'native_visible_lens_microphone_contact_flags':pose_report['visible_contact_flags'],
            'exact_viewer_pair_cases':pair_cases,'all_off_body_faces':len(restored.data.polygons),
            'native_export_mask_parity':repair_report['native_export_mask_parity'],
            'cargo_uv':repair_report['cargo_uv'],'source_unchanged':repair.digest(source)==args.source_sha256.lower(),
            'scope':'Native V04 clothing repair. V05 fit and exact final GLB browser acceptance remain separate.'}
    out.mkdir(parents=True,exist_ok=True)
    (out/'verification.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print('CLOTHING_VERIFIED '+json.dumps(result),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--source-sha256',required=True)
    parser.add_argument('--report-dir',type=Path,required=True)
    run(parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []))
