"""Assemble the wardrobe, bake the runtime masks, and export the rig."""
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Matrix, Vector, geometry
from mathutils.bvhtree import BVHTree


BUILD = Path(__file__).resolve().parent
ACTIVE = BUILD.parents[1]
REVIEW = ACTIVE / "05 - Review Previews" / "Private Preview v1"
WARDROBE = ACTIVE / "04 - Wardrobe and Props" / "Wardrobe - Final Fit"
GEAR = ACTIVE / "04 - Wardrobe and Props" / "Headgear - Final Fit"
GARMENTS = ("Hoodie", "Vest", "Crewneck", "CargoPants", "Gloves")
HEADGEAR = ("Goggles", "Headset_Teal", "Headset_B")
sys.path.insert(0, str(BUILD))
from build_base_rig import normalized, skin


def append_meshes(source, names):
    with bpy.data.libraries.load(str(source), link=False) as (available, target):
        missing = set(names) - set(available.objects)
        if missing:
            raise ValueError(f"{source.name} is missing {sorted(missing)}")
        target.objects = list(names)
    for object in target.objects:
        rest = object.matrix_world.copy()
        bpy.context.collection.objects.link(object)
        object.parent = None
        object.matrix_world = rest
        object.data.transform(rest)
        object.matrix_world = Matrix.Identity(4)
        object.hide_viewport = object.hide_render = False
        object.hide_set(False)
    return dict(zip(names, target.objects, strict=True))


def bind_garments(body, rig, garments):
    body.data.calc_loop_triangles()
    points = [v.co.copy() for v in body.data.vertices]
    triangles = [tuple(face.vertices) for face in body.data.loop_triangles]
    tree = BVHTree.FromPolygons(points, triangles, all_triangles=True)
    names = [group.name for group in body.vertex_groups]
    weights = [{names[group.group]: group.weight for group in v.groups} for v in body.data.vertices]
    canonical = [Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))]
    for name, garment in garments.items():
        rows = []
        for vertex in garment.data.vertices:
            center, _, face, _ = tree.find_nearest(vertex.co)
            tri = triangles[face]
            factors = geometry.barycentric_transform(center, *(points[i] for i in tri), *canonical)
            table = {}
            for blend, index in zip(factors, tri, strict=True):
                for bone, weight in weights[index].items():
                    if name in {"Hoodie", "Crewneck", "Vest"} and bone == "Head":
                        bone = "Neck"
                    if name == "CargoPants" and bone.startswith("Tail_"):
                        bone = "Hips"
                    if name == "Vest" and bone.startswith(("Collar_", "UpperArm_", "Forearm_")):
                        bone = "Chest"
                    table[bone] = table.get(bone, 0) + max(0, blend) * weight
            rows.append(normalized(table))
        skin(garment, rig, rows)
        for vertex in garment.data.vertices:
            if not vertex.groups:
                raise RuntimeError(f"Unweighted {name} vertex {vertex.index}")


def bind_headgear(rig, headgear):
    for object in headgear.values():
        rest = object.matrix_world.copy()
        object.parent = rig
        object.parent_type = "BONE"
        object.parent_bone = "Head"
        bpy.context.view_layer.update()
        object.matrix_world = rest
        bpy.context.view_layer.update()
        if max(abs(rest[i][j] - object.matrix_world[i][j]) for i in range(4) for j in range(4)) > 1e-5:
            raise RuntimeError(f"{object.name} moved after binding.")


def body_masks(body):
    source = json.loads((WARDROBE / "garment-body-coverage.json").read_text(encoding="utf-8-sig"))
    points = source["coordinates"]
    covered = set().union(*source["garments"].values())
    error = max((vertex.co - Vector(points[str(vertex.index)])).length for vertex in body.data.vertices if vertex.index in covered)
    if error > .000004:
        raise RuntimeError(f"Body order must match the garment coverage, world error {error:.7g}")
    covers = {name: set(source["garments"][name]) for name in GARMENTS if source["garments"][name]}
    materials = {}
    base = body.data.materials[0]
    face_counts = {}
    for face in body.data.polygons:
        members = set(face.vertices)
        mask = tuple(name for name, indices in covers.items() if members.issubset(indices))
        if not mask:
            continue
        if mask not in materials:
            material = base.copy()
            material.name = "BodyCover_" + "_".join(mask)
            body.data.materials.append(material)
            materials[mask] = len(body.data.materials) - 1
        face.material_index = materials[mask]
        face_counts["+".join(mask)] = face_counts.get("+".join(mask), 0) + 1
    return covers, face_counts, error


def driven(object, property, rig, settings, expression):
    driver = object.driver_add(property).driver
    driver.type = "SCRIPTED"
    driver.expression = expression
    for identifier, label in settings:
        var = driver.variables.new()
        var.name = identifier
        var.type = "SINGLE_PROP"
        var.targets[0].id = rig
        var.targets[0].data_path = f'["{label}"]'


