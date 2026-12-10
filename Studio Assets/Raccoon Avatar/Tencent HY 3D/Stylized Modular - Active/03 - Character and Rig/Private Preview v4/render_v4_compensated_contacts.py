"""Inspect supplemental boom/clothing contacts on the exact frozen v4."""
import importlib.util
import json
import math
from pathlib import Path

import bpy
from mathutils import Vector

BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
REVIEW=ACTIVE/'05 - Review Previews'/'Private Preview v4'
SOURCE=BUILD/'Raccoon - Dressed Master v4.blend'
SHA='a1b1373be0290da583b5004cd63fcc0f18a0a553b9d85649cd8afaa34161ff21'
OUT=REVIEW/'Stage 5 - Dressed Final v4'/'Supplemental Contacts'


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def run():
    c=load('contact_witness_checks',BUILD/'check_v4_stage5_v1.py')
    r=load('contact_witness_repair',BUILD/'repair_v4_dressed_v2.py')
    review=load('contact_witness_camera',REVIEW/'render_v4_audit.py')
    if r.digest(SOURCE)!=SHA:raise RuntimeError('The frozen v4 changed.')
    if OUT.exists():raise RuntimeError('Preserve the first contact witness.')
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE),load_ui=False)
    rig=bpy.data.objects['RaccoonRig'];scene,_=review.setup(True)
    scene.cycles.samples=6
    camera=bpy.data.objects['V4 camera three-quarter'];camera.data.ortho_scale=.86
    target=Vector((0,-.035,.84));OUT.mkdir(parents=True)
    report={'source':str(SOURCE),'source_sha256':SHA,'renders':[]}
    for name,top,headset,pose,yaw in [('hoodie-burgundy-left-arm',1,2,'left_arm_up',34),
                                     ('crewneck-teal-right-arm',2,1,'right_arm_up',-34),
                                     ('crewneck-burgundy-left-arm',2,2,'left_arm_up',34)]:
        c.controls(rig,{'Top':top,'Headset':headset,'Vest':int(top==1)});c.pose(rig,pose)
        a=math.radians(yaw);camera.location=target+Vector((2.7*math.sin(a),-2.7*math.cos(a),.15))
        review.aim(camera,target);scene.camera=camera
        gear=bpy.data.objects['Headset_Teal' if headset==1 else 'Headset_B']
        garment=bpy.data.objects['Hoodie' if top==1 else 'Crewneck']
        pairs=c.evaluated_tree(gear).overlap(c.evaluated_tree(garment));ids={i for i,_ in pairs}
        ev=gear.evaluated_get(bpy.context.evaluated_depsgraph_get());mesh=ev.to_mesh()
        try:
            points=[ev.matrix_world@mesh.vertices[i].co for p in ids for i in mesh.polygons[p].vertices]
            bounds={'minimum':[min(p[k] for p in points) for k in range(3)],'maximum':[max(p[k] for p in points) for k in range(3)]} if points else None
        finally:ev.to_mesh_clear()
        frame=OUT/(name+'.png');scene.render.filepath=str(frame)
        bpy.ops.render.render(write_still=True)
        row={'file':frame.name,'sha256':r.digest(frame),'Top':top,'Headset':headset,'pose':pose,
             'camera_yaw':yaw,'contact_gear_faces':len(ids),'contact_bounds_world_m':bounds,
             'components':c.overlap_components(gear,c.evaluated_tree(garment))}
        report['renders'].append(row);(OUT/'manifest.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        print('CONTACT_WITNESS_READY '+json.dumps(row),flush=True)
    report['source_unchanged']=r.digest(SOURCE)==SHA
    (OUT/'manifest.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':run()
