"""Render one candidate gear bundle on immutable dressed V05 in memory."""
import argparse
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
MASTER=BUILD/'Raccoon - Dressed Master v3.blend'
MASTER_SHA='56a52e2e2a95387f1d10440813a9c31521780a3d9fbfe746e5a6cb6f309097b2'


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def optic_normals(obj):
    mesh=obj.data;mesh.update();result=[]
    for number in range(1,5):
        group=obj.vertex_groups['Recessed optic '+str(number)]
        ids={v.index for v in mesh.vertices if any(g.group==group.index and g.weight>.5 for g in v.groups)}
        polygons=[p for p in mesh.polygons if set(p.vertices).issubset(ids)]
        front=sum((p.normal*p.area for p in polygons),Vector()).normalized()
        if front.y>0:front.negate()
        center=sum((mesh.vertices[i].co for i in ids),Vector())/len(ids);signs=[];agreement=[]
        for p in polygons:
            for li in p.loop_indices:
                v=mesh.vertices[mesh.loops[li].vertex_index].co-center;radial=v-front*v.dot(front)
                if radial.length>.010:
                    normal=mesh.corner_normals[li].vector
                    signs.append(normal.dot(radial.normalized()));agreement.append(normal.dot(p.normal))
        result.append({'optic':number,'custom_normals':mesh.has_custom_normals,
                       'mean_radial_normal':sum(signs)/len(signs),'minimum_corner_face_agreement':min(agreement)})
    return result


def run(args):
    c=load('candidate_gear_binding',BUILD/'check_v4_stage5_v1.py')
    r=load('candidate_gear_source',BUILD/'repair_v4_dressed_v2.py')
    review=load('candidate_gear_camera',REVIEW/'render_v4_audit.py')
    out=args.output.absolute();out.relative_to(REVIEW)
    if out.exists():raise RuntimeError('Keep previous candidate proof immutable.')
    if r.digest(MASTER)!=MASTER_SHA or r.digest(args.gear)!=args.gear_sha256:raise RuntimeError('An exact comparison input changed.')
    bpy.ops.wm.open_mainfile(filepath=str(MASTER),load_ui=False)
    rig=bpy.data.objects['RaccoonRig'];c.attach_gear(args.gear,rig);c.visibility(rig);c.controls(rig)
    c.neutral();c.set_face({'JawOpen':.32,'MouthSmile':.72})
    for side in ('L','R'):rig.pose.bones['Eye_'+side].rotation_quaternion=Euler((0,math.radians(5),0)).to_quaternion()
    rig.update_tag();bpy.context.view_layer.update()
    scene,_=review.setup(True);scene.view_settings.exposure=-1.38
    camera=bpy.data.objects['V4 camera three-quarter'];target=Vector((0,-.035,.85));a=math.radians(-34)
    camera.location=target+Vector((2.7*math.sin(a),-2.7*math.cos(a),.15));camera.data.ortho_scale=.63
    review.aim(camera,target);scene.camera=camera
    out.mkdir(parents=True);frame=out/'portrait-smile.png';scene.render.filepath=str(frame)
    bpy.ops.render.render(write_still=True)
    contacts={name:c.overlap_components(bpy.data.objects[name],c.evaluated_tree(bpy.data.objects['RaccoonBody'])) for name in ('Goggles','Headset_Teal')}
    report={'master':str(MASTER),'master_sha256':MASTER_SHA,'candidate_gear':str(args.gear),'candidate_gear_sha256':args.gear_sha256,
            'reference_sha256':'43eee279dde8fa268bf6b578f76acc0a7615efc5773c6eeccf7117bf4171d398',
            'camera':{'yaw':-34,'target':[0,-.035,.85],'scale':.63,'exposure':-1.38},
            'expression':{'JawOpen':.32,'MouthSmile':.72,'gaze_degrees':5},'contact_components':contacts,
            'optical_normal_alignment':optic_normals(bpy.data.objects['Goggles']),
            'render':str(frame),'render_sha256':r.digest(frame),'inputs_unchanged':r.digest(MASTER)==MASTER_SHA and r.digest(args.gear)==args.gear_sha256,
            'scope':'In-memory experimental gear comparison. No dressed master or runtime writes.'}
    (out/'comparison.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('V05_GEAR_PORTRAIT_READY '+str(frame),flush=True)
    if args.include_profile:
        camera.location=target+Vector((-2.7,0,.15));review.aim(camera,target)
        path=out/'profile-smile.png';scene.render.filepath=str(path)
        bpy.ops.render.render(write_still=True)
        report['profile']={'file':str(path),'sha256':r.digest(path),'camera_yaw':-90}
        (out/'comparison.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('V05_GEAR_CANDIDATE_PROOF '+json.dumps(report),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--gear',type=Path,required=True)
    parser.add_argument('--gear-sha256',required=True);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--include-profile',action='store_true')
    run(parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []))