def viewport_controls(rig, body, covers, objects):
    # Keep the fully skinned neutral body editable in this file.
    settings = {
        "Top": (1, 0, 2, "0 base / 1 hoodie / 2 crewneck"),
        "Headset": (1, 0, 2, "0 none / 1 teal / 2 burgundy"),
        "Vest": (1, 0, 1, "Show the vest over the selected top"),
        "Goggles": (1, 0, 1, "Show the four-lens goggles"),
        "CargoPants": (1, 0, 1, "Show the cargo pants"),
        "Gloves": (1, 0, 1, "Show the gloves"),
    }
    for label, (value, low, high, description) in settings.items():
        rig[label] = value
        rig.id_properties_ui(label).update(min=low, max=high, description=description)
    rules = {
        "Hoodie": ([("top", "Top")], "top != 1"),
        "Crewneck": ([("top", "Top")], "top != 2"),
        "Vest": ([("top", "Top"), ("enabled", "Vest")], "not enabled or top == 0"),
        "Headset_Teal": ([("select", "Headset")], "select != 1"),
        "Headset_B": ([("select", "Headset")], "select != 2"),
    }
    for label in ("Goggles", "CargoPants", "Gloves"):
        rules[label] = ([("enabled", label)], "not enabled")
    for name, object in objects.items():
        for property in ("hide_viewport", "hide_render"):
            driven(object, property, rig, *rules[name])
    neighbors = [set() for _ in body.data.vertices]
    for face in body.data.polygons:
        members = set(face.vertices)
        for index in members:
            neighbors[index].update(members)
    for name, indices in covers.items():
        # Keep one extra ring of skin at each garment opening in the work file.
        inside = sorted(index for index in indices if neighbors[index].issubset(indices))
        if not inside:
            continue
        group = body.vertex_groups.new(name="Covered by " + name)
        group.add(inside, 1, "REPLACE")
        mask = body.modifiers.new("Hide under " + name, "MASK")
        mask.vertex_group = group.name
        mask.invert_vertex_group = True
        variables, condition = rules[name]
        for use in ("show_viewport", "show_render"):
            driven(mask, use, rig, variables, f"not ({condition})")


def frame_for_review(rig, pose):
    for bone in rig.pose.bones:
        bone.rotation_mode = "QUATERNION"
        bone.rotation_quaternion.identity()
    shapes = ("JawOpen", "MouthSmile", "Blink_L", "Blink_R")
    for obj in bpy.context.scene.objects:
        if obj.type == "MESH" and obj.data.shape_keys:
            for name in shapes:
                if name in obj.data.shape_keys.key_blocks:
                    obj.data.shape_keys.key_blocks[name].value = 0
    if pose == "rest":
        return
    rig.pose.bones["Head"].rotation_quaternion = Euler((math.radians(5), math.radians(29), 0)).to_quaternion()
    rig.pose.bones["Chest"].rotation_quaternion = Euler((0, math.radians(-8), 0)).to_quaternion()
    for name, direction in (("UpperArm_L", (.73, -.10, .68)), ("Forearm_L", (.2, -.58, .79))):
        bpy.context.view_layer.update()
        bone = rig.pose.bones[name]
        world_rot = bone.matrix.to_quaternion()
        local_direction = world_rot.inverted() @ Vector(direction).normalized()
        bone.rotation_quaternion = Vector((0, 1, 0)).rotation_difference(local_direction)
    for name, angle in (("Thigh_L", 13), ("Shin_L", -15), ("Tail_2", -10)):
        rig.pose.bones[name].rotation_quaternion = Euler((math.radians(angle), 0, 0)).to_quaternion()
    for object in bpy.context.scene.objects:
        if object.type != "MESH" or not object.data.shape_keys:
            continue
        keys = object.data.shape_keys.key_blocks
        if "JawOpen" in keys:
            keys["JawOpen"].value = .76
        if "Blink_R" in keys:
            keys["Blink_R"].value = .92


def export():
    path = BUILD / "Raccoon - OBS.glb"
    for image in bpy.data.images:
        if image.size[0] > 2048:
            ratio = 2048 / image.size[0]
            image.scale(2048, round(image.size[1] * ratio))
            image.pack()
    bpy.ops.export_scene.gltf(
        filepath=str(path), export_format="GLB", export_yup=True,
        export_materials="EXPORT", export_image_format="AUTO", export_animations=False,
        export_skins=True, export_morph=True, export_morph_normal=True,
        export_apply=False, export_all_influences=False, export_extras=False,
    )
    if not path.exists():
        raise FileNotFoundError(path)
    print("EXPORTED", path.name, path.stat().st_size, flush=True)


def assemble():
    bpy.ops.wm.open_mainfile(filepath=str(BUILD / "Raccoon - Base Rig.blend"))
    body = bpy.data.objects["RaccoonBody"]
    rig = bpy.data.objects["RaccoonRig"]
    garments = append_meshes(WARDROBE / "raccoon-wardrobe-final-fit.blend", GARMENTS)
    headgear = append_meshes(GEAR / "Headgear - Paired Mouth Clearance.blend", HEADGEAR)
    bpy.context.view_layer.update()
    bind_garments(body, rig, garments)
    bind_headgear(rig, headgear)
    covers, faces, source_error = body_masks(body)
    bpy.ops.file.pack_all()
    report = {
        "body_vertices": len(body.data.vertices),
        "bones": len(rig.data.bones),
        "covered_faces": faces,
        "wardrobe_alignment_error_m": source_error,
        "skin": {name: {
            "vertices": len(mesh.data.vertices),
            "polygons": len(mesh.data.polygons),
            "unweighted": sum(not v.groups for v in mesh.data.vertices),
        } for name, mesh in {"RaccoonBody": body, **garments}.items()},
        "headgear": {name: mesh.parent_bone for name, mesh in headgear.items()},
    }
    REVIEW.mkdir(exist_ok=True)
    (REVIEW / "assembly-check.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    # The runtime retains all pieces for swaps. The editing file opens dressed.
    viewport_controls(rig, body, covers, {**garments, **headgear})
    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(BUILD / "Raccoon - Dressed Master.blend"))

    for object in (*garments.values(), *headgear.values()):
        for property in ("hide_render", "hide_viewport"):
            object.driver_remove(property)
            setattr(object, property, False)
    for modifier in list(body.modifiers):
        if modifier.type == "MASK":
            body.modifiers.remove(modifier)
    bpy.context.view_layer.update()
    export()


if __name__ == "__main__":
    assemble()



