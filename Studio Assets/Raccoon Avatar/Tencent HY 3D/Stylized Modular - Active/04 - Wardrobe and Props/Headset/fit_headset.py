import bpy
import json
import math
import os
from pathlib import Path
from mathutils import Vector, Matrix

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent

def import_mesh(path, name):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=str(path))
    objects = [o for o in bpy.data.objects if o not in before and o.type == 'MESH']
    assert len(objects) == 1
    obj = objects[0]
    obj.name = name
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    return obj

def material(name, color, metallic=0, roughness=.65):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (*color, 1)
    shader.inputs['Metallic'].default_value = metallic
    shader.inputs['Roughness'].default_value = roughness
    return mat

def aim(obj, target):
    obj.rotation_euler = (Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()

bpy.ops.wm.read_factory_settings(use_empty=True)
body = import_mesh(ROOT/'02 - Tencent Source/raccoon-slim-retopo-quads.fbx','Body fit reference')
body.data.materials.append(material('Body fit gray',(.23,.23,.23)))
primary = os.environ.get('HEADSET_VARIANT', 'b') == 'teal'
source = 'raccoon-wardrobe-headset-multiview.fbx' if primary else 'tencent-headset-b.fbx'
prefix = 'headset-teal' if primary else 'headset-b'
headset = import_mesh(ROOT/'02 - Tencent Source'/source, prefix + ' - rigid swap candidate')
for v in headset.data.vertices:
    if primary:
        v.co.x = (v.co.x - .01375) * .5
        v.co.y = v.co.y * .48 + .035
        v.co.z = v.co.z * .38 + .79
        v.co.y -= .13 * min(1.0, max(0.0, (-v.co.y-.06)/.10))
    else:
        v.co.x = (v.co.x + .0077) * .64
        v.co.y = v.co.y * .43 + .06
        v.co.z = v.co.z * .43 + .725
        v.co.z -= .105 * min(1.0, max(0.0, (-v.co.y-.065)/.13))
headset.data.update()
accent = (.023,.11,.09) if primary else (.105,.025,.033)
materials = [material(prefix+' graphite',(.032,.035,.039),.2,.45),material(prefix+' accents',accent,.08,.48),material(prefix+' cushion',(.015,.015,.018),0,.9)]
for mat in materials:
    headset.data.materials.append(mat)
for p in headset.data.polygons:
    center = p.center
    if primary:
        p.material_index = 1 if abs(center.x) > .202 else (2 if .15 < abs(center.x) < .19 and center.z < .97 else 0)
    else:
        p.material_index = 1 if center.z > 1.035 else (2 if .14 < abs(center.x) < .177 else 0)
    p.use_smooth = True
anchor = bpy.data.objects.new('HeadGearAnchor',None)
bpy.context.scene.collection.objects.link(anchor)
anchor.location=(0,.01,.9)
bpy.context.view_layer.update()
world=headset.matrix_world.copy()
headset.parent=anchor
headset.matrix_world=world
scene=bpy.context.scene
scene.render.engine='CYCLES'
scene.cycles.samples=12
scene.cycles.use_denoising=True
scene.render.resolution_x=640
scene.render.resolution_y=640
scene.render.resolution_percentage=100
scene.world=bpy.data.worlds.new('Studio gray')
scene.world.use_nodes=True
scene.world.node_tree.nodes['Background'].inputs['Color'].default_value=(.075,.085,.095,1)
scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value=.6
for name,pos,power,size in [('Key',(-.6,-.8,1.5),100,.8),('Fill',(.7,-.5,1.1),55,.7),('Rim',(.2,.7,1.5),100,.6)]:
    light=bpy.data.lights.new(name,'AREA')
    light.energy=power
    light.size=size
    obj=bpy.data.objects.new(name,light)
    scene.collection.objects.link(obj)
    obj.location=pos
    aim(obj,(0,0,.92))
camera=bpy.data.objects.new('Fit camera',bpy.data.cameras.new('Fit camera'))
scene.collection.objects.link(camera)
scene.camera=camera
camera.data.type='ORTHO'
camera.data.ortho_scale=.64
for label,yaw in [('front',0),('three-quarter',38),('profile',90)]:
    if os.environ.get('HEADSET_FINAL') == '1' and label == 'profile':
        continue
    a=math.radians(yaw)
    camera.location=(2*math.sin(a),-2*math.cos(a),1.01)
    aim(camera,(0,-.015,.92))
    scene.render.filepath=str(OUT/f'{prefix}-fit-{label}.png')
    bpy.ops.render.render(write_still=True)
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/f'{prefix}-fit-candidate.blend'))
bpy.ops.object.select_all(action='DESELECT')
headset.select_set(True)
anchor.select_set(True)
bpy.ops.export_scene.gltf(filepath=str(OUT/f'{prefix}-rigid.glb'),use_selection=True,export_yup=True)
report={'source':source,'head_anchor':[0,.01,.9],'fit_transform':{'scale':[.5,.48,.38],'translation':[-.01375*.5,.035,.79],'microphone_forward':.13} if primary else {'scale':[.64,.43,.43],'translation':[.0077*.64,.06,.725],'microphone_drop':.105},'status':'candidate awaiting visual fit review','vertices':len(headset.data.vertices),'faces':len(headset.data.polygons)}
(OUT/f'{prefix}-fit.json').write_text(json.dumps(report,indent=2)+'\n')
