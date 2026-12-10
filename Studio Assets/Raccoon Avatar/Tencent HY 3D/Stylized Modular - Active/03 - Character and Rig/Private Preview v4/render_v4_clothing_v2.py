"""Render repaired clothing on the exact viewer pose. Never save the source."""
import argparse
import hashlib
import importlib.util
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Euler,Vector


BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
REVIEW=ACTIVE/'05 - Review Previews'/'Private Preview v4'


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result);return result


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def run(args):
    source=args.source.absolute();out=args.report_dir.absolute()
    out.relative_to(REVIEW)
    if digest(source)!=args.source_sha256.lower():raise RuntimeError('Source SHA mismatch.')
    out.mkdir(parents=True,exist_ok=True)
    checks=load('clothing_pose_checks',BUILD/'check_v4_stage5_v1.py')
    repair=load('clothing_pose_repair',BUILD/'repair_v4_dressed_v2.py')
    review=load('clothing_review_camera',REVIEW/'render_v4_audit.py')
    bpy.ops.wm.open_mainfile(filepath=str(source),load_ui=False)
    scene,_=review.setup(True)
    scene.cycles.samples=8 if args.matched_portrait else 6
    scene.render.resolution_x=720 if args.matched_portrait else 640
    scene.render.resolution_y=scene.render.resolution_x
    rig=bpy.data.objects['RaccoonRig']
    cameras={}
    for name,yaw,scale,target in (
        ('body-front',0,1.36,(0,-.012,.60)),
        ('body-three-quarter',-34,1.36,(0,-.012,.60)),
        ('portrait-three-quarter',-34,.91,(0,-.035,.79))):
        camera=bpy.data.objects.new('Clothing proof '+name,bpy.data.cameras.new('Clothing proof '+name))
        scene.collection.objects.link(camera);camera.data.type='ORTHO';camera.data.ortho_scale=scale
        angle=math.radians(yaw);target=Vector(target)
        camera.location=target+Vector((2.7*math.sin(angle),-2.7*math.cos(angle),.15))
        review.aim(camera,target);cameras[name]=camera
    portrait_contract=None
    if args.matched_portrait:
        portrait_contract=json.loads((REVIEW/'Portrait Check - Dressed Baseline'/'portrait-check.json').read_text(encoding='utf-8-sig'))
        camera=cameras['portrait-three-quarter'];target=Vector(portrait_contract['target_m']);angle=math.radians(-34)
        camera.location=target+Vector((2.7*math.sin(angle),-2.7*math.cos(angle),.15))
        camera.data.ortho_scale=portrait_contract['orthographic_scale_m'];review.aim(camera,target)
    fixtures=[
        ('hoodie-teal-arms-up-front',1,1,1,True,'body-front'),
        ('crewneck-burgundy-arms-up-front',2,2,0,True,'body-front'),
        ('hoodie-teal-arms-up-three-quarter',1,1,1,True,'body-three-quarter'),
        ('crewneck-burgundy-arms-up-three-quarter',2,2,0,True,'body-three-quarter'),
        ('hoodie-teal-portrait-three-quarter',1,1,1,False,'portrait-three-quarter'),
        ('full-body-restored',0,0,0,False,'body-three-quarter')]
    if args.matched_portrait:fixtures.sort(key=lambda row:row[5]!='portrait-three-quarter')
    report={'source':str(source),'source_sha256':args.source_sha256.lower(),
            'reference':str(ACTIVE/'01 - References'/'01_raccoon_crop.png'),
            'reference_sha256':digest(ACTIVE/'01 - References'/'01_raccoon_crop.png'),
            'arm_directions_blender':{'upper':[.83,-.10,.49],'lower':[.35,-.40,.78]},
            'render_preset':'Cycles 720px 8 samples' if args.matched_portrait else 'Cycles 640px 6 samples',
            'render_script_sha256':digest(Path(__file__)),'portrait_contract':portrait_contract,'renders':[]}
    for name,top,headset,vest,raised,camera in fixtures:
        if args.only and name not in args.only:continue
        checks.controls(rig,{'Top':top,'Headset':headset,'Vest':vest,'Goggles':int(bool(top)),
                             'CargoPants':int(bool(top)),'Gloves':int(bool(top))})
        if raised:repair.viewer_pose(rig)
        else:checks.neutral()
        scene.view_settings.exposure=review.CONTRACT['exposure']
        if args.matched_portrait and camera=='portrait-three-quarter':
            scene.view_settings.exposure=portrait_contract['exposure']
            checks.set_face({'JawOpen':.32,'MouthSmile':.72})
            for side in ('L','R'):rig.pose.bones['Eye_'+side].rotation_quaternion=Euler((0,math.radians(5),0)).to_quaternion()
            rig.update_tag();bpy.context.view_layer.update()
        scene.camera=cameras[camera]
        path=out/(name+'.png')
        scene.render.filepath=str(path)
        bpy.ops.render.render(write_still=True)
        body=bpy.data.objects['RaccoonBody']
        row={'file':path.name,'sha256':digest(path),'Top':top,'Headset':headset,'Vest':vest,
             'raised_arms':raised,'camera':camera,'exposure':scene.view_settings.exposure,
             'evaluated_body_faces':len(body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.polygons)}
        if raised:
            top_obj=bpy.data.objects['Hoodie' if top==1 else 'Crewneck']
            row['top_edge_strain']=repair.edge_strain(top_obj,lambda p:.49<p.z<.76 and .075<abs(p.x)<.230)
            row['active_top_hidden']=top_obj.hide_viewport
        report['renders'].append(row)
        (out/'render-manifest.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        print('CLOTHING_RENDER_READY '+name,flush=True)
    report['source_unchanged']=digest(source)==args.source_sha256.lower()
    (out/'render-manifest.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    if not report['source_unchanged']:raise RuntimeError('Source changed.')
    print('CLOTHING_RENDER_COMPLETE',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--source-sha256',required=True)
    parser.add_argument('--report-dir',type=Path,required=True)
    parser.add_argument('--only',nargs='+')
    parser.add_argument('--matched-portrait',action='store_true')
    run(parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []))
