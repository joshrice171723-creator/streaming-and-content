"""Align the Tencent cabinet to the V2 shoulder centers and the CRT display plane."""

import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

source, output, degrees = sys.argv[sys.argv.index("--")+1:]
out = Path(output)
scene = bpy.context.scene
scene.frame_set(1)
rig = bpy.data.objects["BYTE • pose controls"]
previous = set(scene.objects)
bpy.ops.import_scene.gltf(filepath=source)
cabinet = next(o for o in scene.objects if o not in previous and o.type == "MESH")
cabinet.name = "TENCENT • CRT cabinet"
turn = Matrix.Rotation(math.radians(float(degrees)), 4, "Z")
oriented = turn @ cabinet.matrix_world
points = [oriented @ vertex.co for vertex in cabinet.data.vertices]
low = Vector(tuple(min(v[i] for v in points) for i in range(3)))
high = Vector(tuple(max(v[i] for v in points) for i in range(3)))
target_low = Vector((-1.15, -.825, -1.13))
target_high = Vector((1.15, .65, 1.025))
scale = Matrix.Diagonal(Vector((*((target_high[i]-target_low[i]) / (high[i]-low[i]) for i in range(3)), 1)))
cabinet.matrix_world = Matrix.Translation(target_low) @ scale @ Matrix.Translation(-low) @ oriented
bpy.context.view_layer.update()
world = cabinet.matrix_world.copy()
cabinet.parent = rig
cabinet.parent_type = "BONE"
cabinet.parent_bone = "CABINET"
cabinet.matrix_world = world
for obj in list(previous):
    if obj.name.startswith(("Orange rounded CRT", "Back service", "Bezel edge", "Charcoal face",
                            "Machined CRT", "Convex glass", "Inset left vent", "Left vent shadow",
                            "Front control", "Front oxide", "Hover mount")):
        bpy.data.objects.remove(obj, do_unlink=True)
for material in cabinet.data.materials:
    for node in material.node_tree.nodes:
        if node.type == "TEX_IMAGE" and node.image and max(node.image.size)>1024:
            factor = 1024 / max(node.image.size)
            node.image.scale(round(node.image.size[0]*factor),round(node.image.size[1]*factor))
            node.image.pack()
bpy.ops.object.select_all(action="DESELECT")
rig.select_set(True)
bpy.context.view_layer.objects.active = rig
scene.frame_set(1)
bpy.context.view_layer.update()
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(out / "Byte - Tencent Modular.blend"), compress=True)

# Render the neutral variant and one variant with every attachment slot in use.
scene.render.filepath = str(out / "Byte - Tencent Neutral.png")
bpy.ops.render.render(write_still=True)
