"""Fit a modest steeper side strap to exact V05. Preserve all other gear."""
import importlib.util
import json
import math
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
FACE=BUILD/'Raccoon - Finished Face v05.blend'
FACE_SHA='80aad719b629ed31cf26e6e628f6af8389c1449d9ca0105e23d03b9a2f2bc330'
GEAR=BUILD/'Raccoon - Headgear Stage 5 v4.blend'
GEAR_SHA='559b52df68eaf9a42d2152f4c4cc28c7f0d9fa67c5d332df32a4bdbb4da3b569'
TARGET=BUILD/'Raccoon - Headgear Stage 5 v5.blend'
OUT=ACTIVE/'05 - Review Previews'/'Private Preview v4'/'Stage 5 - Strap Fit v5'


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def sag(angle,smooth):
    phi=min(angle,math.tau-angle)
    return -.012*float(smooth(.73,1.65,phi)*(1-smooth(2.65,math.pi,phi)))


def angle_of(point):return math.atan2(point.x,-(point.y+.012))%math.tau


def run():
    c=load('strap_v05_checks',BUILD/'check_v4_stage5_v1.py')
    r=load('strap_v05_repair',BUILD/'repair_v4_dressed_v2.py')
    if TARGET.exists():raise RuntimeError('Preserve the existing v5 gear.')
    if r.digest(FACE)!=FACE_SHA or r.digest(GEAR)!=GEAR_SHA:raise RuntimeError('A V05 fit input changed.')
    bpy.ops.wm.open_mainfile(filepath=str(FACE),load_ui=False)
    rig=bpy.data.objects['RaccoonRig'];body=bpy.data.objects['RaccoonBody'];c.neutral()
    c.controls(rig,{'Top':0,'CargoPants':0,'Gloves':0,'Vest':0})
    for name in c.SLOTS:
        if name in bpy.data.objects:bpy.data.objects.remove(bpy.data.objects[name],do_unlink=True)
    with bpy.data.libraries.load(str(GEAR),link=False) as (source,target):target.objects=list(c.SLOTS)
    for obj in target.objects:bpy.context.scene.collection.objects.link(obj)
    objects={name:bpy.data.objects[name] for name in c.SLOTS}
    original={name:r.positions(obj) for name,obj in objects.items()}
    # Combine neutral and jaw states. The fitting copy never writes the face.
    vertices=[];faces=[]
    for values in ({},{'JawOpen':.5},{'JawOpen':1.,'MouthSmile':.6}):
        c.neutral();c.set_face(values);rig.update_tag();bpy.context.view_layer.update()
        ev=body.evaluated_get(bpy.context.evaluated_depsgraph_get());mesh=ev.to_mesh();offset=len(vertices)
        vertices.extend(ev.matrix_world@v.co for v in mesh.vertices)
        faces.extend(tuple(i+offset for i in p.vertices) for p in mesh.polygons);ev.to_mesh_clear()
    surface=BVHTree.FromPolygons(vertices,faces)
    obj=objects['Goggles'];group=obj.vertex_groups['Snug angled temple strap']
    ids=[v.index for v in obj.data.vertices if any(g.group==group.index and g.weight>.5 for g in v.groups)]
    if len(ids)!=388:raise RuntimeError('The known four-vertex strap section contract changed.')
    rows=[ids[i:i+4] for i in range(0,len(ids),4)];offsets=[];directions=[];angles=[]
    for row in rows:
        center=sum((obj.data.vertices[i].co for i in row),Vector())/4
        angle=angle_of(center);angles.append(angle);dz=sag(angle,r.smooth)
        for i in row:obj.data.vertices[i].co.z+=dz
        direction=Vector((center.x,center.y+.012,0));radius=direction.length;direction.normalize();directions.append(direction)
        required=0.
        zs=[obj.data.vertices[i].co.z for i in row]
        for z in (min(zs),(min(zs)+max(zs))/2,max(zs)):
            for da in (-.022,0,.022):
                d=Vector((math.sin(angle+da),-math.cos(angle+da),0))
                required=max(required,r.outer_radius(surface,Vector((0,-.012,z)),d))
        offsets.append(max(0.,required+.0045-radius))
    # Raise neighboring offsets when required. Preserve each rectangular section.
    for _ in range(4):
        old=offsets[:]
        for i in range(len(rows)):
            neighbors=old[max(0,i-1):min(len(rows),i+2)]
            offsets[i]=max(old[i],sum(neighbors)/len(neighbors))
    if max(offsets)>.020:raise RuntimeError('The small strap fit exceeds its 20 mm radial limit.')
    for row,amount,direction in zip(rows,offsets,directions):
        for i in row:obj.data.vertices[i].co+=direction*amount
    for buckle in [g for g in obj.vertex_groups if g.name.startswith('Close narrow temple buckle')]:
        members=[v.index for v in obj.data.vertices if any(g.group==buckle.index and g.weight>.5 for g in v.groups)]
        center=sum((obj.data.vertices[i].co for i in members),Vector())/len(members);angle=angle_of(center)
        nearest=min(range(len(rows)),key=lambda i:abs(angles[i]-angle))
        delta=directions[nearest]*offsets[nearest]+Vector((0,0,sag(angle,r.smooth)))
        for i in members:obj.data.vertices[i].co+=delta
    obj.data.update()
    strap_faces=[p for p in obj.data.polygons if set(p.vertices).issubset(set(ids))]
    strap_tree=BVHTree.FromPolygons([v.co for v in obj.data.vertices],[tuple(p.vertices) for p in strap_faces])
    overlaps=strap_tree.overlap(surface)
    if overlaps:raise RuntimeError('The fitted strap still intersects the tested V05 surfaces: '+str(len(overlaps)))
    allowed=set(ids)
    for group in obj.vertex_groups:
        if group.name.startswith('Close narrow temple buckle'):
            allowed.update(v.index for v in obj.data.vertices if any(g.group==group.index and g.weight>.5 for g in v.groups))
    changed=[i for i,(old,new) in enumerate(zip(original['Goggles'],r.positions(obj))) if (Vector(old)-Vector(new)).length>1e-8]
    if not set(changed).issubset(allowed):raise RuntimeError('Non-strap goggles changed.')
    for name in ('Headset_Teal','Headset_B'):
        if not (original[name]==r.positions(objects[name])).all():raise RuntimeError('A headset changed.')
    maximum=max((Vector(original['Goggles'][i])-obj.data.vertices[i].co).length for i in changed)
    if maximum>.025:raise RuntimeError('The strap refit exceeds its 25 mm total limit.')
    # Save only the three independent slots. Never attach or save the face copy.
    for other in list(bpy.data.objects):
        if other.name not in c.SLOTS:bpy.data.objects.remove(other,do_unlink=True)
    bpy.data.orphans_purge(do_local_ids=True,do_linked_ids=True,do_recursive=True)
    bpy.context.preferences.filepaths.save_version=0;bpy.ops.wm.save_as_mainfile(filepath=str(TARGET))
    OUT.mkdir(parents=True,exist_ok=True)
    report={'face':str(FACE),'face_sha256':FACE_SHA,'source_gear':str(GEAR),'source_gear_sha256':GEAR_SHA,
            'output':str(TARGET),'output_sha256':r.digest(TARGET),'changed_vertices':len(changed),
            'maximum_shift_mm':maximum*1000,'maximum_radial_fit_mm':max(offsets)*1000,
            'maximum_side_lowering_mm':12,'strap_triangle_contacts_three_body_states':0,
            'only_strap_and_buckle_vertices_changed':True,'both_headsets_booms_cups_and_optics_exact':True,
            'inputs_unchanged':r.digest(FACE)==FACE_SHA and r.digest(GEAR)==GEAR_SHA,
            'scope':'New standalone V05 strap comparison. Combined portrait review remains.'}
    (OUT/'strap-fit.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('V05_STRAP_FIT '+json.dumps(report),flush=True)


if __name__=='__main__':run()
