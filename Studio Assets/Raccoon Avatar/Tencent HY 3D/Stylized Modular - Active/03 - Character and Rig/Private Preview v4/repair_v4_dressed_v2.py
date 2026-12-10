"""Repair observed raised-hand strain and clothing coverage on a new copy.

Keep the face, morph coordinates, teeth, and gear exact to the v1 master.
Write a candidate first. Freeze only after the requested pose review.
"""
import argparse
import hashlib
import importlib.util
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree


BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
SOURCE=BUILD/'Raccoon - Dressed Master.blend'
SOURCE_SHA='9b7cb2c7cedb7c716aea8863754d44f2a13206b2001544b26d9aa3b715b38f28'
TARGET=BUILD/'Raccoon - Dressed Master v2 Candidate 01.blend'
OUT=ACTIVE/'05 - Review Previews'/'Private Preview v4'/'Stage 5 - Clothing Repair v2'/'Candidate 01'
COVERAGE=ACTIVE/'04 - Wardrobe and Props'/'Wardrobe - Final Fit'/'garment-body-coverage.json'
GARMENTS=('Hoodie','Crewneck','Vest','CargoPants','Gloves')


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result);return result


CHECKS=load('stage5_repair_checks',BUILD/'check_v4_stage5_v1.py')


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def smooth(a,b,x):
    t=np.clip((x-a)/(b-a),0.,1.)
    return t*t*(3-2*t)


def positions(obj):return np.array([v.co[:] for v in obj.data.vertices],dtype=np.float64)


def weight_matrix(obj,bones):
    lookup={name:i for i,name in enumerate(bones)}
    groups={g.index:lookup[g.name] for g in obj.vertex_groups if g.name in lookup}
    result=np.zeros((len(obj.data.vertices),len(bones)))
    for v in obj.data.vertices:
        for g in v.groups:
            if g.group in groups:result[v.index,groups[g.group]]=g.weight
    return result


def commit_weights(obj,bones,before,after):
    changed=np.flatnonzero(np.max(np.abs(before-after),axis=1)>1e-7).tolist()
    if not changed:return []
    for group in obj.vertex_groups:
        if group.name in bones:group.remove(changed)
    for i in changed:
        row=after[i]
        keep=np.argsort(row)[-4:]
        keep=[j for j in keep if row[j]>.00001]
        total=sum(row[j] for j in keep)
        if total<.9:raise RuntimeError('The repaired weights are not normalized.')
        normalized=row[keep]/total
        after[i]=0.
        after[i,keep]=normalized
        for j in keep:
            group=obj.vertex_groups.get(bones[j]) or obj.vertex_groups.new(name=bones[j])
            group.add([i],float(after[i,j]),'REPLACE')
    obj.data.update();obj.update_tag()
    return changed


def repair_hands(obj,bones,matrix,glove=False):
    p=positions(obj);result=matrix.copy()
    if glove:ids=np.arange(len(p))
    else:ids=np.flatnonzero((np.abs(p[:,0])>.235)&(p[:,2]>.245)&(p[:,2]<.495))
    for i in ids:
        side='L' if p[i,0]>0 else 'R'
        hand=1. if glove else float(1-smooth(.424,.485,p[i,2]))
        result[i]=0.
        result[i,bones.index('Hand_'+side)]=hand
        result[i,bones.index('Forearm_'+side)]=1-hand
    return result


def smooth_shoulders(obj,bones,matrix):
    p=positions(obj);result=matrix.copy()
    ax=np.abs(p[:,0]);z=p[:,2]
    amount=smooth(.475,.515,z)*(1-smooth(.790,.835,z))
    ids=np.flatnonzero(amount>.00001)
    # Replace nearest-surface jumps with continuous torso/sleeve fields.
    # The wide transition follows the shoulder. It does not limit arm motion.
    for i in ids:
        side='L' if p[i,0]>0 else 'R'
        arm=float(smooth(.070,.195,ax[i])*(1-smooth(.705,.785,z[i])))
        fore=float(1-smooth(.530,.635,z[i]))
        chest=float(smooth(.490,.570,z[i]))
        neck=float(smooth(.700,.780,z[i]))
        desired=np.zeros(len(bones))
        desired[bones.index('Spine')]=(1-arm)*(1-chest)
        desired[bones.index('Chest')]=(1-arm)*chest*(1-neck)
        desired[bones.index('Neck')]=(1-arm)*chest*neck
        desired[bones.index('UpperArm_'+side)]=arm*(1-fore)
        desired[bones.index('Forearm_'+side)]=arm*fore
        result[i]=matrix[i]*(1-amount[i])+desired*amount[i]
    return repair_hands(obj,bones,result)


