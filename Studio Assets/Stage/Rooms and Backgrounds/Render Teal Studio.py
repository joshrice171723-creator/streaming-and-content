"""Build independent landscape and portrait plates for the private OBS studio."""
import math
import random
import sys
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector

ROOT = Path(sys.argv[sys.argv.index("--") + 1])
ROOM = ROOT / "Studio Assets" / "Stage" / "Rooms and Backgrounds"
SOURCE = ROOT / "Streaming" / "Raccoon Studio" / "Local 3D Preview" / "dist" / "models"
COMPOSITIONS = (
    ("Landscape", 1920, 1080, (608, 96, 1280, 720)),
    ("Portrait", 1080, 1920, (28, 384, 1024, 576)),
)
DENSITY = 300

def material(name, rgb, roughness, *, metallic=0, glow=0, texture=None):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    surface = nodes.get('Principled BSDF')
    surface.inputs['Base Color'].default_value = (*rgb,1)
    surface.inputs['Roughness'].default_value = roughness
    surface.inputs['Metallic'].default_value = metallic
    surface.inputs['Emission Color'].default_value = (*rgb,1)
    surface.inputs['Emission Strength'].default_value = glow
    if texture:
        scale, strength, distance = texture
        noise = nodes.new('ShaderNodeTexNoise')
        noise.inputs['Scale'].default_value = scale
        noise.inputs['Detail'].default_value = 3
        noise.inputs['Roughness'].default_value = .72
        coordinates = nodes.new('ShaderNodeTexCoord')
        links.new(coordinates.outputs['Object'],noise.inputs['Vector'])
        bump = nodes.new('ShaderNodeBump')
        bump.inputs['Strength'].default_value = strength
        bump.inputs['Distance'].default_value = distance
        links.new(noise.outputs['Fac'],bump.inputs['Height'])
        links.new(bump.outputs['Normal'],surface.inputs['Normal'])
    return mat

