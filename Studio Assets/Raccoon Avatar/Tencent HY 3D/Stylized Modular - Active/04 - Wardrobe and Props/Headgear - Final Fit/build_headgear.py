import bpy
import bmesh
import json
import math
from pathlib import Path
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

OUT=Path(__file__).resolve().parent
ACTIVE=OUT.parents[1]
WARDROBE=OUT.parent

def material(name, hex_value, metallic=0, roughness=.5):
    srgb=[int(hex_value[i:i+2],16)/255 for i in (0,2,4)]
    linear=[c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4 for c in srgb]
    result=bpy.data.materials.new(name)
    result.diffuse_color=(*linear,1)
    result.use_nodes=True
    bs=result.node_tree.nodes.get('Principled BSDF')
    bs.inputs['Base Color'].default_value=(*linear,1)
    bs.inputs['Metallic'].default_value=metallic
    bs.inputs['Roughness'].default_value=roughness
    return result

def append_fitted(path, needle, name):
    with bpy.data.libraries.load(str(path),link=False) as (source,target):
        target.objects=source.objects
    loaded=[o for o in target.objects if o]
    meshes=[o for o in loaded if o.type=='MESH' and needle in o.name]
    assert len(meshes)==1,(path,[o.name for o in meshes])
    chosen=meshes[0]
    for obj in loaded:
        bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.update()
    world=chosen.matrix_world.copy()
    chosen.data=chosen.data.copy()
    chosen.data.transform(world)
    chosen.parent=None
    chosen.matrix_world=Matrix.Identity(4)
    chosen.name=name
    for obj in loaded:
        if obj != chosen:
            bpy.data.objects.remove(obj,do_unlink=True)
    return chosen

def bvh(obj):
    return BVHTree.FromPolygons([v.co for v in obj.data.vertices],[tuple(p.vertices) for p in obj.data.polygons])

def intersections(a,b):
    pairs=bvh(a).overlap(bvh(b))
    points=[a.data.polygons[i].center for i,j in pairs]
    material_counts={}
    for face in {i for i,j in pairs}:
        material=a.data.materials[a.data.polygons[face].material_index].name
        material_counts[material]=material_counts.get(material,0)+1
    return {'triangle_pairs':len(pairs),'intersecting_faces_by_material':material_counts,'bounds':[[min(p[k] for p in points) for k in range(3)],[max(p[k] for p in points) for k in range(3)]] if points else None}

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=str(ACTIVE/'02 - Tencent Source/raccoon-slim-uv.fbx'))
body=next(o for o in bpy.context.scene.objects if o.type=='MESH')
bpy.context.view_layer.objects.active=body
bpy.ops.object.transform_apply(location=True,rotation=True,scale=True)
body.name='REFERENCE_Slim_UV_Body'
body.data.materials.clear()
body.data.materials.append(material('Reference gray','777D85'))
goggles=append_fitted(WARDROBE/'Goggles/Goggles - Fitted Candidate.blend','Goggles - Tencent','Goggles')
teal=append_fitted(WARDROBE/'Headset/headset-teal-fit-candidate.blend','headset-teal -','Headset_Teal')
alternate=append_fitted(WARDROBE/'Headset/headset-b-fit-candidate.blend','headset-b -','Headset_B')
housing=material('Graphite polymer','242B2A',.2,.4)
lens=material('Portrait lens green 70AC7D','70AC7D',.18,.14)
bs=lens.node_tree.nodes.get('Principled BSDF')
bs.inputs['Coat Weight'].default_value=.6
bs.inputs['Coat Roughness'].default_value=.12
goggle_indices=[p.material_index for p in goggles.data.polygons]
goggles.data.materials.clear()
goggles.data.materials.append(housing)
goggles.data.materials.append(lens)
for face,index in zip(goggles.data.polygons,goggle_indices):face.material_index=index
shell=material('Portrait headset teal 357864','357864',.12,.35)
cushion=material('Soft dark cushion','111719',0,.85)
burgundy=material('Burgundy accent','54232D',.08,.5)
for obj,accent in [(teal,shell),(alternate,burgundy)]:
    indices=[p.material_index for p in obj.data.polygons]
    obj.data.materials.clear()
    for mat in (housing,accent,cushion):obj.data.materials.append(mat)
    for face,index in zip(obj.data.polygons,indices):
        face.material_index=index
        face.use_smooth=True
