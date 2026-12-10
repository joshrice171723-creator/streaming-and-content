import bpy, json, math
from pathlib import Path
from mathutils import Vector, Matrix
root=Path(__file__).resolve().parent
active=root.parents[1]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=str(active/'02 - Tencent Source/raccoon-slim-retopo-quads.fbx'))
body=next(o for o in bpy.context.scene.objects if o.type=='MESH')
body.name='FIT REFERENCE - slim raccoon body'
bpy.context.view_layer.objects.active=body
body.select_set(True)
bpy.ops.object.transform_apply(location=False,rotation=True,scale=True)
body.select_set(False)
before=set(bpy.data.objects)
bpy.ops.import_scene.fbx(filepath=str(active/'02 - Tencent Source/raccoon-wardrobe-goggles-multiview.fbx'))
goggles=[o for o in bpy.data.objects if o not in before and o.type=='MESH']
assert len(goggles)==1
goggles=goggles[0]
goggles.name='Goggles - Tencent four-lens candidate'
bpy.context.view_layer.objects.active=goggles
bpy.ops.object.transform_apply(location=False,rotation=True,scale=True)

def material(name,color,metal=0,rough=.5,emission=0):
    mat=bpy.data.materials.new(name)
    mat.use_nodes=True
    bs=mat.node_tree.nodes.get('Principled BSDF')
    bs.inputs['Base Color'].default_value=(*color,1)
    bs.inputs['Metallic'].default_value=metal
    bs.inputs['Roughness'].default_value=rough
    bs.inputs['Emission Color'].default_value=(*color,1)
    bs.inputs['Emission Strength'].default_value=emission
    return mat
body.data.materials.clear()
body.data.materials.append(material('Fit reference clay',(.22,.24,.27)))
goggles.data.materials.clear()
goggles.data.materials.append(material('Graphite housing',(.025,.034,.032),.55,.35))
goggles.data.materials.append(material('Green lens glass',(.035,.27,.09),.35,.17,.18))
centers=[Vector((x,-.20,.146)) for x in (-.276,-.091,.093,.278)]
counts=[0]*4
for face in goggles.data.polygons:
    c=face.center
    for i,center in enumerate(centers):
        if c.y<-.17 and (c.x-center.x)**2+(c.z-center.z)**2<.057**2:
            face.material_index=1
            counts[i]+=1
            break
    face.use_smooth=True
assert min(counts)>35,counts
scale=.32
shift=Vector((0,-.112,.943))
for vertex in goggles.data.vertices:
    vertex.co=vertex.co*scale+shift
goggles.location=(0,0,0)
anchor=bpy.data.objects.new('GogglesAnchor',None)
bpy.context.scene.collection.objects.link(anchor)
anchor.location=(0,0,.945)
anchor.empty_display_type='ARROWS'
anchor.empty_display_size=.06
bpy.context.view_layer.update()
goggles.parent=anchor
goggles.matrix_parent_inverse=anchor.matrix_world.inverted()
bpy.context.view_layer.update()
# Parenting invariant uses a rigid transform and preserves every pairwise distance.
points=[goggles.matrix_world@(center*scale+shift) for center in centers]
rest=[(points[i]-points[j]).length for i in range(4) for j in range(i)]
anchor.rotation_euler.z=math.radians(40)
bpy.context.view_layer.update()
turned=[goggles.matrix_world@(center*scale+shift) for center in centers]
rotated=[(turned[i]-turned[j]).length for i in range(4) for j in range(i)]
error=max(abs(a-b) for a,b in zip(rest,rotated))
assert error<1e-6,error
anchor.rotation_euler.z=0
bpy.context.view_layer.update()
# Standalone export contains only the removable goggles and its anchor.
bpy.ops.object.select_all(action='DESELECT')
goggles.select_set(True)
anchor.select_set(True)
bpy.ops.export_scene.gltf(filepath=str(root/'Goggles - Fitted Candidate.glb'),export_format='GLB',use_selection=True,export_apply=True)
scene=bpy.context.scene
scene.render.engine='CYCLES'
scene.cycles.samples=8
scene.cycles.use_denoising=True
scene.render.resolution_x=640
scene.render.resolution_y=640
scene.render.resolution_percentage=100
scene.world=bpy.data.worlds.new('Fit world')
scene.world.color=(.12,.12,.12)
target=Vector((0,-.015,.952))
for name,pos,energy in [('Key',(-.5,-.8,1.5),100),('Fill',(.6,-.6,1.1),60),('Rim',(.2,.7,1.4),110)]:
    data=bpy.data.lights.new(name,'AREA')
    data.energy=energy
    data.size=.5
    obj=bpy.data.objects.new(name,data)
    scene.collection.objects.link(obj)
    obj.location=pos
    obj.rotation_euler=(target-obj.location).to_track_quat('-Z','Y').to_euler()
data=bpy.data.cameras.new('Fit camera')
cam=bpy.data.objects.new('Fit camera',data)
scene.collection.objects.link(cam)
scene.camera=cam
data.type='ORTHO'
data.ortho_scale=.49
report={'source':'raccoon-wardrobe-goggles-multiview.fbx','body_reference':'raccoon-slim-retopo-quads.fbx','uniform_scale':scale,'translation':list(shift),'anchor_position':list(anchor.location),'lens_face_counts':counts,'rigid_turn_degrees':40,'maximum_distance_error':error,'lens_world_centers':[list(c*scale+shift) for c in centers],'notes':['Candidate uses flat procedural materials.','Actual body head bone must own GogglesAnchor during integration.','Fit preview includes clay body reference only.']}
(root/'goggles-fit-report.json').write_text(json.dumps(report,indent=2))
bpy.ops.wm.save_as_mainfile(filepath=str(root/'Goggles - Fitted Candidate.blend'))
for label,yaw in [('front',0),('three-quarter',33),('side',75)]:
    a=math.radians(yaw)
    cam.location=target+Vector((math.sin(a)*2,-math.cos(a)*2,.12))
    cam.rotation_euler=(target-cam.location).to_track_quat('-Z','Y').to_euler()
    scene.render.filepath=str(root/f'goggles-fit-{label}.png')
    bpy.ops.render.render(write_still=True)
print('GOGGLES_FIT',json.dumps(report))


