"""Render reusable CRT expression sprites from the existing articulated shell."""
import math
import sys
from pathlib import Path
import bpy
from mathutils import Vector

BASE = Path(sys.argv[sys.argv.index("--") + 1])
HOST = BASE / "Studio Assets" / "Co-Host"
RUNTIME = BASE / "Streaming" / "Raccoon Studio" / "Local 3D Preview" / "dist" / "models"
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.import_scene.gltf(filepath=str(RUNTIME / "crt_cohost.glb"))
scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE'
scene.render.threads_mode = 'FIXED'
scene.render.threads = 4
scene.render.film_transparent = True
scene.render.resolution_x = scene.render.resolution_y = 640
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGBA'
scene.view_settings.view_transform = 'AgX'

def track(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat('-Z', 'Y').to_euler()

def area(name, at, target, energy, size, color):
    data = bpy.data.lights.new(name, 'AREA')
    data.energy, data.shape, data.size, data.color = energy, 'DISK', size, color
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = at
    track(obj, target)

def emissive(name, rgb, strength):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    light = nodes.new('ShaderNodeEmission')
    light.inputs[0].default_value = (*rgb, 1)
    light.inputs[1].default_value = strength
    mat.node_tree.links.new(light.outputs[0], out.inputs[0])
    return mat


def paint(name, color, roughness, metal, grain=0):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    graph = material.node_tree
    surface = graph.nodes.get('Principled BSDF')
    surface.inputs['Base Color'].default_value = (*color,1)
    surface.inputs['Roughness'].default_value = roughness
    surface.inputs['Metallic'].default_value = metal
    if grain:
        noise = graph.nodes.new('ShaderNodeTexNoise')
        noise.inputs['Scale'].default_value = 115
        bump = graph.nodes.new('ShaderNodeBump')
        bump.inputs['Strength'].default_value = grain
        bump.inputs['Distance'].default_value = .006
        graph.links.new(noise.outputs['Fac'],bump.inputs['Height'])
        graph.links.new(bump.outputs['Normal'],surface.inputs['Normal'])
    return material

def coat(obj, material):
    obj.data.materials.clear()
    obj.data.materials.append(material)

glass = bpy.data.objects.get("CRT_Screen_Glass")
if glass is None:
    raise RuntimeError("CRT_Screen_Glass is missing")
coat(glass,paint("Smoked CRT glass",(.017,.0058,.003),.47,.02))
coat(bpy.data.objects["CRT_Shell"],paint("Tangerine powder coat",(.38,.085,.021),.32,.22,.14))
coat(bpy.data.objects["CRT_Bezel"],paint("Charcoal CRT bezel",(.022,.019,.018),.43,.25,.10))
vertices = [glass.matrix_world @ Vector(v) for v in glass.bound_box]
face_center = (sum((v.x for v in vertices)) / 8, min(v.y for v in vertices)-.0025,
               sum((v.z for v in vertices)) / 8)
print("Face center:", face_center, flush=True)
cx, cy, cz = face_center
# Camera is slightly off axis to show the curved case.
camera = bpy.data.cameras.new("Sprite Camera")
camera.type = 'ORTHO'
camera.ortho_scale = .83
cam_obj = bpy.data.objects.new(camera.name, camera)
scene.collection.objects.link(cam_obj)
cam_obj.location = (cx+.22, cy-2.45, cz+.12)
track(cam_obj, (cx, cy, cz-.036))
scene.camera = cam_obj
area("Left soft key", (-.58,-.65,.75), (cx,cy,cz), 45, .7, (1,.55,.29))
area("Neutral soft fill", (.6,-.78,.1), (cx,cy,cz), 21, .85, (.55,.8,1))
area("Copper edge", (.42,.45,.43), (cx,cy,cz), 68, .6, (1,.29,.085))
area("Teal separation", (-.43,.16,.25), (cx,cy,cz), 16, .45, (.10,1,.82))
screen_led = emissive("Amber CRT phosphor", (1,.115,.004), 4.25)
halo_led = emissive("Amber waveform", (1,.128,.003), 3.05)
halo_dim = emissive("Amber waveform dim", (1,.15,.008), .7)


def quad(name, rectangles, material):
    points, faces = [], []
    for item in rectangles:
        idx = len(points)
        points.extend(item)
        faces.append((idx,idx+1,idx+2,idx+3))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.data.materials.append(material)
    return obj

def pixel(x, z, w, h, y):
    return [(x-w/2,y,z-h/2),(x+w/2,y,z-h/2),(x+w/2,y,z+h/2),(x-w/2,y,z+h/2)]

# Expressions are reusable scene objects, not painted onto the shell.
faces = {
    "Idle": [
        "####......####", "....##..##....", "", "",
        "########..########",  "#######....#######",  ".#####......#####.",
        "..###........###..", "", "", "..###.", "##....", "",
    ],
    "Listening": [
        ".#####..#####.", "#.....##.....#", "", "",
        "..###........###..", ".#####......#####.", ".##.##......##.##.",
        ".#####......#####.", "..###........###..", "", "", ".###.", "",
    ],
    "Thinking": [
        "####......####", "....##....#...", "", "",
        "########..######...", ".#####.....#####...",
        "..###.......###....", "", "",
        "", "#..#..#", "", "",
    ],
    "Speaking": [
        "..###....###..", ".#..........#.", "", "",
        ".######....######.", "########..########", ".######....######.",
        "..####......####..", "", ".#####.", "##...##", "##...##", ".#####.",
    ],
}
states = tuple(faces)

def make_face(state):
    rectangles = []
    rows = faces[state]
    for row, pattern in enumerate(rows):
        span = .00925
        for i, char in enumerate(pattern):
            if char == '#':
                x = cx + (i - (len(pattern)-1)/2) * span
                z = cz + .011 + ((len(rows)-1)/2-row)*.0089
                rectangles.append(pixel(x,z,.00765,.00765,cy))
    return quad("Face - " + state, rectangles, screen_led)

def make_halo(state):
    bars = []
    for i in range(104):
        a = (2*math.pi*i)/104
        profile = (math.sin(4*a+.3)**4 + .37*math.sin(9*a+.7)**4) / 1.37
        length = .0035 + profile * ({"Speaking":.047,"Thinking":.023,"Listening":.036}.get(state,.013))
        r = .319
        base = Vector((cx + r*math.cos(a),cy+.135,cz-.045+r*math.sin(a)))
        along = Vector((math.cos(a),0,math.sin(a)))*length/2
        across = Vector((-math.sin(a),0,math.cos(a)))*.0019
        bars.append([base-along-across, base+along-across, base+along+across, base-along+across])
    mat = halo_dim if state == "Idle" else halo_led
    return quad("Waveform - " + state, bars, mat)

leds = {state: (make_face(state),make_halo(state)) for state in states}

def show(state):
    for name, objects in leds.items():
        for obj in objects:
            obj.hide_render = name != state
            obj.hide_viewport = name != state

scene.render.image_settings.color_depth = '8'
show('Idle')
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=str(HOST / "Shells" / "Byte - Expression Rig.blend"))
for state in states:
    show(state)
    path = HOST / "Screen Faces" / f"Byte - {state}.png"
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    print("Rendered", state, path, flush=True)

# Standalone upload reference: no room or waveform is baked into the shell.
show("Idle")
leds["Idle"][1].hide_render = True
camera.ortho_scale = .67
scene.render.resolution_x = scene.render.resolution_y = 1024
scene.render.filepath = str(HOST / "Shells" / "Byte - HY 3D Reference.png")
bpy.ops.render.render(write_still=True)
