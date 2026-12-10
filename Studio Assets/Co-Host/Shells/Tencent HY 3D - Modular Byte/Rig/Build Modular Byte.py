"""Build a separate modular Byte rig from the editable V2 Blender file."""

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

out = Path(sys.argv[sys.argv.index("--") + 1])
scene = bpy.context.scene
rig = bpy.data.objects["BYTE • pose controls"]
scene.render.use_compositing = False
for obj in list(scene.objects):
    if obj.name.startswith("SCREEN • "):
        bpy.data.objects.remove(obj, do_unlink=True)

def collection(name):
    result = bpy.data.collections.new(name)
    scene.collection.children.link(result)
    return result

faces = collection("Byte • Pixel Faces")
halos = collection("Byte • Halo")
wearables = collection("Byte • Wearables")
props = collection("Byte • Hand Props")
mounts = collection("Byte • Mounts")

def parent_at_world(obj, parent, bone=None):
    bpy.context.view_layer.update()
    world = obj.matrix_world.copy()
    obj.parent = parent
    if bone:
        obj.parent_type = "BONE"
        obj.parent_bone = bone
    obj.matrix_world = world
    return obj

def mount(name, point, bone):
    obj = bpy.data.objects.new(name, None)
    mounts.objects.link(obj)
    obj.empty_display_size = .15
    obj.location = point
    return parent_at_world(obj, rig, bone)

hat_mount = mount("MOUNT • Top", (0, 0, 1.03), "CABINET")
grip = mount("MOUNT • Gesture Hand", (2.06, -.66, -.38), "GESTURE • WRIST")
mount("MOUNT • Near Hand", (-.69, -.92, -1.17), "NEAR • WRIST")
ring_mount = mount("MOUNT • Halo", (0, .54, -.02), "ROOT")

def move_to(obj, destination, parent, bone=None):
    for source in list(obj.users_collection):
        source.objects.unlink(obj)
    destination.objects.link(obj)
    return parent_at_world(obj, parent, bone)

def material(name, color, emission=0.0, roughness=.37, metal=.0):
    value = bpy.data.materials.new(name)
    value.diffuse_color = (*color, 1)
    value.use_nodes = True
    surface = value.node_tree.nodes.get("Principled BSDF")
    surface.inputs["Base Color"].default_value = (*color, 1)
    surface.inputs["Metallic"].default_value = metal
    surface.inputs["Roughness"].default_value = roughness
    surface.inputs["Emission Color"].default_value = (*color, 1)
    surface.inputs["Emission Strength"].default_value = emission
    return value

def property_info(name, value, maximum, description):
    rig[name] = value
    rig.id_properties_ui(name).update(min=0, max=maximum, description=description)

def show_variant(obj, name, index):
    for field in ("hide_render", "hide_viewport"):
        driver = obj.driver_add(field).driver
        choice = driver.variables.new()
        choice.name = "variant"
        choice.type = "SINGLE_PROP"
        choice.targets[0].id = rig
        choice.targets[0].data_path = f'["{name}"]'
        driver.expression = f"variant != {index}"

# One mesh per face keeps each expression editable and independently visible.
face_rows = {
    "Smug": [
        ".................", "..#####...#####..", "...###.....###...",
        "....#.......#....", ".................", "..........##.....",
        "......####.......",
    ],
    "Angry": [
        ".##...........##.", "...##.......##...", ".....##...##.....",
        "....###...###....", ".................", "......#####......",
        ".....#.....#.....",
    ],
    "Sleeping": [
        "..............##.", "...............#.", "..............##.",
        "..##......##.....", "....##..##.......", "........#........",
        ".......###.......", "........#........",
    ],
    "Loading": [
        ".......###.......", "......#...#......", ".....#...........",
        ".....#.....#.....", "......#...#......", ".......###.......",
        ".................", "...###########...", "...#####.....#...",
        "...###########...",
    ],
    "Skull": [
        "......#####......", ".....#######.....", "....#########....",
        "....##..#..##....", "....##..#..##....", ".....###.###.....",
        "......#####......", "......#.#.#......",
    ],
    "Heart Eyes": [
        "..##.##...##.##..", ".#######.#######.", ".#######.#######.",
        "..#####...#####..", "...###.....###...", "....#.......#....",
        ".................", "......#####......", ".......###.......",
    ],
    "Speaking": [
        ".................", "..#####...#####..", "...###.....###...",
        "....#.......#....", ".................", "......#####......",
        ".....#.....#.....", "......#####......",
    ],
}
palette = {
    "Smug": (1.0, .48, .10), "Angry": (1.0, .14, .07),
    "Sleeping": (.15, .82, 1.0), "Loading": (.18, .72, 1.0),
    "Skull": (.30, .90, 1.0), "Heart Eyes": (1.0, .16, .32),
    "Speaking": (1.0, .48, .10),
}
property_info("Face", 1, len(face_rows), "1 Smug, 2 Angry, 3 Sleeping, 4 Loading, 5 Skull, 6 Heart Eyes, 7 Speaking")
for index, (name, rows) in enumerate(face_rows.items(), 1):
    vertices = []
    polygons = []
    step = .072
    half = .031
    for row, cells in enumerate(rows):
        z = .06 + ((len(rows) - 1) / 2 - row) * step
        for col, cell in enumerate(cells):
            if cell != "#":
                continue
            x = .055 + (col - (len(cells) - 1) / 2) * step
            start = len(vertices)
            vertices.extend([(x-half, -.848, z-half), (x+half, -.848, z-half),
                             (x+half, -.848, z+half), (x-half, -.848, z+half)])
            polygons.append((start, start+1, start+2, start+3))
    mesh = bpy.data.meshes.new("Face Pixels • " + name)
    mesh.from_pydata(vertices, [], polygons)
    mesh.update()
    mesh.materials.append(material("CRT • " + name, palette[name], 2.2))
    obj = bpy.data.objects.new("FACE • " + name, mesh)
    faces.objects.link(obj)
    parent_at_world(obj, rig, "CABINET")
    show_variant(obj, "Face", index)

