import argparse, bpy, json, math, sys
from pathlib import Path
from mathutils import Vector
parser=argparse.ArgumentParser()
parser.add_argument('source',type=Path)
args=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
root=Path(__file__).resolve().parent
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=str(args.source))
meshes=[o for o in bpy.context.scene.objects if o.type=='MESH']
report=[]
for obj in meshes:
    points=[obj.matrix_world@v.co for v in obj.data.vertices]
    report.append({'name':obj.name,'vertices':len(points),'faces':len(obj.data.polygons),'bounds':[[min(v[i] for v in points) for i in range(3)],[max(v[i] for v in points) for i in range(3)]]})
(root/'raw_goggles_inspection.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report))
for obj in meshes:
    bpy.context.view_layer.objects.active=obj
    obj.select_set(True)
    bpy.ops.object.transform_apply(location=False,rotation=True,scale=True)
    obj.select_set(False)
# Product-only inspection renders preserve the exported geometry.
points=[obj.matrix_world@v.co for obj in meshes for v in obj.data.vertices]
lo=Vector([min(p[i] for p in points) for i in range(3)])
hi=Vector([max(p[i] for p in points) for i in range(3)])
center=(lo+hi)/2
size=max(hi-lo)
scene=bpy.context.scene
scene.render.engine='CYCLES'
scene.cycles.samples=8
scene.cycles.use_denoising=True
scene.render.resolution_x=640
scene.render.resolution_y=540
scene.render.resolution_percentage=100
scene.world=bpy.data.worlds.new('Goggles inspection world')
scene.world.color=(.12,.12,.12)
for name,offset,energy in [('Key',(-1,-2,2),300),('Fill',(2,-1,1),180),('Rim',(0,2,2),220)]:
    data=bpy.data.lights.new(name,'AREA')
    data.energy=energy*size*size
    data.size=size
    obj=bpy.data.objects.new(name,data)
    scene.collection.objects.link(obj)
    obj.location=center+Vector(offset)*size
    obj.rotation_euler=(center-obj.location).to_track_quat('-Z','Y').to_euler()
data=bpy.data.cameras.new('Inspection camera')
cam=bpy.data.objects.new('Inspection camera',data)
scene.collection.objects.link(cam)
scene.camera=cam
data.type='ORTHO'
data.ortho_scale=size*1.20
for label,yaw in [('front',0),('quarter',33),('side',90)]:
    a=math.radians(yaw)
    cam.location=center+Vector((math.sin(a)*3,-math.cos(a)*3,.35))*size
    cam.rotation_euler=(center-cam.location).to_track_quat('-Z','Y').to_euler()
    scene.render.filepath=str(root/f'raw-goggles-{label}.png')
    bpy.ops.render.render(write_still=True)
