import bpy, math, json
from pathlib import Path
from mathutils import Vector
root=Path(__file__).resolve().parent
bpy.ops.wm.open_mainfile(filepath=str(root/'Goggles - Fitted Candidate.blend'))
scene=bpy.context.scene
for o in scene.objects:
 if o.type=='LIGHT':o.data.energy*=.18
scene.cycles.samples=6
scene.render.resolution_x=600
scene.render.resolution_y=600
target=Vector((0,-.015,.952))
for label,yaw in [('front',0),('three-quarter',33)]:
 a=math.radians(yaw)
 cam=scene.camera
 cam.location=target+Vector((math.sin(a)*2,-math.cos(a)*2,.12))
 cam.rotation_euler=(target-cam.location).to_track_quat('-Z','Y').to_euler()
 scene.render.filepath=str(root/f'goggles-fit-{label}.png')
 bpy.ops.render.render(write_still=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(root/'Goggles - Fitted Candidate.glb'))
meshes=[o for o in bpy.context.scene.objects if o.type=='MESH']
assert len(meshes)==1
mesh=meshes[0]
points=[mesh.matrix_world@v.co for v in mesh.data.vertices]
bounds=[[min(p[i] for p in points) for i in range(3)],[max(p[i] for p in points) for i in range(3)]]
assert .94<bounds[0][2]<.95 and 1.08<bounds[1][2]<1.10,bounds
assert mesh.parent and mesh.parent.name=='GogglesAnchor'
assert len(mesh.data.materials)==2
report={'roundtrip_bounds':bounds,'anchor':mesh.parent.name,'materials':[m.name for m in mesh.data.materials],'polygons':len(mesh.data.polygons)}
(root/'goggles-export-verification.json').write_text(json.dumps(report,indent=2))
print('GOGGLES_EXPORT_VERIFIED',json.dumps(report))