def raw_tree(obj):return BVHTree.FromPolygons([v.co for v in obj.data.vertices],[tuple(f.vertices) for f in obj.data.polygons])


def outer_radius(surface,origin,direction):
    travel=0.;radius=0.
    for _ in range(32):
        hit,normal,_,_=surface.ray_cast(origin+direction*travel,direction,.30-travel)
        if hit is None:break
        distance=(hit-origin).dot(direction)
        if normal.dot(direction)>.03:radius=max(radius,distance)
        travel=distance+.00001
        if travel>=.30:break
    return radius


def fit_crew_hem(crew,pants):
    before=positions(crew);surface=raw_tree(pants);changed=[]
    for v in crew.data.vertices:
        x,y,z=v.co
        if z>=.465 or abs(x)>.18:continue
        blend=float(1-smooth(.408,.465,z))
        # The rear center is the tail opening, not the trouser waist.
        # Fade the fit there instead of dragging its inset hem over the tail.
        tail=float(smooth(.015,.055,y)*(1-smooth(.055,.100,abs(x))))
        blend*=1-tail
        direction=Vector((x,y-.013,0))
        if direction.length<.01:continue
        radius=direction.length;direction.normalize()
        origin=Vector((0,.013,min(.400,max(.385,z))))
        outside=outer_radius(surface,origin,direction)
        if outside<=0:continue
        shift=max(0.,outside+.003-radius)*blend
        if shift>.065:raise RuntimeError('The hem fit exceeds the local waist correction limit.')
        if shift>1e-6:
            v.co.x+=direction.x*shift;v.co.y+=direction.y*shift;changed.append(v.index)
    crew.data.update()
    return before,changed


def repair_cargo_uv(obj):
    layers=list(obj.data.uv_layers)
    if not layers:raise RuntimeError('CargoPants has no existing UV set.')
    actual=next((u for u in layers if u.active_render),obj.data.uv_layers.active or layers[0]).name
    rows=[]
    for material in obj.data.materials:
        if material is None or not material.use_nodes:continue
        nodes,links=material.node_tree.nodes,material.node_tree.links
        textures=[n for n in nodes if n.type=='TEX_IMAGE' and n.image]
        before=[{'node':n.name,'uv_map':n.uv_map,'present_on_mesh':n.uv_map in obj.data.uv_layers} for n in nodes if n.type=='UVMAP']
        images={n.image.name:hashlib.sha256(n.image.packed_file.data).hexdigest() if n.image.packed_file else None for n in textures}
        uv=next((n for n in nodes if n.type=='UVMAP'),None) or nodes.new('ShaderNodeUVMap')
        uv.uv_map=actual;uv.label='CargoPants existing UV set'
        for texture in textures:links.new(uv.outputs['UV'],texture.inputs['Vector'])
        rows.append({'material':material.name,'mesh_uv_layers':[u.name for u in layers],'old_uv_nodes':before,
                     'assigned_uv':actual,'texcoord_index':list(obj.data.uv_layers).index(obj.data.uv_layers[actual]),'packed_images':images})
    return rows


