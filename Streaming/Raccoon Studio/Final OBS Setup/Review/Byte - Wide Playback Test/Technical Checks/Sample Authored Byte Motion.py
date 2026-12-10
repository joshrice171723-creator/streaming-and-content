"""Read the local Byte proof, sample its real animation at 16 fps, and never save the input."""
import json
import sys
from pathlib import Path
from mathutils import Vector

import bpy
from bpy_extras.object_utils import world_to_camera_view

out = Path(sys.argv[sys.argv.index("--") + 1])
scene = bpy.context.scene
camera = scene.camera
assert camera and camera.name == "Sprite Camera"
assert scene.frame_start == 1 and scene.frame_end == 145 and scene.render.fps == 24
rig = scene.objects["CRTRig"]
scene.render.engine = "BLENDER_EEVEE"
scene.render.film_transparent = True
scene.render.threads_mode = "FIXED"
scene.render.threads = 1
scene.render.use_persistent_data = True
width = scene.render.resolution_x
height = scene.render.resolution_y
scene.render.resolution_x = 320
scene.render.resolution_y = round(320 * height / width)
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.render.image_settings.compression = 15
eevee = getattr(scene, "eevee", None)
if eevee and hasattr(eevee, "taa_render_samples"):
    eevee.taa_render_samples = 12

def project(point):
    xyz = world_to_camera_view(scene, camera, point)
    return [round(xyz.x * scene.render.resolution_x, 3), round((1 - xyz.y) * scene.render.resolution_y, 3)]

wrist_projection = []
for index in range(97):
    source = 1 + index * 1.5
    whole = int(source)
    scene.frame_set(whole, subframe=source-whole)
    wrist = rig.matrix_world @ rig.pose.bones["CRT_Hand_L"].head
    position = project(wrist)
    assert 0 < position[0] < scene.render.resolution_x and 0 < position[1] < scene.render.resolution_y
    wrist_projection.append({"index": index, "frame": source, "wrist_camera_px": position})
    scene.render.filepath = str(out / f"frame-{index:03d}.png")
    bpy.ops.render.render(write_still=True)

(out / "Motion Samples.json").write_text(json.dumps({
    "fps": 16, "samples": len(wrist_projection), "camera": camera.name,
    "width": scene.render.resolution_x, "height": scene.render.resolution_y,
    "frames": wrist_projection,
}, indent=2) + "\n", encoding="utf-8")
print("BYTE_SEQUENCE_READY", flush=True)

