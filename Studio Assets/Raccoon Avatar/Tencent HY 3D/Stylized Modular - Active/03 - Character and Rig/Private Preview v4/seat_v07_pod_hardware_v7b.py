"""Seat experimental pod hardware with small measured supports on a copy."""
import importlib.util
import json
import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
SOURCE=BUILD/'Raccoon - Headgear Stage 5 v7 - Pod Study.blend'
SHA='7500f017eef736c2968d6e4cca6542e0baaad03089b5e4cf4fbfce90c189183d'
TARGET=BUILD/'Raccoon - Headgear Stage 5 v7b - Seated Pods.blend'
OUT=ACTIVE/'05 - Review Previews'/'Private Preview v4'/'Stage 5 - Seated Pods v7b'


def ids_for(obj,label):
    group=obj.vertex_groups[label]
    return {v.index for v in obj.data.vertices if any(g.group==group.index and g.weight>.5 for g in v.groups)}


def component_tree(obj,label):
    ids=ids_for(obj,label)
    return BVHTree.FromPolygons([v.co for v in obj.data.vertices],
                               [tuple(p.vertices) for p in obj.data.polygons if set(p.vertices).issubset(ids)])


def block(label,center,dimensions,axes,material,parts):
    xaxis,yaxis,zaxis=axes;vertices=[]
    for z in (-1,1):
        for y in (-1,1):
            for x in (-1,1):vertices.append(center+xaxis*(x*dimensions[0]/2)+yaxis*(y*dimensions[1]/2)+zaxis*(z*dimensions[2]/2))
    faces=[(0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3)]
    mesh=bpy.data.meshes.new(label);mesh.from_pydata(vertices,[],faces);mesh.update()
    bm=bmesh.new();bm.from_mesh(mesh);bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces));bm.to_mesh(mesh);bm.free()
    obj=bpy.data.objects.new(label,mesh);bpy.context.scene.collection.objects.link(obj);mesh.materials.append(material)
    bpy.context.view_layer.objects.active=obj;obj.select_set(True)
    bevel=obj.modifiers.new('Small seated edge radius','BEVEL');bevel.width=.0006;bevel.segments=2
    bpy.ops.object.modifier_apply(modifier=bevel.name)
    for face in mesh.polygons:face.use_smooth=True
    normal=obj.modifiers.new('Stable support normals','WEIGHTED_NORMAL');normal.keep_sharp=True
    bpy.ops.object.modifier_apply(modifier=normal.name)
    obj.vertex_groups.new(name=label).add(list(range(len(mesh.vertices))),1.,'REPLACE')
    obj.select_set(False);parts.append(obj);return obj


