"""Use explicit near-contact views. Do not score a distant headset cup."""
import argparse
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
OUT=REVIEW/'Stage 5 - Local Boom Fit Study'/'Attempt 03'/'Near Contact Comparisons'


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def run(args):
    global OUT
    if args.patch_views:OUT=OUT.parent/'Shaft Patch Comparisons'
    p=load('near_contact_poses',BUILD/'prove_local_boom_study.py')
    c=load('near_contact_checks',BUILD/'check_v4_stage5_v1.py')
    r=load('near_contact_hashes',BUILD/'repair_v4_dressed_v2.py')
    review=load('near_contact_camera',REVIEW/'render_v4_audit.py')
    if OUT.exists():raise RuntimeError('Preserve existing near-contact proof.')
    OUT.mkdir(parents=True)
    report={'sources':[{'label':label,'path':str(path),'sha256':sha} for label,path,sha in p.SOURCES],
            'camera_target':[0,-.035,.84],'scale':.86,'exposure':-.3,'renders':[],
            'scope':'Fixed teal+34/burgundy-34 near-contact views. Prior100-degree views are opposite-side diagnostics.'}
    for label,path,sha in p.SOURCES:
        if r.digest(path)!=sha:raise RuntimeError('Frozen comparison input changed.')
        bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False);scene,_=review.setup(True);scene.cycles.samples=6
        rig=bpy.data.objects['RaccoonRig'];camera=bpy.data.objects['V4 camera three-quarter'];scene.camera=camera;camera.data.ortho_scale=.86
        fixtures=[('runtime-teal',1,'base',34),('runtime-burgundy',2,'base',-34),
                  ('native-teal',1,'native',34),('nearby-roll4-teal',1,'roll4',34)]
        if args.patch_views:fixtures=[('patch-close',1,'base',34),('patch-rear',1,'base',-170)]
        for name,headset,pose,yaw in fixtures:
            if pose=='native':c.controls(rig,{'Top':2,'Headset':headset,'Vest':0});c.pose(rig,'right_arm_up')
            else:p.posed(c,rig,2,headset,next(v for v in p.VARIANTS if v[0]==pose))
            target=Vector((-.16168257594108582,-.07053319364786148,.8396987915039062)) if args.patch_views else Vector((0,-.035,.84))
            camera.data.ortho_scale=.20 if args.patch_views else .86
            a=math.radians(yaw)
            camera.location=target+Vector((2.7*math.sin(a),-2.7*math.cos(a),.15));review.aim(camera,target)
            gear=bpy.data.objects['Headset_Teal' if headset==1 else 'Headset_B']
            count=p.boom_count(c,gear,c.evaluated_tree(bpy.data.objects['Crewneck']))
            frame=OUT/(label+'-'+name+'.png');scene.render.filepath=str(frame);bpy.ops.render.render(write_still=True)
            report['renders'].append({'file':frame.name,'sha256':r.digest(frame),'source_sha256':sha,
                                      'fixture':name,'yaw':yaw,'camera_target':list(target),'scale':camera.data.ortho_scale,'boom_cloth_faces':count})
            (OUT/'manifest.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
            print('NEAR_CONTACT_COMPARISON '+frame.name+' faces='+str(count),flush=True)
    report['sources_unchanged']=all(r.digest(path)==sha for _,path,sha in p.SOURCES)
    (OUT/'manifest.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--patch-views',action='store_true')
    run(parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []))