def rebuild_mask_parity(body,rig):
    source=json.loads(COVERAGE.read_text(encoding='utf-8-sig'))
    neighbors=[set() for _ in body.data.vertices]
    for face in body.data.polygons:
        members=set(face.vertices)
        for i in members:neighbors[i].update(members)
    covers={name:set(values) for name,values in source['garments'].items() if values}
    # Keep the tail-root skin where the crewneck does not cover the back waist.
    covers['Crewneck']={i for i in covers['Crewneck'] if not (body.data.vertices[i].co.z<.46 and body.data.vertices[i].co.y>.075 and abs(body.data.vertices[i].co.x)<.10)}
    inside={name:{i for i in values if neighbors[i].issubset(values)} for name,values in covers.items()}
    for name,values in inside.items():
        group=body.vertex_groups['Covered by '+name]
        group.remove(list(range(len(body.data.vertices))));group.add(sorted(values),1.,'REPLACE')
    tagged={}
    for face in body.data.polygons:
        if body.data.materials[face.material_index].name.startswith('BodyCover_'):face.material_index=0
        members=set(face.vertices)
        mask=tuple(name for name in GARMENTS if name in inside and bool(members&inside[name]))
        if not mask:continue
        if mask not in tagged:
            signature='|'.join(mask)
            material=next((m for m in body.data.materials if m and m.get('Stage 5 covered garments')==signature),None)
            if material is None:
                material=body.data.materials[0].copy();material.name='BodyCover_'+'_'.join(mask)
                material['Stage 5 covered garments']=signature;body.data.materials.append(material)
            tagged[mask]=next(i for i,m in enumerate(body.data.materials) if m==material)
        face.material_index=tagged[mask]
    body.update_tag();bpy.context.view_layer.update()
    parity=[]
    for top in (0,1,2):
        for cargo in (0,1):
            CHECKS.controls(rig,{'Top':top,'CargoPants':cargo})
            active=set()
            if top==1:active.add('Hoodie')
            if top==2:active.add('Crewneck')
            if cargo:active.add('CargoPants')
            predicted=sum(not any(set(f.vertices)&inside[name] for name in active) for f in body.data.polygons)
            evaluated=body.evaluated_get(bpy.context.evaluated_depsgraph_get());mesh=evaluated.to_mesh()
            actual=len(mesh.polygons);evaluated.to_mesh_clear()
            if actual!=predicted:raise RuntimeError('Native/export mask parity failed: '+str((top,cargo,actual,predicted)))
            parity.append({'Top':top,'CargoPants':cargo,'native_faces':actual,'export_visible_faces':predicted})
    return inside,parity


def viewer_pose(rig):
    CHECKS.neutral()
    for side,sign in (('L',1),('R',-1)):
        CHECKS.aim_bone(rig,'UpperArm_'+side,(.83*sign,-.10,.49))
        CHECKS.aim_bone(rig,'Forearm_'+side,(.35*sign,-.40,.78))
    rig.update_tag();bpy.context.view_layer.update()


def edge_strain(obj,selector=None):
    evaluated=obj.evaluated_get(bpy.context.evaluated_depsgraph_get());mesh=evaluated.to_mesh()
    try:
        rows=[]
        if len(mesh.vertices)<len(obj.data.vertices):return {'scope':'Masked topology; skipped index-based strain.'}
        for edge in obj.data.edges:
            a,b=edge.vertices
            if selector and not (selector(obj.data.vertices[a].co) or selector(obj.data.vertices[b].co)):continue
            rest=(obj.data.vertices[a].co-obj.data.vertices[b].co).length
            if rest>.00001:rows.append(((mesh.vertices[a].co-mesh.vertices[b].co).length/rest,a,b))
        rows.sort(reverse=True)
        return {'maximum_ratio':rows[0][0] if rows else 0.,'worst_edges':rows[:5]}
    finally:evaluated.to_mesh_clear()


