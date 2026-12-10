"""Move only the two boom shafts outside the approved cheek fur.

Preserve the v2 glass, capsules, cups, straps, and rigid slots.
Keep every tube cross-section intact while fitting its centerline.
"""
import hashlib
import json
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree


BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
SOURCE=BUILD/'Raccoon - Headgear Stage 5 v2.blend'
SOURCE_SHA='3fb97684a7403731c7633f6f3fe8fa282fe1727d3f6da17849be43a94dceb578'
FACE=BUILD/'Raccoon - Finished Face v03.blend'
FACE_SHA='998e9862172b8951e028253cb91227f68e58aca301ed70c25058644bdc9b161b'
TARGET=BUILD/'Raccoon - Headgear Stage 5 v3.blend'
OUT=ACTIVE/'05 - Review Previews'/'Private Preview v4'/'Stage 5 - Headgear v3'
SLOTS=('Goggles','Headset_Teal','Headset_B')


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def tree(points,faces):return BVHTree.FromPolygons([Vector(p) for p in points],faces)


def body_radius(surface,y,z,side):
    origin=Vector((0,y,z));direction=Vector((side,0,0));travel=0.;radius=0.
    for _ in range(48):
        hit,normal,_,_=surface.ray_cast(origin+direction*travel,direction,.30-travel)
        if hit is None:break
        distance=(hit-origin).dot(direction)
        if normal.dot(direction)>.05:radius=max(radius,distance)
        travel=distance+.00001
        if travel>=.30:break
    return radius


def body_points(body,jaw=0.,smile=0.):
    keys=body.data.shape_keys.key_blocks
    basis=np.array([v.co[:] for v in keys['Basis'].data])
    for name,value in (('JawOpen',jaw),('MouthSmile',smile)):
        basis+=(np.array([v.co[:] for v in keys[name].data])-np.array([v.co[:] for v in keys['Basis'].data]))*value
    return basis


def boom_members(obj):
    group=next(g for g in obj.vertex_groups if g.name.startswith('Curved cheek boom'))
    return sorted(v.index for v in obj.data.vertices if any(g.group==group.index and g.weight>.5 for g in v.groups))


def boom_contacts(obj,ids,body_tree):
    pairs=tree([v.co for v in obj.data.vertices],[tuple(p.vertices) for p in obj.data.polygons]).overlap(body_tree)
    members=set(ids)
    return sorted({i for i,_ in pairs if any(v in members for v in obj.data.polygons[i].vertices)})


def run():
    if TARGET.exists():raise RuntimeError('The v3 output already exists. Use a new version.')
    if digest(SOURCE)!=SOURCE_SHA or digest(FACE)!=FACE_SHA:raise RuntimeError('An immutable fit input changed.')
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE),load_ui=False)
    gear={name:bpy.data.objects[name] for name in SLOTS}
    original={name:np.array([v.co[:] for v in obj.data.vertices]) for name,obj in gear.items()}
    topology={name:[tuple(p.vertices) for p in obj.data.polygons] for name,obj in gear.items()}
    with bpy.data.libraries.load(str(FACE),link=False) as (available,target):target.objects=['RaccoonBody']
    body=target.objects[0]
    faces=[tuple(p.vertices) for p in body.data.polygons]
    body_tree=tree(body_points(body),faces)
    report={}
    for name,side in (('Headset_Teal',-1),('Headset_B',1)):
        obj=gear[name];ids=boom_members(obj)
        if len(ids)%8:raise RuntimeError('The eight-sided boom cross-sections changed.')
        rings=[ids[i:i+8] for i in range(0,len(ids),8)]
        centers=[sum((obj.data.vertices[i].co for i in ring),Vector())/8 for ring in rings]
        if any(max((obj.data.vertices[i].co-center).length for i in ring)>.0031 for ring,center in zip(rings,centers)):
            raise RuntimeError('The boom vertex order no longer contains intact round sections.')
        before=boom_contacts(obj,ids,body_tree)
        shifts=[0.]*len(rings)
        ring_for_vertex={i:r for r,ring in enumerate(rings) for i in ring}
        # Move only the stations that produce actual intersecting triangles.
        for _ in range(12):
            contacts=boom_contacts(obj,ids,body_tree)
            if not contacts:break
            touched={ring_for_vertex[i] for face in contacts for i in obj.data.polygons[face].vertices if i in ring_for_vertex}
            for r in touched:shifts[r]+=.003
            for _ in range(2):
                shifts=[max(value,(shifts[max(0,i-1)]+2*value+shifts[min(len(shifts)-1,i+1)])/4) for i,value in enumerate(shifts)]
            if max(shifts)>.030:raise RuntimeError('The local shaft fit exceeds 30 mm.')
            for ring,shift in zip(rings,shifts):
                for i in ring:obj.data.vertices[i].co.x=original[name][i,0]+side*shift
            obj.data.update()
        obj.data.update()
        after={}
        for pose,jaw,smile in (('neutral',0.,0.),('jaw-half',.5,0.),('jaw-full-smile',1.,.6)):
            after[pose]=len(boom_contacts(obj,ids,tree(body_points(body,jaw,smile),faces)))
        if any(after.values()):raise RuntimeError('The fitted shaft still touches cheek geometry: '+str(after))
        untouched=[i for i in range(len(obj.data.vertices)) if i not in set(ids)]
        current=np.array([v.co[:] for v in obj.data.vertices])
        if not np.array_equal(current[untouched],original[name][untouched]):raise RuntimeError('A non-boom coordinate changed.')
        report[name]={'boom_vertices':len(ids),'round_sections':len(rings),'contact_faces_before':len(before),
                      'contacts_after':after,'maximum_local_x_shift_m':max(shifts),
                      'capsule_and_other_vertices_exact':True}
    if not np.array_equal(np.array([v.co[:] for v in gear['Goggles'].data.vertices]),original['Goggles']):
        raise RuntimeError('The v2 goggles changed.')
    if any([tuple(p.vertices) for p in obj.data.polygons]!=topology[name] for name,obj in gear.items()):
        raise RuntimeError('The gear topology changed.')
    for obj in tuple(bpy.data.objects):
        if obj not in gear.values():bpy.data.objects.remove(obj,do_unlink=True)
    bpy.data.orphans_purge(do_local_ids=True,do_linked_ids=False,do_recursive=True)
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(TARGET))
    result={'source':str(SOURCE),'source_sha256':SOURCE_SHA,'fit_face':str(FACE),'fit_face_sha256':FACE_SHA,
            'output':str(TARGET),'output_sha256':digest(TARGET),'boom_only_changes':report,
            'goggles_capsules_materials_uvs_topology_and_slots_unchanged':True,
            'inputs_unchanged':digest(SOURCE)==SOURCE_SHA and digest(FACE)==FACE_SHA}
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'boom-clearance-report.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print('STAGE5_BOOM_V3_SAVED '+json.dumps(result),flush=True)


if __name__=='__main__':run()
