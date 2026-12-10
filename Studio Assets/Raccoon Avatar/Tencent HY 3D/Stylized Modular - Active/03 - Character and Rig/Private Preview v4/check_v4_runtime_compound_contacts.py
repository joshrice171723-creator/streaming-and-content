"""Check plausible compound poses with the viewer's YXZ and 22/78 split."""
import importlib.util
import json
import math
from collections import Counter
from pathlib import Path

import bpy
from mathutils import Euler,Vector

BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
REVIEW=ACTIVE/'05 - Review Previews'/'Private Preview v4'
SOURCE=BUILD/'Raccoon - Dressed Master v4.blend'
SHA='a1b1373be0290da583b5004cd63fcc0f18a0a553b9d85649cd8afaa34161ff21'
OUT=REVIEW/'Stage 5 - Dressed Final v4'/'Supplemental Viewer Split'


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def run():
    c=load('runtime_contact_checks',BUILD/'check_v4_stage5_v1.py')
    r=load('runtime_contact_repair',BUILD/'repair_v4_dressed_v2.py')
    review=load('runtime_contact_camera',REVIEW/'render_v4_audit.py')
    if r.digest(SOURCE)!=SHA:raise RuntimeError('The frozen v4 changed.')
    if OUT.exists():raise RuntimeError('Preserve the first runtime-split proof.')
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE),load_ui=False)
    scene,_=review.setup(True);scene.cycles.samples=6
    camera=bpy.data.objects['V4 camera three-quarter'];camera.data.ortho_scale=.86
    rig=bpy.data.objects['RaccoonRig'];target=Vector((0,-.035,.84));rows=[];OUT.mkdir(parents=True)
    for top,headset,side,sign,yaw in [(1,2,'left',1,34),(2,1,'right',-1,-34),(2,2,'left',1,34)]:
        c.controls(rig,{'Top':top,'Headset':headset,'Vest':int(top==1)});c.pose(rig,side+'_arm_up')
        angles=(8.,20.*sign,8.*sign)
        for name,factor in (('Neck',.22),('Head',.78)):
            rig.pose.bones[name].rotation_quaternion=Euler(tuple(math.radians(v)*factor for v in angles),'YXZ').to_quaternion()
        rig.update_tag();bpy.context.view_layer.update()
        active='Headset_Teal' if headset==1 else 'Headset_B';gear=bpy.data.objects[active]
        garment=bpy.data.objects['Hoodie' if top==1 else 'Crewneck']
        pairs=c.evaluated_tree(gear).overlap(c.evaluated_tree(garment));faces={i for i,_ in pairs}
        a=math.radians(yaw);camera.location=target+Vector((2.7*math.sin(a),-2.7*math.cos(a),.15));review.aim(camera,target);scene.camera=camera
        direction=(target-camera.location).normalized();occluders=Counter();separations=[]
        dg=bpy.context.evaluated_depsgraph_get();ev=gear.evaluated_get(dg);mesh=ev.to_mesh()
        try:
            for i in faces:
                center=sum((ev.matrix_world@mesh.vertices[j].co for j in mesh.polygons[i].vertices),Vector())/len(mesh.polygons[i].vertices)
                hit,co,_,_,obj,_=scene.ray_cast(dg,center-direction*3,direction,distance=3.02)
                if hit:occluders[obj.name]+=1;separations.append((co-center).length*1000)
                else:occluders['No first surface']+=1
        finally:ev.to_mesh_clear()
        row={'Top':top,'Headset':headset,'raised_side':side,'angles_total_degrees':list(angles),
             'rotation_order':'YXZ','neck_head_fractions':[.22,.78],'boom_to_top_components':c.overlap_components(gear,c.evaluated_tree(garment)),
             'headset_to_body_components':c.overlap_components(gear,c.evaluated_tree(bpy.data.objects['RaccoonBody'])),
             'contact_centroid_first_surface_counts':dict(occluders),
             'first_surface_separation_mm_range':[min(separations),max(separations)] if separations else None}
        rows.append(row)
        if top==2 and headset==1:
            frame=OUT/'runtime-crewneck-teal-right.png';scene.render.filepath=str(frame);bpy.ops.render.render(write_still=True)
            row['witness']=frame.name;row['witness_sha256']=r.digest(frame)
    result={'source':str(SOURCE),'source_sha256':SHA,'runtime_source':'Streaming/Raccoon Studio/Raccoon Private Runtime/viewer.mjs',
            'runtime_rules':'Head yaw cap64 degrees; YXZ Euler;22/78 neck/head split; directArm normalizes target vectors.',
            'cases':rows,'source_unchanged':r.digest(SOURCE)==SHA,
            'scope':'Read-only native reproduction of viewer transforms. Occlusion at contact centroids is not a replacement for visible surface review.'}
    (OUT/'runtime-compound-check.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print('V4_RUNTIME_COMPOUND '+json.dumps(result),flush=True)


if __name__=='__main__':run()