def tube(name, coordinates, radius, surface, destination, parent, closed=False):
    data = bpy.data.curves.new(name, "CURVE")
    data.dimensions = "3D"
    data.bevel_depth = radius
    data.bevel_resolution = 3
    spline = data.splines.new("POLY")
    spline.points.add(len(coordinates) - 1)
    for point, co in zip(spline.points, coordinates):
        point.co = (*co, 1)
    spline.use_cyclic_u = closed
    obj = bpy.data.objects.new(name, data)
    destination.objects.link(obj)
    data.materials.append(surface)
    return parent_at_world(obj, parent)

property_info("Halo", 1, 3, "0 Off, 1 Amber, 2 Cyan, 3 Red")
for index, (name, color) in enumerate((
    ("Amber", (1.0, .22, .035)), ("Cyan", (.03, .68, 1.0)), ("Red", (1.0, .045, .095)),
), 1):
    dim = material(f"{name} ring", color, .9)
    bright = material(f"{name} tracer", color, 5)
    points = [(1.70 * math.cos(t * math.tau / 96), .54,
               -.02 + 1.70 * math.sin(t * math.tau / 96)) for t in range(96)]
    ring = tube(f"HALO • {name}", points, .015, dim, halos, ring_mount, True)
    show_variant(ring, "Halo", index)
    orbit = bpy.data.objects.new(f"ORBIT • {name}", None)
    mounts.objects.link(orbit)
    orbit.location = (0, .54, -.02)
    parent_at_world(orbit, ring_mount)
    for number, offset in enumerate((0, math.pi), 1):
        arc = [(1.70 * math.cos(offset + t*.018), .51,
                -.02 + 1.70 * math.sin(offset + t*.018)) for t in range(28)]
        tracer = tube(f"TRACER • {name} {number}", arc, .029, bright, halos, orbit)
        show_variant(tracer, "Halo", index)
    orbit.rotation_mode = "XYZ"
    spin = orbit.driver_add("rotation_euler", 1).driver
    spin.expression = "frame / 120 * 6.283185307"

black = material("Soft black padding", (.023, .032, .037), roughness=.68)
steel = material("Anodized gunmetal", (.11, .16, .19), metal=.72)
orange = material("Orange accessory enamel", (.72, .14, .028), metal=.33)
light = material("Accessory indicator", (1.0, .27, .025), emission=2.0)
cream = material("Mug glaze", (.77, .67, .48), roughness=.27)
coffee = material("Coffee", (.11, .045, .021), roughness=.27)

def primitive(name, point, scale, surface, dest, parent, kind="sphere"):
    if kind == "sphere":
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, location=point)
    elif kind == "cylinder":
        bpy.ops.mesh.primitive_cylinder_add(vertices=32, location=point)
    else:
        bpy.ops.mesh.primitive_cube_add(size=2, location=point)
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    obj.data.materials.append(surface)
    for polygon in obj.data.polygons:
        polygon.use_smooth = kind == "sphere"
    return move_to(obj, dest, parent)

