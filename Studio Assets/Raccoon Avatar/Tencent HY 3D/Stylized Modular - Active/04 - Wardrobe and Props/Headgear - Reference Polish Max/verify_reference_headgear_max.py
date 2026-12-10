import bpy
import json
import math
import os
import hashlib
from pathlib import Path
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

OUT=Path(__file__).resolve().parent
ACTIVE=OUT.parents[1]
SOURCE=OUT/'Headgear - Reference Polish.blend'
BODY=ACTIVE/'03 - Character and Rig/Private Preview v2/Raccoon - Base Rig.blend'
bpy.ops.wm.open_mainfile(filepath=str(SOURCE))
with bpy.data.libraries.load(str(BODY),link=False) as (s,t):t.objects=s.objects
for obj in t.objects:
    if obj:bpy.context.scene.collection.objects.link(obj)
bpy.context.view_layer.update()
body=bpy.data.objects['RaccoonBody']
rig=bpy.data.objects['RaccoonRig']
for obj in t.objects:
    if obj and obj.type=='MESH' and obj.data.shape_keys:
        for key in obj.data.shape_keys.key_blocks:key.value=0
for bone in rig.pose.bones:
    bone.rotation_mode='XYZ';bone.rotation_euler=(0,0,0)
bpy.context.view_layer.update()
gear=[bpy.data.objects[n] for n in ('Goggles','Headset_Teal','Headset_B')]
def tree(obj):
    return BVHTree.FromPolygons([obj.matrix_world@v.co for v in obj.data.vertices],[tuple(p.vertices) for p in obj.data.polygons])
def pair(a,b):return len(tree(a).overlap(tree(b)))
report={'body_sha256':hashlib.sha256(BODY.read_bytes()).hexdigest(),'body_reference':str(BODY),'identity_transforms':{o.name:o.matrix_world==Matrix.Identity(4) for o in gear},'body_intersections':{o.name:pair(o,body) for o in gear},'gear_intersections':{o.name:pair(gear[0],o) for o in gear[1:]},'front_lip_corridor_vertices':{o.name:sum(abs(v.co.x)<.06 and v.co.y<-.20 and .755<v.co.z<.84 for v in o.data.vertices) for o in gear[1:]}}
contacts=tree(gear[0]).overlap(tree(body))
report['goggle_contact_details']=[{'material':gear[0].data.materials[gear[0].data.polygons[i].material_index].name,'center':list(gear[0].data.polygons[i].center)} for i in sorted({i for i,j in contacts})]
nose=bpy.data.objects['Nose']
nose_front=min((nose.matrix_world@v.co).y for v in nose.data.vertices)
report['nose_front_y_m']=nose_front
report['mic_capsules']={}
for obj in gear[1:]:
    vertices=[v.co for v in obj.data.vertices if .09<abs(v.co.x)<.12 and v.co.y<-.205 and .79<v.co.z<.825]
    report['mic_capsules'][obj.name]={'front_y_m':min(v.y for v in vertices),'behind_nose_m':min(v.y for v in vertices)-nose_front,'central_lips_clear':report['front_lip_corridor_vertices'][obj.name]==0}
head=rig.pose.bones['Head']
pivot=head.head.copy()
report['rigid_head_test']={}
for obj in gear:
    points=[obj.matrix_world@v.co for v in obj.data.vertices[0:100]]
    old=obj.matrix_world.copy()
    obj.parent=rig;obj.parent_type='BONE';obj.parent_bone='Head';obj.matrix_world=old
    bpy.context.view_layer.update()
    rest=[obj.matrix_world@v.co for v in obj.data.vertices[0:100]]
    head.rotation_euler=(math.radians(10),0,math.radians(35))
    bpy.context.view_layer.update()
    turned=[obj.matrix_world@v.co for v in obj.data.vertices[0:100]]
    error=max(abs((rest[i]-rest[0]).length-(turned[i]-turned[0]).length) for i in range(1,len(rest)))
    report['rigid_head_test'][obj.name]=error
    assert error<1e-6,error
    head.rotation_euler=(0,0,0)
    bpy.context.view_layer.update()
assert all(report['identity_transforms'].values())
assert all(value==0 for value in report['front_lip_corridor_vertices'].values())
(OUT/'fit-verification.json').write_text(json.dumps(report,indent=2)+'\n')
if os.environ.get('HEADGEAR_NUMERIC_ONLY')=='1':
    print('NUMERIC_REFERENCE_CHECK',json.dumps(report['body_intersections']))
    raise SystemExit(0)
scene=bpy.context.scene
scene.render.engine='CYCLES';scene.cycles.samples=12;scene.cycles.use_denoising=True
scene.render.resolution_x=680;scene.render.resolution_y=680;scene.render.resolution_percentage=100
scene.world=bpy.data.worlds.new('Neutral audit studio')
scene.world.use_nodes=True
scene.world.node_tree.nodes['Background'].inputs['Color'].default_value=(.035,.045,.05,1)
scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value=.45
def aim(obj,target):obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()
for name,pos,power,size in [('Key',(-.8,-1,1.6),35,.5),('Fill',(.7,-.7,1.2),18,.6),('Rim',(.3,.6,1.5),25,.5)]:
    data=bpy.data.lights.new(name,'AREA');data.energy=power;data.size=size
    obj=bpy.data.objects.new(name,data);scene.collection.objects.link(obj);obj.location=pos;aim(obj,(0,0,.94))
cam=bpy.data.objects.new('Reference polish camera',bpy.data.cameras.new('Reference polish camera'))
scene.collection.objects.link(cam);scene.camera=cam;cam.data.type='ORTHO';cam.data.ortho_scale=.61
for variant in gear[1:]:
    for obj in gear[1:]:obj.hide_render=obj!=variant;obj.hide_set(obj!=variant)
    for label,yaw in [('front',0),('three-quarter',-33),('profile',-90)]:
        a=math.radians(yaw);cam.location=(2*math.sin(a),-2*math.cos(a),1.01);aim(cam,(0,-.025,.95))
        scene.render.filepath=str(OUT/f'{variant.name}-{label}.png')
        bpy.ops.render.render(write_still=True)
print('REFERENCE_POLISH_CHECKED',json.dumps(report))

