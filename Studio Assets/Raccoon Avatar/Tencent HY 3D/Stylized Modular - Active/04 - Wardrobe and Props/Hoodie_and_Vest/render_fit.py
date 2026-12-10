import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

root = Path(__file__).resolve().parent
source = Path(sys.argv[sys.argv.index("--") + 1]) if "--" in sys.argv else root / "hoodie-vest-fit-candidate.blend"
bpy.ops.wm.open_mainfile(filepath=str(source))
scene = bpy.context.scene
scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.studio_light = "paint.sl"
scene.display.shading.color_type = "MATERIAL"
scene.display.shading.show_shadows = True
scene.display.shading.show_cavity = True
scene.display.shading.cavity_type = "BOTH"
scene.display.shading.background_type = "WORLD"
scene.world = scene.world or bpy.data.worlds.new("Review world")
scene.world.color = (.12, .12, .12)
scene.render.resolution_x = 720
scene.render.resolution_y = 800
scene.render.resolution_percentage = 100
camera_data = bpy.data.cameras.new("Fit review")
camera_data.type = "ORTHO"
camera_data.ortho_scale = 1.22
camera = bpy.data.objects.new("Fit review", camera_data)
scene.collection.objects.link(camera)
scene.camera = camera
target = Vector((0, -.01, .57))
for label, angle in (("front", 0), ("side", 90), ("three-quarter", 35), ("back", 180)):
    yaw = math.radians(angle)
    camera.location = target + Vector((3 * math.sin(yaw), -3 * math.cos(yaw), .08))
    camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = str(root / f"{source.stem}-{label}.png")
    bpy.ops.render.render(write_still=True)