def run(candidate=2):
    global TARGET,OUT
    TARGET=BUILD/('Raccoon - Dressed Master v2 Candidate %02d.blend'%candidate)
    OUT=ACTIVE/'05 - Review Previews'/'Private Preview v4'/'Stage 5 - Clothing Repair v2'/('Candidate %02d'%candidate)
    if TARGET.exists():raise RuntimeError('This candidate exists. Use a new candidate number.')
    if digest(SOURCE)!=SOURCE_SHA:raise RuntimeError('The frozen v1 master changed.')
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE),load_ui=False)
    rig,body=bpy.data.objects['RaccoonRig'],bpy.data.objects['RaccoonBody']
    CHECKS.neutral();CHECKS.controls(rig)
    bones=[b.name for b in rig.data.bones]
    core=CHECKS.core_signature();skeleton=CHECKS.bone_signature(rig);drivers=CHECKS.face_driver_signature()
    gear={n:positions(bpy.data.objects[n]) for n in CHECKS.SLOTS}
    patch={'source':str(SOURCE),'source_sha256':SOURCE_SHA,'body_hand_weights':[],'garments':{},'scope':'Local weights, crewneck hem/coverage, and cargo UV only.'}
    before=weight_matrix(body,bones);after=repair_hands(body,bones,before)
    changed=commit_weights(body,bones,before,after)
    for i in changed:
        patch['body_hand_weights'].append({'id':i,'expected_rest':list(body.data.vertices[i].co),'weights':[(bones[j],float(after[i,j])) for j in np.flatnonzero(after[i]>.00001)]})
    for name in ('Hoodie','Crewneck','Gloves'):
        obj=bpy.data.objects[name];original_points=positions(obj);old=weight_matrix(obj,bones)
        new=repair_hands(obj,bones,old,True) if name=='Gloves' else smooth_shoulders(obj,bones,old)
        ids=commit_weights(obj,bones,old,new)
        patch['garments'][name]={'expected_vertices':len(obj.data.vertices),'source_coordinate_sha256':CHECKS.vector_digest(original_points),
                                  'weight_changes':[{'id':i,'weights':[(bones[j],float(new[i,j])) for j in np.argsort(new[i])[-4:] if new[i,j]>.00001]} for i in ids]}
    crew=bpy.data.objects['Crewneck'];hem_before,hem_ids=fit_crew_hem(crew,bpy.data.objects['CargoPants'])
    patch['garments']['Crewneck']['hem_changes']=[{'id':i,'expected_rest':hem_before[i].tolist(),'rest':list(crew.data.vertices[i].co)} for i in hem_ids]
    uv_report=repair_cargo_uv(bpy.data.objects['CargoPants'])
    inside,parity=rebuild_mask_parity(body,rig)
    patch['inside_mask_vertices']={name:sorted(values) for name,values in inside.items()}
    patch['cargo_uv']=uv_report
    # Body and face coordinates stay exact. Only the garment hem can change.
    after_core=CHECKS.core_signature()
    if after_core!=core or CHECKS.bone_signature(rig)!=skeleton or CHECKS.face_driver_signature()!=drivers:
        raise RuntimeError('The local clothing repair changed protected face data.')
    if any(not np.array_equal(positions(bpy.data.objects[name]),points) for name,points in gear.items()):
        raise RuntimeError('Verified headgear changed.')
    CHECKS.controls(rig,{'Top':0,'Headset':1,'Goggles':1,'CargoPants':0,'Gloves':1,'Vest':0})
    viewer_pose(rig)
    strain={'body_hands':edge_strain(body,lambda p:abs(p.x)>.235 and p.z<.495),
            'gloves':edge_strain(bpy.data.objects['Gloves'])}
    for name,top in (('Hoodie',1),('Crewneck',2)):
        CHECKS.controls(rig,{'Top':top})
        strain[name+'_shoulders']=edge_strain(bpy.data.objects[name],lambda p:.49<p.z<.81 and .04<abs(p.x)<.250)
    if strain['body_hands'].get('maximum_ratio',0)>2.:raise RuntimeError('The raised hand skin still stretches.')
    CHECKS.neutral();CHECKS.controls(rig)
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(TARGET))
    OUT.mkdir(parents=True,exist_ok=True)
    patch['output']=str(TARGET);patch['output_sha256']=digest(TARGET)
    (OUT/'portable-clothing-patch.json').write_text(json.dumps(patch,indent=2)+'\n',encoding='utf-8')
    report={'source':str(SOURCE),'source_sha256':SOURCE_SHA,'builder_sha256':digest(Path(__file__)),
            'candidate':str(TARGET),'candidate_sha256':patch['output_sha256'],
            'body_hand_vertices_changed':len(changed),'garment_weight_changes':{n:len(v['weight_changes']) for n,v in patch['garments'].items()},
            'crewneck_hem_vertices_changed':len(hem_ids),'native_export_mask_parity':parity,'cargo_uv':uv_report,'viewer_pose_strain':strain,
            'face_morphs_teeth_uvs_bones_and_headgear_preserved':True,'input_unchanged':digest(SOURCE)==SOURCE_SHA,
            'scope':'Working candidate. Await both raised-pose visual checks before freezing.'}
    (OUT/'repair-report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('CLOTHING_V2_CANDIDATE '+json.dumps(report),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--candidate',type=int,default=2)
    run(parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []).candidate)