for obj in (goggles,teal,alternate):
    obj.data.update()
    assert obj.matrix_world==Matrix.Identity(4)
report={'body_reference':'raccoon-slim-uv.fbx','identity_transforms':[o.name for o in (goggles,teal,alternate)],'initial_pair_collisions':{'teal':intersections(goggles,teal),'alternate':intersections(goggles,alternate)},'initial_body_collisions':{o.name:intersections(o,body) for o in (goggles,teal,alternate)}}
report['contact_cleanup']={}
for obj in (goggles,teal,alternate):
    initial=[v.co.copy() for v in obj.data.vertices]
    for vertex in obj.data.vertices:
        if obj==goggles:
            vertex.co.x*=1.05
            vertex.co.y=(vertex.co.y+.025)*1.05-.025
            vertex.co.z+=.005
        else:
            width=.02
            vertex.co.x+=math.copysign(width*min(abs(vertex.co.x)/.13,1.0),vertex.co.x)
            if vertex.co.y > .07:
                vertex.co.y+=.02*min((vertex.co.y-.07)/.07,1)
            if vertex.co.y<-.09:
                vertex.co.y-=(.12 if obj==alternate else .035)*min((-vertex.co.y-.09)/.10,1)
    obj.data.update()
    distances=[(v.co-start).length for v,start in zip(obj.data.vertices,initial)]
    report['contact_cleanup'][obj.name]={'max_displacement_m':max(distances)}
report['final_body_collisions']={o.name:intersections(o,body) for o in (goggles,teal,alternate)}
clearance=body.copy()
clearance.data=body.data.copy()
clearance.name='Temporary head clearance operand'
bpy.context.scene.collection.objects.link(clearance)
bm=bmesh.new();bm.from_mesh(clearance.data)
bmesh.ops.remove_doubles(bm,verts=list(bm.verts),dist=.00001)
remaining=set(bm.verts);components=[]
while remaining:
    seed=remaining.pop();part={seed};queue=[seed]
    while queue:
        vertex=queue.pop()
        for edge in vertex.link_edges:
            neighbor=edge.other_vert(vertex)
            if neighbor in remaining:
                remaining.remove(neighbor);part.add(neighbor);queue.append(neighbor)
    components.append(part)
largest=max(components,key=len)
bmesh.ops.delete(bm,geom=[v for v in bm.verts if v not in largest],context='VERTS')
bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
bm.to_mesh(clearance.data);bm.free();clearance.data.update()
for vertex in clearance.data.vertices:vertex.co+=vertex.normal*.008
clearance.data.update()
for obj in (goggles,teal,alternate):
    bpy.context.view_layer.objects.active=obj
    boolean=obj.modifiers.new('Inner head contact clearance','BOOLEAN')
    boolean.operation='DIFFERENCE';boolean.solver='EXACT';boolean.object=clearance
    bpy.ops.object.modifier_apply(modifier=boolean.name)
bpy.data.objects.remove(clearance,do_unlink=True)
body_tree=bvh(body)
report['hidden_contact_face_trim']={}
for obj in (goggles,teal,alternate):
    indices={i for i,j in bvh(obj).overlap(body_tree)}
    assert all(obj.data.polygons[i].material_index!=1 for i in indices) if obj==goggles else True
    bm=bmesh.new();bm.from_mesh(obj.data);bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm,geom=[bm.faces[i] for i in indices],context='FACES_ONLY')
    bm.to_mesh(obj.data);bm.free();obj.data.update()
    report['hidden_contact_face_trim'][obj.name]=len(indices)
report['final_body_collisions']={o.name:intersections(o,body) for o in (goggles,teal,alternate)}
report['final_pair_collisions']={'teal':intersections(goggles,teal),'alternate':intersections(goggles,alternate)}
(OUT/'headgear-fit-report.json').write_text(json.dumps(report,indent=2)+'\n')
alternate.hide_render=True
alternate.hide_set(True)
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'Headgear - Paired Final Fit.blend'))
print('PAIR_INSPECTION',json.dumps(report))
