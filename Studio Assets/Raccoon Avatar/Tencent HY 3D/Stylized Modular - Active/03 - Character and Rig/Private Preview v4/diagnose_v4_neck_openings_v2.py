"""Trace the two dark Crewneck neckline marks without changing the source."""
import importlib.util
import json
import math
from collections import Counter
from pathlib import Path

import bpy
from mathutils import Vector

BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
OUT=ACTIVE/'05 - Review Previews'/'Private Preview v4'/'Stage 5 - Clothing Repair v2'/'Candidate 02'


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def run():
    r=load('neck_repair',BUILD/'repair_v4_dressed_v2.py')
    source=BUILD/'Raccoon - Dressed Master v2 Candidate 02.blend'
    if r.digest(source)!='18b33a86fa36663036b273e827d99ea1d3d305f1b1ba051e0a8e34a65315dfd7':raise RuntimeError('Candidate mismatch.')
    bpy.ops.wm.open_mainfile(filepath=str(source),load_ui=False)
    rig=bpy.data.objects['RaccoonRig'];r.CHECKS.controls(rig,{'Top':2,'Headset':2,'Vest':0});r.viewer_pose(rig)
    target=Vector((0,-.012,.60));location=target+Vector((0,-2.7,.15))
    rotation=(target-location).to_track_quat('-Z','Y')
    image=bpy.data.images.load(str(OUT/'Rendered Proof'/'crewneck-burgundy-arms-up-front.png'),check_existing=False)
    pixels=list(image.pixels);rows=[]
    dg=bpy.context.evaluated_depsgraph_get()
    for xmin,xmax in ((262,282),(354,374)):
        for y in range(246,273):
            for x in range(xmin,xmax):
                offset=((639-y)*640+x)*4;color=pixels[offset:offset+3]
                if max(color)>.17:continue
                origin=location+rotation@Vector((((x+.5)/640-.5)*1.36,(.5-(y+.5)/640)*1.36,0))
                direction=rotation@Vector((0,0,-1))
                hits=[];travel=origin.copy()
                for _ in range(6):
                    ok,co,normal,face,obj,matrix=bpy.context.scene.ray_cast(dg,travel,direction,distance=4.)
                    if not ok:break
                    hits.append({'object':obj.name,'face':face,'co':list(co),'backface':normal.dot(direction)>0,'distance':(co-origin).length})
                    travel=co+direction*.00002
                rows.append({'pixel':[x,y],'rgb':color,'origin':list(origin),'direction':list(direction),'hits':hits})
    counts=Counter((row['hits'][0]['object'],row['hits'][0]['backface']) if row['hits'] else ('miss',False) for row in rows)
    result={'source':str(source),'source_sha256':r.digest(source),'pixel_count':len(rows),
            'first_hits':[{'object':key[0],'backface':key[1],'count':value} for key,value in counts.items()], 'rays':rows}
    crew=bpy.data.objects['Crewneck'];evaluated=crew.evaluated_get(dg);mesh=evaluated.to_mesh()
    boundaries=[];edge_counts=Counter()
    for face in crew.data.polygons:
        for a,b in face.edge_keys:edge_counts[tuple(sorted((a,b)))]+=1
    upper_ids=set(i for edge,count in edge_counts.items() if count==1 for i in edge if crew.data.vertices[i].co.z>.76)
    for i in upper_ids:
        point=crew.matrix_world@mesh.vertices[i].co;local=rotation.inverted()@(point-location)
        boundaries.append({'id':i,'rest':list(crew.data.vertices[i].co),'posed':list(point),
                           'pixel':[(local.x/1.36+.5)*640,(.5-local.y/1.36)*640]})
    evaluated.to_mesh_clear();result['neckline_boundary']=boundaries
    body=bpy.data.objects['RaccoonBody']
    for modifier in body.modifiers:
        if modifier.type=='MASK':modifier.show_viewport=False
    body.update_tag();bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get()
    mask_off_counts=Counter()
    for row in rows:
        ok,co,normal,face,obj,matrix=bpy.context.scene.ray_cast(dg,Vector(row['origin']),Vector(row['direction']),distance=4.)
        row['mask_off_hit']={'object':obj.name,'face':face,'co':list(co),'backface':normal.dot(Vector(row['direction']))>0} if ok else None
        if ok and obj.name=='RaccoonBody':row['mask_off_hit']['source_vertices']=list(body.data.polygons[face].vertices)
        mask_off_counts[(obj.name,normal.dot(Vector(row['direction']))>0) if ok else ('miss',False)]+=1
    result['mask_off_first_hits']=[{'object':key[0],'backface':key[1],'count':value} for key,value in mask_off_counts.items()]
    (OUT/'neckline-mask-off-rays.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print('NECKLINE_RAYS '+json.dumps({'pixels':len(rows),'first_hits':result['first_hits'],'mask_off':result['mask_off_first_hits'],'uncovered_examples':[row for row in rows if not row['hits']][:3]}),flush=True)


if __name__=='__main__':run()
