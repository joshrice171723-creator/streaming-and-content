"""Author a small Byte hover/gesture from Josh's existing Expression Rig."""
from hashlib import sha256
from math import radians
from pathlib import Path
import json
import sys

import bpy
from mathutils import Quaternion, Vector

OUTPUT = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
RENDER_STILLS = "render-stills" in sys.argv[sys.argv.index("--") + 2:]
SOURCE = Path(bpy.data.filepath)
TARGET = OUTPUT / "Byte - Hover and Gesture 01.blend"
if TARGET.exists():
    raise RuntimeError("The target already exists. Do not overwrite a previous proof.")
source_hash = sha256(SOURCE.read_bytes()).hexdigest()
scene = bpy.context.scene
scene.frame_set(1)
rig = scene.objects["CRTRig"]
camera = scene.camera
duration = 145
rest_location = rig.location.copy()
rest_rotation = rig.matrix_basis.to_quaternion()
rig.rotation_mode = "QUATERNION"

axes = camera.matrix_world.to_quaternion()
normal = axes @ Vector((0, 0, 1))
up = axes @ Vector((0, 1, 0))
right = axes @ Vector((1, 0, 0))
arm = rig.pose.bones["CRT_Arm_L"]
fore = rig.pose.bones["CRT_Forearm_L"]
hand = rig.pose.bones["CRT_Hand_L"]
counter = rig.pose.bones["CRT_Arm_R"]
arm_bones = (arm, fore, hand, counter)
for bone in arm_bones:
    bone.rotation_mode = "QUATERNION"
bpy.context.view_layer.update()
neutral_bones = {bone.name: bone.rotation_quaternion.copy() for bone in arm_bones}
axes_local = {
    bone.name: (rig.matrix_world @ bone.matrix).to_quaternion().inverted() @ normal
    for bone in arm_bones
}

def palm():
    return rig.matrix_world @ hand.head

def angle_bone(bone, degrees):
    bone.rotation_quaternion = neutral_bones[bone.name] @ Quaternion(axes_local[bone.name], radians(degrees))

# Choose the mirrored bend that lifts the hand instead of lowering it.
neutral_palm = palm()
shoulder = rig.matrix_world @ arm.head
outward = 1 if (shoulder - rig.matrix_world.translation).dot(right) >= 0 else -1
trials = []
for sign in (-1, 1):
    angle_bone(arm, 37 * sign)
    angle_bone(fore, 23 * sign)
    bpy.context.view_layer.update()
    travel = palm() - neutral_palm
    trials.append((travel.dot(up) + 0.28 * outward * travel.dot(right), sign))
sign = max(trials)[1]
for bone in arm_bones:
    angle_bone(bone, 0)
bpy.context.view_layer.update()

# Original expression and waveform geometry are retained and travel with the CRT.
expressions = ("Idle", "Listening", "Thinking", "Speaking")
layers = {}
for state in expressions:
    layers[state] = [scene.objects[f"{label} - {state}"] for label in ("Face", "Waveform")]
    for obj in layers[state]:
        w = obj.matrix_world.copy()
        obj.parent = rig
        obj.matrix_world = w
        obj.hide_set(False)
helper = scene.objects.get("Icosphere")
if helper and helper.type == "MESH" and not helper.data.materials:
    helper.hide_render = True

# Frame, hover meters, arm fraction, case turn degrees, authored face.
beats = (
    (1, 0.000, 0.00, 0.0, "Idle"),
    (19, 0.009, 0.00, 0.0, "Idle"),
    (33, 0.006, 0.18, -2.5, "Listening"),
    (49, 0.023, 1.00, 3.0, "Speaking"),
    (60, 0.022, 1.00, 3.0, "Speaking"),
    (73, 0.017, 0.86, 1.8, "Listening"),
    (99, 0.004, 0.18, -1.0, "Thinking"),
    (122, 0.007, 0.00, 0.0, "Idle"),
    (145, 0.000, 0.00, 0.0, "Idle"),
)
for frame, hover, gesture, turn, active in beats:
    rig.location = rest_location + Vector((0, 0, hover))
    rig.rotation_quaternion = rest_rotation @ Quaternion((0, 0, 1), radians(turn))
    for prop in ("location", "rotation_quaternion"):
        rig.keyframe_insert(prop, frame=frame, group="Byte hover and case turn")
    for bone, amount in zip(arm_bones, (37, 23, 14, -7)):
        angle_bone(bone, sign * amount * gesture)
        bone.keyframe_insert("rotation_quaternion", frame=frame, group=bone.name)
    for state, objects in layers.items():
        for obj in objects:
            obj.hide_render = obj.hide_viewport = state != active
            obj.keyframe_insert("hide_render", frame=frame)
            obj.keyframe_insert("hide_viewport", frame=frame)
scene.name = "Byte | Authored Hover and Gesture"
scene.frame_start, scene.frame_end = 1, duration
scene.render.fps = 24
scene.timeline_markers.clear()
for frame, message in ((1, "Neutral"), (33, "Listening"), (60, "Lifted gesture"), (145, "Neutral return")):
    scene.timeline_markers.new(message, frame=frame)
scene["Proof status"] = "Authored gestures and display changes. No voice, game feed, or live OBS connection."
scene.frame_set(1)
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=str(TARGET))
assert sha256(SOURCE.read_bytes()).hexdigest() == source_hash

# Reopen from disk before asserting the result.
bpy.ops.wm.open_mainfile(filepath=str(TARGET), use_scripts=False)
scene = bpy.context.scene
rig = scene.objects["CRTRig"]
hand = rig.pose.bones["CRT_Hand_L"]
frames = []
for frame in (1, 60, 145):
    scene.frame_set(frame)
    bpy.context.view_layer.update()
    frames.append({
        "frame": frame,
        "height_m": rig.location.z,
        "hand_world_m": list(palm()),
        "visible_face": [
            state for state in expressions
            if not scene.objects[f"Face - {state}"].hide_render
        ],
    })
a, b, c = frames
assert b["height_m"] - a["height_m"] > 0.019
assert (Vector(b["hand_world_m"]) - Vector(a["hand_world_m"])).length > 0.025
assert (Vector(a["hand_world_m"]) - Vector(c["hand_world_m"])).length < 0.0001
assert [v["visible_face"] for v in frames] == [["Idle"], ["Speaking"], ["Idle"]]
(OUTPUT / "Byte - Verified Keyframes.json").write_text(json.dumps(frames, indent=2) + "\n", encoding="utf-8")
print("BYTE_REOPENED", json.dumps(frames), flush=True)

if RENDER_STILLS:
    # Test output only. These render settings are not written back into the proof.
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 8
    scene.cycles.use_denoising = False
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 1
    scale = max(scene.render.resolution_x, scene.render.resolution_y)
    scene.render.resolution_percentage = min(100, max(1, int(400 * 100 / scale)))
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    for frame, name in ((1, "01 Neutral"), (60, "02 Gesture"), (145, "03 Return")):
        scene.frame_set(frame)
        scene.render.filepath = str(OUTPUT / f"Byte - {name}.png")
        bpy.ops.render.render(write_still=True)

