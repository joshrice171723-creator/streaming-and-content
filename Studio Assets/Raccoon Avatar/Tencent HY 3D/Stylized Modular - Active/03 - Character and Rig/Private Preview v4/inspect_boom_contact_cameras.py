"""Find actual visible shaft faces instead of counting the joined headset."""
import importlib.util
import json
import math
from pathlib import Path

import bpy
from mathutils import Vector

BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
REVIEW=ACTIVE/'05 - Review Previews'/'Private Preview v4'
OUT=REVIEW/'Stage 5 - Local Boom Fit Study'/'Attempt 03'/'Camera Inspection'


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def run():
    p=load('camera_probe_poses',BUILD/'prove_local_boom_study.py')
    c=load('camera_probe_checks',BUILD/'check_v4_stage5_v1.py')
    r=load('camera_probe_hash',BUILD/'repair_v4_dressed_v2.py')
    if OUT.exists():raise RuntimeError('Preserve the first explicit shaft camera check.')
    _,source,sha=p.SOURCES[0]
    if r.digest(source)!=sha:raise RuntimeError('Frozen v4 changed.')
    bpy.ops.wm.open_mainfile(filepath=str(source),load_ui=False)
    rig=bpy.data.objects['RaccoonRig'];p.posed(c,rig,2,1,p.VARIANTS[0])
    gear=bpy.data.objects['Headset_Teal'];cloth=bpy.data.objects['Crewneck']
    group=next(g for g in gear.vertex_groups if g.name.startswith('Curved cheek boom'))
    ids=sorted(v.index for v in gear.data.vertices if any(g.group==group.index and g.weight>.5 for g in v.groups))
    moving=set(ids[9*8:26*8]);all_boom=set(ids)
    boom_faces={poly.index for poly in gear.data.polygons if set(poly.vertices).issubset(all_boom)}
    moving_faces={poly.index for poly in gear.data.polygons if set(poly.vertices)&moving}
    contacts={i for i,_ in c.evaluated_tree(gear).overlap(c.evaluated_tree(cloth))}
    dg=bpy.context.evaluated_depsgraph_get();ev=gear.evaluated_get(dg);mesh=ev.to_mesh()
    try:
        centers=[sum((ev.matrix_world@mesh.vertices[j].co for j in mesh.polygons[i].vertices),Vector())/len(mesh.polygons[i].vertices) for i in contacts]
        centroid=sum((ev.matrix_world@mesh.vertices[i].co for i in moving),Vector())/len(moving)
    finally:ev.to_mesh_clear()
    target=Vector((0,-.035,.84));rows=[]
    for yaw in (-170,-150,-130,-110,-90,-70,-50,-34,-20,0,34,100,180):
        a=math.radians(yaw);camera=target+Vector((2.7*math.sin(a),-2.7*math.cos(a),.15));direction=(target-camera).normalized()
        exact=0;near_changed=0;near_boom=0;depths=[]
        for center in centers:
            hit,point,_,face,obj,_=bpy.context.scene.ray_cast(dg,center-direction*3,direction,distance=3.02)
            if not hit:continue
            distance=(point-center).length*1000;depths.append(distance)
            exact+=obj==gear and face in contacts and distance<10
            near_changed+=obj==gear and face in moving_faces and distance<10
            near_boom+=obj==gear and face in boom_faces and distance<10
        rows.append({'yaw':yaw,'exact_contact_face_hits_under10mm':exact,'changed_shaft_face_hits_under10mm':near_changed,
                     'any_shaft_face_hits_under10mm':near_boom,'mean_first_depth_mm':sum(depths)/len(depths) if depths else None})
    candidates=[row for row in rows if row['yaw']<0]
    best=min(candidates,key=lambda row:(-row['changed_shaft_face_hits_under10mm'],row['mean_first_depth_mm']))
    result={'source':str(source),'source_sha256':sha,'changed_shaft_world_centroid':list(centroid),
            'contact_faces':len(contacts),'camera_sweep':rows,'preferred_teal_yaw':best['yaw'],
            'source_unchanged':r.digest(source)==sha}
    OUT.mkdir(parents=True);(OUT/'shaft-camera.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print('ACTUAL_SHAFT_CAMERAS '+json.dumps(result),flush=True)


if __name__=='__main__':run()
