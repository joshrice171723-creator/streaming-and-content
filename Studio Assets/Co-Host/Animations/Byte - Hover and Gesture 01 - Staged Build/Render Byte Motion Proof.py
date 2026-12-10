"""Render three silent 320 px samples from the saved, unmodified Sprite Camera."""
from math import dist
from pathlib import Path
from hashlib import sha256
import json
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view

source = Path(bpy.data.filepath)
source_hash = sha256(source.read_bytes()).hexdigest()
directory = Path(sys.argv[sys.argv.index("--") + 1])
scene = bpy.context.scene
camera = scene.camera
assert camera and camera.name == "Sprite Camera", "Expected the original preview camera."
rig = scene.objects["CRTRig"]
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 8
scene.cycles.use_denoising = False
scene.cycles.max_bounces = 4
scene.render.threads_mode = "FIXED"
scene.render.threads = 1
scene.render.resolution_percentage = max(1, min(100, int(32000 / max(scene.render.resolution_x, scene.render.resolution_y))))
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.render.film_transparent = True
width = scene.render.resolution_x * scene.render.resolution_percentage / 100
height = scene.render.resolution_y * scene.render.resolution_percentage / 100
shifts = []
for frame, label in ((1, "01 Neutral"), (60, "02 Raised Gesture"), (145, "03 Return")):
    scene.frame_set(frame)
    hand = rig.matrix_world @ rig.pose.bones["CRT_Hand_L"].head
    view = world_to_camera_view(scene, camera, hand)
    assert 0 < view.x < 1 and 0 < view.y < 1, f"Raised gesture is outside the camera at frame {frame}."
    shifts.append({"frame": frame, "wrist_camera_px": [round(view.x * width, 2), round((1 - view.y) * height, 2)]})
    scene.render.filepath = str(directory / f"Byte - {label}.png")
    bpy.ops.render.render(write_still=True)
assert dist(shifts[0]["wrist_camera_px"], shifts[1]["wrist_camera_px"]) >= 8, "Wrist change reads too small in Sprite Camera."
assert sha256(source.read_bytes()).hexdigest() == source_hash
(directory / "Byte - Sprite Camera Check.json").write_text(json.dumps(shifts, indent=2) + "\n", encoding="utf-8")
print("SPRITE_CAMERA_CHECK", json.dumps(shifts), flush=True)

