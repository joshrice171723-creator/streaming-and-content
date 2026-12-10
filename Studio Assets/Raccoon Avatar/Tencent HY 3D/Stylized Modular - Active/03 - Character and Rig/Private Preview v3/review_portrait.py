"""Produce matched portrait and motion review views of the assembled avatar."""
import argparse
import math
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Vector

BUILD = Path(__file__).resolve().parent
ACTIVE = BUILD.parents[1]
REVIEW = ACTIVE / "05 - Review Previews" / "Private Preview v3"
sys.path.insert(0, str(BUILD))
sys.path.insert(0, str(ACTIVE / "03 - Character and Rig"))
from assemble_dressed_avatar import frame_for_review
from render_review import setup_scene, view


def select_gear(rig, top, headset, goggles=True):
    rig["Top"] = top
    rig["Headset"] = headset
    rig["Goggles"] = int(goggles)
    rig["Vest"] = int(top == 1)
    rig.update_tag(refresh={"OBJECT"})
    scene = bpy.context.scene
    scene.frame_set(scene.frame_current)
    bpy.context.view_layer.update()
    shown = {
        "Hoodie": top == 1, "Crewneck": top == 2, "Vest": top == 1,
        "Headset_Teal": headset == 1, "Headset_B": headset == 2, "Goggles": goggles,
    }
    mismatch = [name for name, expected in shown.items()
                if bpy.data.objects[name].hide_render == expected]
    if mismatch:
        raise RuntimeError(f"Outfit switches did not update: {mismatch}")
    print("VISIBLE", [name for name, enabled in shown.items() if enabled], flush=True)


def expression(amounts):
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH" or not obj.data.shape_keys:
            continue
        for name in amounts:
            shape = obj.data.shape_keys.key_blocks.get(name)
            if shape:
                shape.value = amounts[name]
    bpy.context.view_layer.update()


def render_set(only):
    bpy.ops.wm.open_mainfile(filepath=str(BUILD / "Raccoon - Dressed Master.blend"))
    rig = bpy.data.objects["RaccoonRig"]
    meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH" and not obj.hide_render]
    scene, camera, target, size = setup_scene(meshes, True)
    scene.cycles.samples = 5
    scene.render.resolution_x = 700
    scene.render.resolution_y = 700
    scene.view_settings.exposure = -.30
    scene.world.node_tree.nodes.get("Background").inputs["Strength"].default_value = .38
    for light in (obj for obj in scene.objects if obj.type == "LIGHT"):
        light.data.energy *= .63

    fixtures = [
        ("portrait-front", 0, 1, 1, True, False, {}),
        ("portrait-quarter", -34, 1, 1, True, False, {}),
        ("portrait-profile", -81, 1, 1, True, False, {}),
        ("portrait-bare-head", -34, 1, 0, False, False, {}),
        ("portrait-blink", -16, 1, 1, True, False, {"Blink_L": 1., "Blink_R": 1.}),
        ("portrait-jaw", -34, 1, 1, True, False, {"JawOpen": .70, "MouthSmile": .70}),
        ("portrait-pose-primary", 0, 1, 1, True, True, {"Blink_R": 0}),
        ("portrait-pose-alternate", 0, 2, 2, True, True, {"Blink_R": 0}),
    ]
    REVIEW.mkdir(exist_ok=True)
    for label, angle, top, headset, goggles, turn, morphs in fixtures:
        if only and label not in only:
            continue
        select_gear(rig, top, headset, goggles)
        frame_for_review(rig, "pose" if turn else "rest")
        if turn:
            # Use the same Head bone for both sets, with a near three-quarter turn.
            rig.pose.bones["Head"].rotation_quaternion = Euler(
                (math.radians(2), math.radians(34), math.radians(-4))).to_quaternion()
        expression(morphs)
        view(camera, Vector((0, -.035, .79 if turn else .913)), size, angle)
        camera.data.ortho_scale = .87 if turn else .62
        scene.render.filepath = str(REVIEW / (label + ".png"))
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", nargs="+")
    tail = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    render_set(parser.parse_args(tail).only)