property_info("Wearable", 0, 2, "0 None, 1 Headset, 2 Antenna")
crown = [(1.19 * math.cos(t*math.pi/48), .07, .46 + .78*math.sin(t*math.pi/48)) for t in range(49)]
band = tube("WEAR • Headset Band", crown, .055, steel, wearables, hat_mount)
show_variant(band, "Wearable", 1)
for side in (-1, 1):
    for desc, scale, mat, shift in [
        ("Pad", (.13,.27,.31), black, 0), ("Cup", (.13,.24,.265), steel, .12),
        ("Badge", (.035,.11,.15), orange, .23),
    ]:
        piece = primitive(f"WEAR • Headset {desc} {side}", (side*(1.12+shift), .07,.45), scale, mat, wearables, hat_mount)
        show_variant(piece, "Wearable", 1)
for name, center, size, mat, kind in [
    ("Antenna Base", (.48,.26,1.04), (.24,.19,.055), steel, "cylinder"),
    ("Antenna Tip", (.69,.24,1.53), (.065,.065,.065), light, "sphere"),
    ("Antenna Second Tip", (.17,.22,1.43), (.052,.052,.052), light, "sphere"),
]:
    piece = primitive("WEAR • "+name, center, size, mat, wearables, hat_mount, kind)
    show_variant(piece, "Wearable", 2)
for a, b in [((.48,.25,1.07),(.69,.24,1.53)), ((.43,.25,1.07),(.17,.22,1.43))]:
    stalk = tube("WEAR • Antenna Stalk", [a,b], .024, steel, wearables, hat_mount)
    show_variant(stalk, "Wearable", 2)

property_info("Held prop", 0, 2, "0 Empty, 1 Coffee Mug, 2 Remote")
for name, center, size, mat in [
    ("Mug Body", (2.09,-.64,-.15), (.19,.19,.22), cream),
    ("Coffee Surface", (2.09,-.64,.072), (.159,.159,.01), coffee),
]:
    piece = primitive("PROP • "+ name, center, size, mat, props, grip, "cylinder")
    show_variant(piece, "Held prop", 1)
handle = tube("PROP • Mug Handle", [(2.27+.105*math.cos(t*math.tau/32), -.64,
                                      -.13+.12*math.sin(t*math.tau/32)) for t in range(32)],
              .028, cream, props, grip, True)
show_variant(handle, "Held prop", 1)
remote = primitive("PROP • Remote", (2.13,-.63,-.29), (.12,.23,.063), steel, props, grip, "box")
bevel = remote.modifiers.new("Rounded corners", "BEVEL")
bevel.width = .16
bevel.segments = 4
show_variant(remote, "Held prop", 2)
for i in range(3):
    piece = primitive(f"PROP • Remote Button {i+1}", (2.13,-.75+.11*i,-.221), (.039,.039,.014),
                      light if i==0 else black, props, grip, "cylinder")
    show_variant(piece, "Held prop", 2)

# Keep motion independent of the swappable modules.
for frame, amount in ((1, 0), (31, 1), (61, 0), (91, -1), (121, 0)):
    root = rig.pose.bones["ROOT"]
    root.location.y = .12 * amount
    root.keyframe_insert(data_path="location", index=1, frame=frame)
    for name, axis, degrees in (("GESTURE • ELBOW",0,-7),("GESTURE • WRIST",2,8),("NEAR • ELBOW",0,4)):
        bone = rig.pose.bones[name]
        bone.rotation_euler[axis] = math.radians(degrees * amount)
        bone.keyframe_insert(data_path="rotation_euler", index=axis, frame=frame)

scene.frame_start = 1
scene.frame_end = 120
scene.render.fps = 30
scene.frame_set(16)
scene.render.engine = "BLENDER_EEVEE"
scene.eevee.taa_render_samples = 12
scene.render.film_transparent = True
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.render.resolution_x = 512
scene.render.resolution_y = 512
scene.render.resolution_percentage = 100
scene.camera.data.type = "ORTHO"
scene.camera.data.ortho_scale = 5.05
scene.camera.rotation_euler = (Vector((.15, 0, -.03)) - scene.camera.location).to_track_quat("-Z", "Y").to_euler()
bpy.ops.object.select_all(action="DESELECT")
rig.select_set(True)
bpy.context.view_layer.objects.active = rig
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(out / "Byte - Modular Rig.blend"), compress=True)

scene.render.filepath = str(out / "Byte - Smug, Amber.png")
bpy.ops.render.render(write_still=True)
rig["Face"] = 6
rig["Halo"] = 2
rig["Wearable"] = 1
rig["Held prop"] = 1
rig.update_tag()
scene.frame_set(48)
bpy.context.view_layer.update()
scene.render.filepath = str(out / "Byte - Heart Eyes, Cyan.png")
bpy.ops.render.render(write_still=True)
