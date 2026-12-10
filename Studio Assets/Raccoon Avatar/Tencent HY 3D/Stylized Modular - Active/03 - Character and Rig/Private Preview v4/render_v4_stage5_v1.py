"""Render exact saved Stage 5 swaps and native poses without saving the scene."""
import argparse
import hashlib
import importlib.util
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector


BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
REVIEW=ACTIVE/'05 - Review Previews'/'Private Preview v4'


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    result=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def run(args):
    source=args.source.absolute()
    if digest(source)!=args.source_sha256.lower():raise RuntimeError('The native master SHA256 does not match.')
    args.report_dir.absolute().relative_to(REVIEW)
    args.report_dir.mkdir(parents=True,exist_ok=True)
    checks=load('stage5_pose_helpers',BUILD/'check_v4_stage5_v1.py')
    review=load('stage5_camera_contract',REVIEW/'render_v4_audit.py')
    bpy.ops.wm.open_mainfile(filepath=str(source),load_ui=False)
    scene,_=review.setup(True)
    rig=bpy.data.objects['RaccoonRig']
    body_camera=bpy.data.objects.new('Stage 5 fixed body camera',bpy.data.cameras.new('Stage 5 fixed body camera'))
    scene.collection.objects.link(body_camera)
    body_camera.data.type='ORTHO';body_camera.data.ortho_scale=1.24
    target=Vector((0.,-.012,.60));angle=math.radians(-34)
    body_camera.location=target+Vector((2.7*math.sin(angle),-2.7*math.cos(angle),.15))
    review.aim(body_camera,target)
    fixtures=[('hoodie-teal-rest',1,1,1,'neutral','body'),
              ('hoodie-burgundy-rest',1,2,1,'neutral','body'),
              ('crewneck-teal-rest',2,1,0,'neutral','body'),
              ('crewneck-burgundy-rest',2,2,0,'neutral','body'),
              ('hoodie-teal-left-arm-up',1,1,1,'left_arm_up','body'),
              ('crewneck-burgundy-right-arm-up',2,2,0,'right_arm_up','body'),
              ('teal-yaw-left-55',1,1,1,'yaw_left_55','head'),
              ('burgundy-yaw-right-55',2,2,0,'yaw_right_55','head'),
              ('teal-jaw-smile',1,1,1,'jaw_smile','head'),
              ('full-body-restored',0,0,0,'neutral','body')]
    report={'source':str(source),'source_sha256':args.source_sha256.lower(),'head_camera_contract':review.CONTRACT,
            'body_camera':{'target_m':list(target),'ortho_scale_m':1.24,'yaw_degrees':-34,'distance_m':2.7,'height_offset_m':.15},
            'render_preset':'proof-720-8','renders':[],
            'scope':'Exact native master. Runtime owns the GLB, tracked movement, and OBS acceptance.'}
    for name,top,headset,vest,pose,camera in fixtures:
        checks.controls(rig,{'Top':top,'Headset':headset,'Vest':vest,
                             'Goggles':1 if top else 0,'CargoPants':1 if top else 0,'Gloves':1 if top else 0})
        checks.pose(rig,pose)
        scene.camera=body_camera if camera=='body' else bpy.data.objects['V4 camera three-quarter']
        path=args.report_dir/(name+'.png')
        scene.render.filepath=str(path)
        bpy.ops.render.render(write_still=True)
        report['renders'].append({'file':path.name,'sha256':digest(path),'Top':top,'Headset':headset,'Vest':vest,'pose':pose,'camera':camera})
        (args.report_dir/'render-manifest.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    report['source_unchanged']=digest(source)==args.source_sha256.lower()
    (args.report_dir/'render-manifest.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    if not report['source_unchanged']:raise RuntimeError('The saved native master changed during proof rendering.')
    print('STAGE5_NATIVE_PROOF_COMPLETE '+args.source_sha256.lower(),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--source-sha256',required=True)
    parser.add_argument('--report-dir',type=Path,required=True)
    args=parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    run(args)
