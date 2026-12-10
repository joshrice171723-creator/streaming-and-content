import bpy
import json
import math
import os
from pathlib import Path
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

OUT=Path(__file__).resolve().parent
bpy.ops.wm.open_mainfile(filepath=str(OUT/'Headgear - Paired Final Fit.blend'))
body=bpy.data.objects['REFERENCE_Slim_UV_Body']
gear=[bpy.data.objects[n] for n in ('Goggles','Headset_Teal','Headset_B')]
report=json.loads((OUT/'headgear-fit-report.json').read_text())
body_tree=BVHTree.FromPolygons([v.co for v in body.data.vertices],[tuple(p.vertices) for p in body.data.polygons])
report['contact_materials']={}
for obj in gear:
    tree=BVHTree.FromPolygons([v.co for v in obj.data.vertices],[tuple(p.vertices) for p in obj.data.polygons])
    contacts=tree.overlap(body_tree)
    counts={}
    for index in {i for i,j in contacts}:
        name=obj.data.materials[obj.data.polygons[index].material_index].name
        counts[name]=counts.get(name,0)+1
    report['contact_materials'][obj.name]=counts
for obj in gear:assert max(abs(obj.matrix_world[r][c]-(1 if r==c else 0)) for r in range(4) for c in range(4)) < 1e-7
goggles=gear[0]
bins=[0,0,0,0]
for face in goggles.data.polygons:
    if face.material_index==1:
        bins[sum(face.center.x>cut for cut in (-.065,0,.065))]+=1
assert min(bins)>100,bins
report['four_lens_face_counts']=bins
jaw=[v.co.copy() for v in body.data.vertices if .780<v.co.z<.835 and v.co.y<-.195 and abs(v.co.x)<.075]
assert len(jaw)>10,len(jaw)
pivot=Vector((0,-.135,.835))
report['jaw_clearance']={}
for obj in gear[1:]:
    boom_faces=[p for p in obj.data.polygons if p.center.y<-.12 and p.center.z<.875]
    boom_tree=BVHTree.FromPolygons([v.co for v in obj.data.vertices],[tuple(p.vertices) for p in boom_faces])
    sweeps=[]
    for degree in (0,10,20):
        rot=Matrix.Rotation(math.radians(degree),4,'X')
        points=[pivot+rot.to_3x3()@(point-pivot) for point in jaw]
        distance=min(boom_tree.find_nearest(point)[3] for point in points)
        sweeps.append({'jaw_open_degrees':degree,'sampled_surface_clearance_m':distance})
    report['jaw_clearance'][obj.name]={'jaw_sample_vertices':len(jaw),'sweeps':sweeps,'scope':'Sampled lower muzzle vertices, not a finished jaw rig.'}
head_points=[v.co.copy() for v in body.data.vertices if v.co.z>.78]
pose_pivot=Vector((0,0,.83))
report['rigid_pose_tests']=[]
for degrees in ((0,0,35),(12,-8,-35)):
    rot=Matrix.Rotation(math.radians(degrees[2]),4,'Z') @ Matrix.Rotation(math.radians(degrees[1]),4,'Y') @ Matrix.Rotation(math.radians(degrees[0]),4,'X')
    error=0
    for obj in gear:
        for v in list(obj.data.vertices)[::17]:
            p=pose_pivot+rot.to_3x3()@(v.co-pose_pivot)
            error=max(error,abs((p-(pose_pivot+rot.to_3x3()@(head_points[0]-pose_pivot))).length-(v.co-head_points[0]).length))
    assert error<1e-6,error
    report['rigid_pose_tests'].append({'pitch_roll_yaw_degrees':degrees,'head_relative_distance_error_m':error})
(OUT/'headgear-fit-report.json').write_text(json.dumps(report,indent=2)+'\n')
if os.environ.get('HEADGEAR_SKIP_RENDER')=='1':
    print('HEADGEAR_VERIFIED',json.dumps(report))
    raise SystemExit(0)
scene=bpy.context.scene
scene.render.engine='CYCLES'
scene.cycles.samples=8
scene.cycles.use_denoising=True
scene.render.resolution_x=600
scene.render.resolution_y=600
scene.render.resolution_percentage=100
scene.world=bpy.data.worlds.new('Headgear review gray')
scene.world.use_nodes=True
scene.world.node_tree.nodes['Background'].inputs['Color'].default_value=(.04,.05,.06,1)
scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value=.4
def aim(obj,target):obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()
for name,pos,power in [('Key',(-.8,-1,1.6),25),('Fill',(.7,-.7,1.2),12),('Rim',(.3,.6,1.5),20)]:
    data=bpy.data.lights.new(name,'AREA');data.energy=power;data.size=.7
    obj=bpy.data.objects.new(name,data);scene.collection.objects.link(obj);obj.location=pos;aim(obj,(0,0,.94))
cam=bpy.data.objects.new('Review camera',bpy.data.cameras.new('Review camera'))
scene.collection.objects.link(cam);scene.camera=cam;cam.data.type='ORTHO';cam.data.ortho_scale=.68
for variant in gear[1:]:
    for obj in gear[1:]:obj.hide_render=obj!=variant;obj.hide_set(obj!=variant)
    for label,yaw in [('front',0),('quarter',38)]:
        a=math.radians(yaw);cam.location=(2*math.sin(a),-2*math.cos(a),1.02);aim(cam,(0,-.025,.94))
        scene.render.filepath=str(OUT/f'{variant.name}-{label}.png')
        bpy.ops.render.render(write_still=True)
head_faces=[p for p in body.data.polygons if min(body.data.vertices[i].co.z for i in p.vertices)>.775]
torso_faces=[p for p in body.data.polygons if p not in head_faces]
parts=[]
for name,faces in [('Pose reference head',head_faces),('Pose reference torso',torso_faces)]:
    data=bpy.data.meshes.new(name)
    data.from_pydata([v.co for v in body.data.vertices],[],[tuple(p.vertices) for p in faces])
    obj=bpy.data.objects.new(name,data);scene.collection.objects.link(obj)
    obj.data.materials.append(body.data.materials[0]);parts.append(obj)
body.hide_render=True
for variant,degrees in [(gear[1],35),(gear[2],-35)]:
    for obj in gear[1:]:obj.hide_render=obj!=variant
    delta=Matrix.Translation(pose_pivot) @ Matrix.Rotation(math.radians(degrees),4,'Z') @ Matrix.Rotation(math.radians(10),4,'X') @ Matrix.Translation(-pose_pivot)
    for obj in (parts[0],goggles,variant):obj.matrix_world=delta
    cam.location=(0,-2,1.02);aim(cam,(0,-.025,.94))
    scene.render.filepath=str(OUT/f'{variant.name}-head-turn.png')
    bpy.ops.render.render(write_still=True)
    for obj in (parts[0],goggles,variant):obj.matrix_world=Matrix.Identity(4)
print('HEADGEAR_VERIFIED',json.dumps(report))
