"""Constrain the paired backing to capsule corners on a new gear study."""
import importlib.util
import json
import math
from pathlib import Path

import bpy
from mathutils import Vector

BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
SOURCE=BUILD/'Raccoon - Headgear Stage 5 v6 - Optic Study.blend'
SHA='e432ca87434d58471cadf7640e8bb6cd8feb4805503418bd6e90f40a4e494843'
TARGET=BUILD/'Raccoon - Headgear Stage 5 v7 - Pod Study.blend'
OUT=ACTIVE/'05 - Review Previews'/'Private Preview v4'/'Stage 5 - Pod Study v7'


def members(obj,group):
    return {v.index for v in obj.data.vertices if any(g.group==group.index and g.weight>.5 for g in v.groups)}


def run():
    spec=importlib.util.spec_from_file_location('pod_study_repair',BUILD/'repair_v4_dressed_v2.py')
    r=importlib.util.module_from_spec(spec);spec.loader.exec_module(r)
    if TARGET.exists():raise RuntimeError('Preserve the existing pod study.')
    if r.digest(SOURCE)!=SHA:raise RuntimeError('The shortlisted optic source changed.')
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE),load_ui=False)
    obj=bpy.data.objects['Goggles'];obj.data.update();mesh=obj.data
    original={name:r.positions(bpy.data.objects[name]) for name in ('Goggles','Headset_Teal','Headset_B')}
    allowed=set();changes=[];normal_updates=[]
    normals=[tuple(n.vector) for n in mesh.corner_normals]
    up=Vector((0,0,1))
    for side,numbers in ((-1,(1,2)),(1,(3,4))):
        centers=[];front=Vector()
        for number in numbers:
            ids=members(obj,obj.vertex_groups['Recessed optic '+str(number)])
            faces=[p for p in mesh.polygons if set(p.vertices).issubset(ids)]
            normal=sum((p.normal*p.area for p in faces),Vector()).normalized()
            if normal.y>0:normal.negate()
            front+=normal
            # The convex surface has a 6 mm center sag. Its mean is 3 mm forward of the rim.
            points=[mesh.vertices[i].co for i in ids]
            center=sum(points,Vector())/len(points)
            # The XZ center does not depend on that sag. Recover the exact rim plane from the farthest radial vertices.
            radial=lambda p:((p-center)-normal*(p-center).dot(normal)).length
            radius=max(radial(p) for p in points)
            rim=[p for p in points if radial(p)>radius-.000001]
            centers.append(sum(rim,Vector())/len(rim))
        front.normalize();horizontal=Vector((-front.y,front.x,0)).normalized()
        center=(centers[0]+centers[1])/2-front*.048+up*.001
        group=obj.vertex_groups['Independent paired optical frame '+str(side)]
        ids=members(obj,group);allowed.update(ids);moved=0.;count=0
        for i in ids:
            old=mesh.vertices[i].co.copy();v=old-center;x=v.dot(horizontal);z=v.z
            qx=max(abs(x)-.0345,0.);length=math.hypot(qx,z)
            if length>.033:
                nx=math.copysign(.0345+.033*qx/length,x) if qx else x
                nz=.033*z/length
                mesh.vertices[i].co+=horizontal*(nx-x)+up*(nz-z)
                moved=max(moved,(mesh.vertices[i].co-old).length);count+=1
        normal_updates.append((ids,center,horizontal,front))
        rail=obj.vertex_groups['Paired olive mounting rail '+str(side)];rail_ids=members(obj,rail);allowed.update(rail_ids)
        rail_center=sum((mesh.vertices[i].co for i in rail_ids),Vector())/len(rail_ids)
        for i in rail_ids:
            v=mesh.vertices[i].co-rail_center
            mesh.vertices[i].co-=horizontal*v.dot(horizontal)*.06+up*v.z*.15
        changes.append({'pod':side,'corner_vertices_moved':count,'maximum_corner_move_mm':moved*1000,
                        'capsule_radius_mm':33,'capsule_center_spacing_mm':69,'rail_width_scale':.94,'rail_height_scale':.85})
    mount_ids=members(obj,obj.vertex_groups['Small central mount'])
    mount_center=sum((mesh.vertices[i].co for i in mount_ids),Vector())/len(mount_ids)
    for label in ('Small central mount','Central mount inset'):
        ids=members(obj,obj.vertex_groups[label]);allowed.update(ids)
        for i in ids:
            v=mesh.vertices[i].co-mount_center
            mesh.vertices[i].co=mount_center+Vector((v.x*.8,v.y*.85,v.z*.75))+Vector((0,0,-.002))
    mesh.update()
    if not hasattr(mesh,'normals_split_custom_set'):raise RuntimeError('Preserve the source normals until the API is available.')
    for ids,center,horizontal,front in normal_updates:
        for p in mesh.polygons:
            if not set(p.vertices).issubset(ids):continue
            for li in p.loop_indices:
                point=mesh.vertices[mesh.loops[li].vertex_index].co-center;x=point.dot(horizontal)
                radial=horizontal*(x-max(-.0345,min(.0345,x)))+up*point.z
                if radial.length<1e-8:continue
                old=Vector(normals[li]);depth=max(-1.,min(1.,old.dot(front)))
                normals[li]=tuple((front*depth+radial.normalized()*math.sqrt(max(0.,1-depth*depth))).normalized())
    mesh.normals_split_custom_set(normals)
    old_glass=next(m for m in mesh.materials if m and m.name.startswith('Convex recessed green optic study v6'))
    glass=old_glass.copy();glass.name='Convex green optics restrained reflection v7'
    bs=glass.node_tree.nodes['Principled BSDF'];bs.inputs['Roughness'].default_value=.20
    bs.inputs['Specular IOR Level'].default_value=.28;bs.inputs['Coat Weight'].default_value=.14
    for i,mat in enumerate(mesh.materials):
        if mat==old_glass:mesh.materials[i]=glass
    changed={i for i,(a,b) in enumerate(zip(original['Goggles'],r.positions(obj))) if (Vector(a)-Vector(b)).length>1e-8}
    if not changed.issubset(allowed):raise RuntimeError('A ring, optic or strap changed.')
    if any(not (original[name]==r.positions(bpy.data.objects[name])).all() for name in ('Headset_Teal','Headset_B')):raise RuntimeError('A headset changed.')
    bpy.context.preferences.filepaths.save_version=0;bpy.ops.wm.save_as_mainfile(filepath=str(TARGET))
    OUT.mkdir(parents=True,exist_ok=True)
    report={'source':str(SOURCE),'source_sha256':SHA,'output':str(TARGET),'output_sha256':r.digest(TARGET),
            'pods':changes,'central_mount_scale':[.8,.85,.75],'central_mount_seat_mm':2,
            'lens_reflection':{'roughness':.20,'specular_ior_level':.28,'coat':.14},
            'four_rings_optic_surfaces_strap_buckles_and_both_headsets_exact':True,'new_triangles':0,
            'source_unchanged':r.digest(SOURCE)==SHA,'scope':'Experimental pod comparison only. Exact face v06 and GLB checks remain.'}
    (OUT/'pod-study.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('V07_POD_STUDY '+json.dumps(report),flush=True)


if __name__=='__main__':run()