def run():
    spec=importlib.util.spec_from_file_location('seat_hardware_repair',BUILD/'repair_v4_dressed_v2.py')
    r=importlib.util.module_from_spec(spec);spec.loader.exec_module(r)
    if TARGET.exists():raise RuntimeError('Preserve the existing seated study.')
    if r.digest(SOURCE)!=SHA:raise RuntimeError('The pod candidate changed.')
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE),load_ui=False)
    obj=bpy.data.objects['Goggles'];original=r.positions(obj);allowed=set();parts=[];seats=[]
    material=next(m for m in obj.data.materials if m and m.name.startswith('Satin graphitic olive backing v4'))
    for group in obj.vertex_groups:
        if group.name.startswith('Paired olive mounting rail'):
            ids=ids_for(obj,group.name);allowed.update(ids)
            for i in ids:obj.data.vertices[i].co.z-=.0024
        elif group.name in ('Small central mount','Central mount inset'):
            ids=ids_for(obj,group.name);allowed.update(ids)
            for i in ids:obj.data.vertices[i].co.z-=.002
    obj.data.update();up=Vector((0,0,1))
    for side in (-1,1):
        front=Vector((math.sin(side*.10),-math.cos(side*.10),0));horizontal=Vector((-front.y,front.x,0))
        center=Vector((side*.076,-.160,1.004));tree=component_tree(obj,'Independent paired optical frame '+str(side))
        rail_ids=ids_for(obj,'Paired olive mounting rail '+str(side));rail_bottom=min(obj.data.vertices[i].co.z for i in rail_ids)
        for endpoint in (-1,1):
            foot=center+horizontal*(endpoint*.047)-front*.003;hits=[]
            for dx in (-.005,0,.005):
                for dy in (-.004,0,.004):
                    origin=foot+horizontal*dx+front*dy;origin.z=1.10
                    hit,_,_,_=tree.ray_cast(origin,-up,.2)
                    if hit is not None:hits.append(hit.z)
            if not hits:raise RuntimeError('The rail foot has no physical pod underneath.')
            bottom=min(hits)-.0015;top=rail_bottom+.001
            if top-bottom>.020:raise RuntimeError('The rail support is no longer compact.')
            foot.z=(bottom+top)/2;label='Compact seated rail foot '+str(side)+' '+str(endpoint)
            block(label,foot,(.010,.008,top-bottom),(horizontal,front,up),material,parts)
            seats.append({'component':label,'bottom_z':bottom,'top_z':top,'height_mm':(top-bottom)*1000})
    axes=(Vector((1,0,0)),Vector((0,1,0)),up)
    block('Compact central pod coupler',Vector((0,-.159,1.026)),(.040,.012,.008),axes,material,parts)
    start=Vector((0,-.155,1.029));end=Vector((0,-.143,1.045));direction=(end-start).normalized()
    xaxis=Vector((1,0,0));yaxis=direction.cross(xaxis).normalized()
    block('Short central mount foot',(start+end)/2,(.010,.008,(end-start).length),(xaxis,yaxis,direction),material,parts)
    bpy.ops.object.select_all(action='DESELECT');obj.select_set(True)
    for part in parts:part.select_set(True)
    bpy.context.view_layer.objects.active=obj;bpy.ops.object.join();obj.data.update()
    changed={i for i,(a,b) in enumerate(zip(original,r.positions(obj))) if (Vector(a)-Vector(b)).length>1e-8}
    if not changed.issubset(allowed):raise RuntimeError('A pod, lens or strap changed during seating.')
    connectivity=[]
    for side in (-1,1):
        for endpoint in (-1,1):
            label='Compact seated rail foot '+str(side)+' '+str(endpoint);tree=component_tree(obj,label)
            hits={'pod':bool(tree.overlap(component_tree(obj,'Independent paired optical frame '+str(side)))),
                  'rail':bool(tree.overlap(component_tree(obj,'Paired olive mounting rail '+str(side))))}
            if not all(hits.values()):raise RuntimeError('A rail foot does not connect both surfaces: '+str((label,hits)))
            connectivity.append({'component':label,**hits})
    coupler=component_tree(obj,'Compact central pod coupler');mount=component_tree(obj,'Short central mount foot')
    checks={'coupler_left_pod':bool(coupler.overlap(component_tree(obj,'Independent paired optical frame -1'))),
            'coupler_right_pod':bool(coupler.overlap(component_tree(obj,'Independent paired optical frame 1'))),
            'mount_foot_coupler':bool(mount.overlap(coupler)),
            'mount_foot_upper_mount':bool(mount.overlap(component_tree(obj,'Small central mount')))}
    if not all(checks.values()):raise RuntimeError('A central connection remains open: '+str(checks))
    bpy.context.preferences.filepaths.save_version=0;bpy.ops.wm.save_as_mainfile(filepath=str(TARGET))
    OUT.mkdir(parents=True,exist_ok=True)
    report={'source':str(SOURCE),'source_sha256':SHA,'output':str(TARGET),'output_sha256':r.digest(TARGET),
            'rail_lowering_mm':2.4,'central_mount_lowering_mm':2,'rail_seats':seats,'rail_connectivity':connectivity,
            'central_connectivity':checks,'rings_convex_green_lenses_pods_strap_booms_and_cups_preserved':True,
            'source_unchanged':r.digest(SOURCE)==SHA,'scope':'Experimental physical seating repair. Matched combined and exact V06 body checks remain.'}
    (OUT/'seating.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('V07B_SEATED '+json.dumps(report),flush=True)


if __name__=='__main__':run()
