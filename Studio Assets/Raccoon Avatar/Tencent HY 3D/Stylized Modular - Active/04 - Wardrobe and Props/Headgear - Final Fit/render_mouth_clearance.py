import bpy
import math
from pathlib import Path
from mathutils import Vector

OUT=Path(__file__).resolve().parent
bpy.ops.wm.open_mainfile(filepath=str(OUT/'Headgear - Paired Mouth Clearance.blend'))
scene=bpy.context.scene
scene.render.engine='CYCLES'
scene.cycles.samples=6
scene.cycles.use_denoising=True
scene.render.resolution_x=600
scene.render.resolution_y=600
scene.render.resolution_percentage=100
scene.world=bpy.data.worlds.new('Mouth clearance review gray')
scene.world.use_nodes=True
scene.world.node_tree.nodes['Background'].inputs['Color'].default_value=(.04,.05,.06,1)
scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value=.4
def aim(obj,target):obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()
for name,pos,power in [('Key',(-.8,-1,1.6),25),('Fill',(.7,-.7,1.2),12),('Rim',(.3,.6,1.5),20)]:
    data=bpy.data.lights.new(name,'AREA');data.energy=power;data.size=.7
    obj=bpy.data.objects.new(name,data);scene.collection.objects.link(obj);obj.location=pos;aim(obj,(0,0,.94))
cam=bpy.data.objects.new('Mouth clearance camera',bpy.data.cameras.new('Mouth clearance camera'))
scene.collection.objects.link(cam);scene.camera=cam;cam.data.type='ORTHO';cam.data.ortho_scale=.68
cam.location=(0,-2,1.02);aim(cam,(0,-.025,.94))
headsets=[bpy.data.objects[n] for n in ('Headset_Teal','Headset_B')]
for visible in headsets:
    for obj in headsets:obj.hide_render=obj!=visible;obj.hide_set(obj!=visible)
    scene.render.filepath=str(OUT/f'{visible.name}-mouth-clearance-front.png')
    bpy.ops.render.render(write_still=True)
