"""Compare rail materials at the parent's exact portrait camera and expression."""
import importlib.util
import json
import math
from pathlib import Path

import bpy
from mathutils import Euler,Vector

BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
REVIEW=ACTIVE/'05 - Review Previews'/'Private Preview v4'
OUT=REVIEW/'Stage 5 - Rail Finish v4'


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result);return result


def run():
    checks=load('rail_binding_checks',BUILD/'check_v4_stage5_v1.py')
    repair=load('rail_source_checks',BUILD/'repair_v4_dressed_v2.py')
    camera_setup=load('rail_camera_setup',REVIEW/'render_v4_audit.py')
    source=BUILD/'Raccoon - Dressed Master v2.blend';source_sha='18b33a86fa36663036b273e827d99ea1d3d305f1b1ba051e0a8e34a65315dfd7'
    gear=BUILD/'Raccoon - Headgear Stage 5 v4.blend';gear_sha='559b52df68eaf9a42d2152f4c4cc28c7f0d9fa67c5d332df32a4bdbb4da3b569'
    if repair.digest(source)!=source_sha or repair.digest(gear)!=gear_sha:raise RuntimeError('A comparison input changed.')
    contract=json.loads((REVIEW/'Portrait Check - Dressed Baseline'/'portrait-check.json').read_text(encoding='utf-8-sig'))
    bpy.ops.wm.open_mainfile(filepath=str(source),load_ui=False)
    scene,_=camera_setup.setup(True);scene.view_settings.exposure=contract['exposure']
    camera=bpy.data.objects['V4 camera three-quarter'];target=Vector(contract['target_m']);angle=math.radians(contract['camera_yaw_degrees'])
    camera.location=target+Vector((2.7*math.sin(angle),-2.7*math.cos(angle),.15))
    camera.data.ortho_scale=contract['orthographic_scale_m'];camera_setup.aim(camera,target);scene.camera=camera
    rig=bpy.data.objects['RaccoonRig']
    report={'source':str(source),'source_sha256':source_sha,'gear_comparison':str(gear),'gear_comparison_sha256':gear_sha,
            'portrait_contract':contract,'render_resolution':[720,720],'renders':[]}
    OUT.mkdir(parents=True,exist_ok=True)
    for version in (3,4):
        if version==4:checks.attach_gear(gear,rig);checks.visibility(rig)
        checks.controls(rig,{'Top':1,'Headset':1,'Vest':1,'Goggles':1,'CargoPants':1,'Gloves':1})
        checks.neutral();checks.set_face({'JawOpen':.32,'MouthSmile':.72})
        for side in ('L','R'):rig.pose.bones['Eye_'+side].rotation_quaternion=Euler((0,math.radians(5),0)).to_quaternion()
        rig.update_tag();bpy.context.view_layer.update()
        path=OUT/('portrait-rail-v%d.png'%version);scene.render.filepath=str(path)
        bpy.ops.render.render(write_still=True)
        report['renders'].append({'file':path.name,'sha256':repair.digest(path),'gear_version':version})
        (OUT/'portrait-comparison.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        print('RAIL_PORTRAIT_READY '+path.name,flush=True)
    report['inputs_unchanged']=repair.digest(source)==source_sha and repair.digest(gear)==gear_sha
    (OUT/'portrait-comparison.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    if not report['inputs_unchanged']:raise RuntimeError('A comparison source changed.')
    print('RAIL_PORTRAIT_COMPLETE',flush=True)


if __name__=='__main__':run()
