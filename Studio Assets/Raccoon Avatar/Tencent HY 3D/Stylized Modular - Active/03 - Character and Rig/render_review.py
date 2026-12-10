import argparse
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def load(path):
    if path.suffix.lower() == ".blend":
        bpy.ops.wm.open_mainfile(filepath=str(path))
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        if path.suffix.lower() == ".fbx":
            bpy.ops.import_scene.fbx(filepath=str(path))
        elif path.suffix.lower() == ".glb":
            bpy.ops.import_scene.gltf(filepath=str(path))
        else:
            raise ValueError(f"Unsupported file type: {path.suffix}")
    bpy.context.view_layer.update()


def aim(obj, target):
    obj.rotation_euler = (target - obj.location).to_track_quat("-Z", "Y").to_euler()


def setup_scene(meshes, head_only):
    scene = bpy.context.scene
    for obj in tuple(scene.objects):
        if obj.type in {"LIGHT", "CAMERA"}:
            bpy.data.objects.remove(obj, do_unlink=True)
    points = [obj.matrix_world @ Vector(box) for obj in meshes for box in obj.bound_box]
    low = Vector(tuple(min(p[i] for p in points) for i in range(3)))
    high = Vector(tuple(max(p[i] for p in points) for i in range(3)))
    size = max(high.z - low.z, (high.x - low.x) * .9, .05)
    center = (high + low) * .5
    target = center.copy()
    target.z = low.z + (high.z - low.z) * (.82 if head_only else .51)
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 12
    scene.cycles.use_denoising = True
    scene.cycles.device = "CPU"
    scene.render.resolution_x = 720
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    scene.world = bpy.data.worlds.new("Review background")
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes.get("Background")
    background.inputs["Color"].default_value = (.069, .087, .103, 1)
    background.inputs["Strength"].default_value = .55

    for name, offset, color, width, power in [
        ("Key", (-.95, -1.45, 1.20), (1.0, .89, .78), 1.1, 245),
        ("Fill", (1.20, -.78, .39), (.74, .87, 1.0), 1.0, 140),
        ("Rim", (.36, .94, 1.03), (.60, 1.0, .93), .86, 245),
    ]:
        data = bpy.data.lights.new(name, "AREA")
        data.color = color
        data.size, data.energy = width * size, power * size * size
        lamp = bpy.data.objects.new(name, data)
        scene.collection.objects.link(lamp)
        lamp.location = center + size * Vector(offset)
        aim(lamp, target)

    data = bpy.data.cameras.new("Review camera")
    camera = bpy.data.objects.new("Review camera", data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    data.type = "ORTHO"
    data.ortho_scale = size * (.51 if head_only else 1.13)
    return scene, camera, target, size


def view(camera, target, size, yaw):
    angle = math.radians(yaw)
    camera.location = target + size * Vector((2.7 * math.sin(angle), -2.7 * math.cos(angle), .15))
    aim(camera, target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--front-angle", type=float, default=0)
    parser.add_argument("--head", action="store_true")
    parser.add_argument("--frame", type=int)
    parser.add_argument("--views", nargs="+", choices=["front", "three-quarter"], default=["front", "three-quarter"])
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    load(args.source)
    if args.frame is not None:
        bpy.context.scene.frame_set(args.frame)
    meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH" and not obj.hide_render]
    if not meshes:
        raise ValueError("The source contains no visible meshes.")
    scene, camera, target, size = setup_scene(meshes, args.head)
    for label, offset in (("front", 0), ("three-quarter", 33)):
        if label not in args.views:
            continue
        view(camera, target, size, args.front_angle + offset)
        scene.render.filepath = str(args.output.with_name(f"{args.output.name}-{label}.png"))
        bpy.ops.render.render(write_still=True)