def center_box(name, loc, dims, mat, bevel=0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = dims
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    obj.data.materials.append(mat)
    if bevel:
        edge = obj.modifiers.new('Soft machined edges','BEVEL')
        edge.width,edge.segments = bevel,3
        obj.modifiers.new('Face-weighted normals','WEIGHTED_NORMAL')
    return obj

def mesh_object(name, vertices, faces, mat):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices,[],faces)
    mesh.update()
    obj = bpy.data.objects.new(name,mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj

def bar_between(name, start, end, radius, mat):
    start,end = Vector(start),Vector(end)
    delta = end - start
    bpy.ops.mesh.primitive_cylinder_add(vertices=12,radius=radius,depth=delta.length,location=(start+end)/2)
    obj = bpy.context.object
    obj.name = name
    obj.rotation_euler = delta.to_track_quat('Z','Y').to_euler()
    obj.data.materials.append(mat)
    return obj

def area(name, at, target, power, spread, color):
    data = bpy.data.lights.new(name,'AREA')
    data.energy, data.shape, data.size, data.color = power,'DISK',spread,color
    obj = bpy.data.objects.new(name,data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = at
    obj.rotation_euler = (Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()

def point(name, at, power, soft_radius, color):
    data = bpy.data.lights.new(name,'POINT')
    data.energy, data.shadow_soft_size, data.color = power,soft_radius,color
    obj = bpy.data.objects.new(name,data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = at

def foam_slats(label, cx, cz, size, horizontal, foam):
    vertices, faces = [], []
    spacing = size/9
    for k in range(9):
        near = -size/2+k*spacing
        shape = [(near+.006,.93),(near+spacing*.44,.866),
                 (near+spacing*.59,.862),(near+spacing-.006,.93)]
        base = len(vertices)
        for long_end in (-size/2,size/2):
            for cross,y in shape:
                vertices.append((cx+(long_end if horizontal else cross),y,
                                 cz+(cross if horizontal else long_end)))
        # Supply normals on the outward-facing faces and closed ends.
        faces.extend(tuple(base+i for i in idx) for idx in (
            (0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)))
    obj = mesh_object(label,vertices,faces,foam)
    bevel = obj.modifiers.new('Soften foam peaks','BEVEL')
    bevel.width,bevel.segments = .004,2
    obj.modifiers.new('Foam corner normals','WEIGHTED_NORMAL')

def imported_part(file_name, label, matcher, center_x, center_y, base_z, target_height, depth_factor=1):
    existing = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(SOURCE / file_name))
    new_objs = [obj for obj in bpy.data.objects if obj not in existing]
    parts = [obj for obj in new_objs if obj.type == 'MESH' and matcher(obj.name)]
    if not parts:
        raise RuntimeError(f"Missing {label} in {file_name}")
    bpy.context.view_layer.update()
    points = [obj.matrix_world @ Vector(corner) for obj in parts for corner in obj.bound_box]
    lower = Vector(tuple(min(p[i] for p in points) for i in range(3)))
    upper = Vector(tuple(max(p[i] for p in points) for i in range(3)))
    factor = target_height/(upper.z-lower.z)
    center = (lower+upper)/2
    scale = Matrix.Diagonal((factor,factor*depth_factor,factor,1))
    offset = Vector((center_x,center_y,base_z))-(scale@Vector((center.x,center.y,lower.z)))
    transform = Matrix.Translation(offset) @ scale
    for obj in parts:
        original = obj.matrix_world.copy()
        obj.parent = None
        obj.matrix_world = transform @ original
    for obj in new_objs:
        if obj not in parts:
            bpy.data.objects.remove(obj,do_unlink=True)
    return parts

def plant(name, center, scale, foliage, pot_mat, soil, rng):
    x,y,z = center
    bpy.ops.mesh.primitive_cone_add(vertices=28, radius1=.110*scale,radius2=.154*scale,
                                    depth=.224*scale,location=(x,y,z+.112*scale))
    pot = bpy.context.object
    pot.name = name + " - Ceramic pot"
    pot.data.materials.append(pot_mat)
    for poly in pot.data.polygons:
        poly.use_smooth = abs(poly.normal.z) < .5
    bpy.ops.mesh.primitive_cylinder_add(vertices=28,radius=.141*scale,depth=.005*scale,
                                       location=(x,y,z+.225*scale))
    bpy.context.object.name = name + " - Soil"
    bpy.context.object.data.materials.append(soil)
    for leaf in range(9):
        a = 2*math.pi*leaf/9 + rng.uniform(-.23,.23)
        d = Vector((math.cos(a),math.sin(a),0))
        perpendicular = Vector((-d.y,d.x,0))
        roots = Vector((x,y,z+.228*scale))
        stem = roots + d * (rng.uniform(.06,.13)*scale) + Vector((0,0,rng.uniform(.12,.34)*scale))
        bar_between(name+" - Stem",roots,stem,.008*scale,foliage[0])
        tip = stem+d*(rng.uniform(.14,.30)*scale)+Vector((0,0,rng.uniform(.04,.20)*scale))
        waist = stem.lerp(tip,.47)
        fat = rng.uniform(.062,.10)*scale
        ridge = waist+Vector((0,0,.035*scale))
        face = mesh_object(name+" - Leaf",[stem,waist+perpendicular*fat,ridge,
                   waist-perpendicular*fat,tip],[(0,1,2),(0,2,3),(1,4,2),(2,4,3)],
                   foliage[leaf%len(foliage)])
        modifier = face.modifiers.new('Leaf skin','SOLIDIFY')
        modifier.thickness = .003*scale

def scene_for(name, width, height, slot):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.threads_mode = 'FIXED'
    scene.render.threads = 4
    scene.render.resolution_x,scene.render.resolution_y = width,height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.view_settings.view_transform = 'AgX'
    world = bpy.data.worlds.new("Midnight Studio")
    world.use_nodes = True
    world.node_tree.nodes.get('Background').inputs[0].default_value = (.026,.05,.055,1)
    world.node_tree.nodes.get('Background').inputs[1].default_value = .27
    scene.world = world
    z_center = height/DENSITY/2 + .15
    camera = bpy.data.cameras.new(name + " OBS Camera")
    camera.type = 'ORTHO'
    camera.sensor_fit = 'HORIZONTAL'
    camera.ortho_scale = width/DENSITY
    cam = bpy.data.objects.new(camera.name,camera)
    scene.collection.objects.link(cam)
    cam.location = (0,-12,z_center)
    cam.rotation_euler = (math.pi/2,0,0)
    scene.camera = cam

    def from_pixel(px,py,depth):
        return ((px-width/2)/DENSITY,depth,z_center+(height/2-py)/DENSITY)

    is_portrait = name == 'Portrait'
    max_z = height/DENSITY+.4
    backdrop = material('Petrol painted wall',(.011,.042,.050),.72,texture=(23,.13,.023))
    cloth = material('Charcoal foam',(.011,.016,.020),.93,texture=(92,.37,.019))
    cloth2 = material('Carbon foam',(.016,.024,.027),.88,texture=(108,.29,.014))
    frame = material('TV powder coat',(.020,.025,.031),.35,metallic=.63,texture=(116,.1,.009))
    inset = material('TV standby glass',(.003,.011,.013),.88)
    inner = material('Inner soft gasket',(.007,.010,.012),.5)
    amber = material('Amber status',(.87,.19,.017),.33,glow=1.65)
    aqua = material('Cyan practical',(.021,.74,.56),.27,glow=1.18)
    dim_aqua = material('Teal panel diffusion',(.028,.19,.145),.42,glow=.30)
    walnut = material('Dark walnut laminate',(.024,.015,.013),.42,texture=(13,.19,.019))
    smoked = material('Graphite equipment',(.023,.030,.038),.44,metallic=.25,texture=(117,.18,.008))
    pot = material('Slate ceramic',(.038,.055,.056),.31)
    soil = material('Plant soil',(.051,.029,.017),.91,texture=(90,.2,.02))
    leaves = [material('Rubber plant '+str(idx),(0.011+r,.053+g,.031+b),.42)
              for idx,(r,g,b) in enumerate(((.009,.042,.008),(.033,.074,.018),(.008,.058,.017)))]
    center_box('Full-width stage wall',(0,1.16,max_z/2),(max(9,width/DENSITY+1),.31,max_z),backdrop)
    panel = .78 if is_portrait else .68
    for row in range(math.ceil(max_z/panel)):
        for col in range(-math.ceil(width/DENSITY/panel/2),math.ceil(width/DENSITY/panel/2)+1):
            if (col + 3*row)%9==3:
                continue
            x,z = col*panel,(row+.5)*panel
            foam_slats(f'Acoustic tile {row}:{col}',x,z,panel-.052,
                      (row+col)%2==0,cloth if (row+col)%3 else cloth2)

    px,py,w,h = slot
    sx,_,sz = from_pixel(px+w/2,py+h/2,0)
    sw,sh = w/DENSITY,h/DENSITY
    center_box('TV case',(sx,.54,sz),(sw+.183,.26,sh+.184),frame,.063)
    center_box('TV seal',(sx,.396,sz),(sw+.083,.031,sh+.084),inner,.020)
    center_box('OBS feed slot',(sx,.365,sz),(sw,.027,sh),inset)
    center_box('Monitor standby lamp',(sx+sw/2-.076,.373,sz-sh/2-.056),(.025,.027,.010),amber,.004)
    center_box('Monitor bottom accent',(sx-sw/2+.35,.383,sz-sh/2-.066),(.53,.018,.012),dim_aqua,.003)

    desk_z = .655 if is_portrait else .500
    desk = center_box('Front studio desk',(0,-.30,desk_z-.01),(max(5.8,width/DENSITY+1),1.57,.105),walnut,.032)
    desk.rotation_euler.x = math.radians(18)
    center_box('Desk appearance lower edge',(0,-1.05,desk_z-.27),(max(5.8,width/DENSITY+1),.18,.14),smoked,.023)
    center_box('Teal bounce bar',(0,.45,desk_z+.173),(max(4.2,width/DENSITY*.88),.068,.038),aqua,.012)
    chair_top = from_pixel(0,1085 if is_portrait else 358,0)[2]
    chair_x = -.72 if is_portrait else -2.24
    imported_part('studio_env.glb','Chair',lambda x: x.startswith('Env_Chair'),chair_x,.63,
                  desk_z-.40,chair_top-(desk_z-.40),depth_factor=.34)

    # Reusable microphone/boom asset remains separate in the saved scene.
    mic_x = -1.25 if is_portrait else -2.70
    imported_part('studio_mic.glb','Boom microphone',lambda x: x.startswith(('Mic_','Boom_')),
                  mic_x,-.92,desk_z+.05,.65 if is_portrait else .73)

    near_corner = 1.50 if is_portrait else 2.83
    plant('Desk succulent',(near_corner,-.65,desk_z+.079),.66 if is_portrait else .58,leaves,pot,soil,random.Random(11))
    switch_x = .68 if is_portrait else 1.98
    case = center_box('Stream controls',(switch_x,-.48,desk_z+.105),(.68,.36,.12),smoked,.031)
    case.rotation_euler.x = .37
    for i in range(6):
        x = switch_x-.22+.087*i
        knob = center_box(f'Control key {i+1}',(x,-.638,desk_z+.137),(.046,.033,.038),
                          amber if i in (0,4) else dim_aqua,.009)
        knob.rotation_euler.x = .37
    center_box('Sound controller bracket',(switch_x,-.37,desk_z+.113),(.40,.055,.07),frame,.008)
    # Keyboard geometry follows the same slope as the front desk.
    keyboard_x = .01 if is_portrait else .36
    tilt = math.radians(18)
    y_key = -.43
    z_key = desk_z+.011
    slab = center_box('Mechanical keyboard housing',(keyboard_x,y_key,z_key),(.99,.334,.046),smoked,.023)
    slab.rotation_euler.x = tilt
    underglow = center_box('Keyboard amber underglow',(keyboard_x,y_key-.176,z_key-.047),
                          (.916,.030,.019),amber,.009)
    underglow.rotation_euler.x = tilt
    key_mat = material('Keyboard charcoal keys',(.036,.041,.039),.5)
    for row in range(4):
        for column in range(13):
            x = keyboard_x + (column-6)*.069
            y = y_key + (row-1.5)*.067
            z = z_key+.030 + math.tan(tilt)*(y-y_key)
            key = center_box('Keycap', (x,y,z),(.055,.043,.025),
                             amber if column == 0 and row == 3 else key_mat,.005)
            key.rotation_euler.x = tilt
    if not is_portrait:
        center_box('Left studio shelf',(-2.8,.56,2.76),(.78,.52,.059),walnut,.019)
        plant('Shelf rubber plant',(-2.99,.55,2.80),.84,leaves,pot,soil,random.Random(42))
        center_box('Practical table lamp',(-2.57,.51,2.92),(.080,.088,.20),aqua,.031)
    else:
        center_box('Studio header shelf',(0,.50,max_z-.74),(2.95,.55,.057),walnut,.019)
        plant('Shelf rubber plant',(-1.14,.48,max_z-.71),.98,leaves,pot,soil,random.Random(24))
        center_box('Header practical',(1.27,.49,max_z-.59),(.094,.083,.20),aqua,.026)
        center_box('Header acoustic insert',(0,.83,max_z-.51),(1.52,.23,.48),smoked,.027)
        for i in range(15):
            center_box(f'Header studio meter {i+1}',(-.565+i*.081,.70,max_z-.51),
                       (.024,.017,.075+.12*(math.sin(i*.62)**2)),dim_aqua if i<11 else amber,.005)

    area('Front broadbox',(0,-3,z_center+1.22),(0,0,z_center-.27),285,5.7,(.56,.79,1))
    area('Left teal rim',(-2.55,-1.1,z_center+.75),(-2.15,.25,z_center-.48),196,2.2,(.08,1,.76))
    area('Right amber bounce',(2.7,-1,desk_z+1.3),(1.1,.3,desk_z+.21),95,2.1,(1,.33,.095))
    point('Back practical teal A',(-1.61,.35,desk_z+.33),33,.70,(.08,1,.77))
    point('Back practical teal B',(1.76,.35,desk_z+.45),58,.85,(.04,1,.69))
    point('Upper cyan spill',(-.93,.34,max_z-.74),37,.5,(.18,1,.80))
    point('Soft side cyan',(2.22,.42,z_center+.60),28,.72,(.09,.91,.79))

    bpy.context.view_layer.update()
    for x,y in ((px,py),(px+w,py+h)):
        ndc = world_to_camera_view(scene,cam,Vector(from_pixel(x,y,.350)))
        tested = (ndc.x*width,(1-ndc.y)*height)
        if abs(tested[0]-x)>.05 or abs(tested[1]-y)>.05:
            raise RuntimeError(f"TV slot mismatch: expected {(x,y)}, got {tested}")
    bpy.ops.file.pack_all()
    scene.render.filepath = str(ROOM / f"Teal Studio - {name}.png")
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOM / f"Teal Studio - {name}.blend"))
    bpy.ops.render.render(write_still=True)
    print(name,'verified camera slot',slot, flush=True)

for composition in COMPOSITIONS:
    scene_for(*composition)
