"""Assemble the wardrobe, bake the runtime masks, and export the rig."""
import hashlib
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Matrix, Vector, geometry
from mathutils.bvhtree import BVHTree


BUILD = Path(__file__).resolve().parent
ACTIVE = BUILD.parents[1]
REVIEW = ACTIVE / "05 - Review Previews" / "Private Preview v3"
WARDROBE = ACTIVE / "04 - Wardrobe and Props" / "Wardrobe - Final Fit"
GEAR = ACTIVE / "04 - Wardrobe and Props" / "Headgear - Reference Polish Max"
GARMENTS = ("Hoodie", "Vest", "Crewneck", "CargoPants", "Gloves")
HEADGEAR = ("Goggles", "Headset_Teal", "Headset_B")
sys.path.insert(0, str(BUILD))
from build_base_rig import normalized, skin, strength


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


def repair_hand_weights(body):
    """Retain hand/forearm skin at the fingertips during raised-arm poses."""
    repaired = 0
    for vertex in body.data.vertices:
        x, _, z = vertex.co
        if abs(x) <= .225 or not .265 < z < .43:
            continue
        side = "L" if x > 0 else "R"
        hand, forearm = f"Hand_{side}", f"Forearm_{side}"
        names = [body.vertex_groups[entry.group].name for entry in vertex.groups]
        if all(name in {hand, forearm} for name in names):
            continue
        blend = 1. - strength(.421, .488, z)
        for name in names:
            body.vertex_groups[name].remove([vertex.index])
        for name, value in ((hand, blend), (forearm, 1. - blend)):
            if value > 1e-6:
                body.vertex_groups[name].add([vertex.index], value, "REPLACE")
        repaired += 1
    return repaired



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


def verify_face_defaults(rig):
    """Validate the editable defaults before saving or exporting."""
    face = {}
    for mesh_object in bpy.context.scene.objects:
        if mesh_object.type != "MESH" or not mesh_object.data.shape_keys:
            continue
        for shape in list(mesh_object.data.shape_keys.key_blocks)[1:]:
            if abs(shape.value) > 1e-6:
                raise ValueError(f"Non-neutral {mesh_object.name}/{shape.name}: {shape.value}")
            face.setdefault(mesh_object.name, []).append(shape.name)
    for name in ("Blink_L", "Blink_R", "JawOpen", "MouthSmile"):
        if not any(name in shapes for shapes in face.values()):
            raise ValueError(f"Missing face control {name}")
    eyes = {}
    for side in ("L", "R"):
        eye = bpy.data.objects[f"Eyeball_{side}"]
        center = rig.data.bones[f"Eye_{side}"].head_local
        wrong = sum((face.center - center).dot(face.normal) <= 0
                    for face in eye.data.polygons)
        if wrong:
            raise ValueError(f"{eye.name} has {wrong} inward or degenerate face normals")
        eyes[side] = len(eye.data.polygons)
    return {"neutral_shapes": face, "outward_eyeball_faces": eyes}


def verify_rigid_pair(rig, gear):
    head = rig.pose.bones["Head"]
    mode = head.rotation_mode
    rest = rig.matrix_world @ head.matrix
    offsets = {name: rest.inverted() @ obj.matrix_world for name, obj in gear.items()}
    head.rotation_mode = "XYZ"
    head.rotation_euler = (math.radians(9), math.radians(37), math.radians(-7))
    bpy.context.view_layer.update()
    turned = rig.matrix_world @ head.matrix
    error = max(abs((turned.inverted() @ obj.matrix_world)[row][col] - offsets[name][row][col])
                for name, obj in gear.items() for row in range(4) for col in range(4))
    head.rotation_euler = (0., 0., 0.)
    head.rotation_mode = mode
    bpy.context.view_layer.update()
    if error > 1e-5:
        raise ValueError(f"Headgear drift in head coordinates: {error}")
    return error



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
    base_path = BUILD / "Raccoon - Base Rig.blend"
    gear_path = GEAR / "Headgear - Reference Polish Max.blend"
    source_hashes = {source.name: hashlib.sha256(source.read_bytes()).hexdigest()
                     for source in (base_path, gear_path)}
    bpy.ops.wm.open_mainfile(filepath=str(base_path))
    body = bpy.data.objects["RaccoonBody"]
    rig = bpy.data.objects["RaccoonRig"]
    face_checks = verify_face_defaults(rig)
    garments = append_meshes(WARDROBE / "raccoon-wardrobe-final-fit.blend", GARMENTS)
    headgear = append_meshes(gear_path, HEADGEAR)
    bpy.context.view_layer.update()
    repaired_hands = repair_hand_weights(body)
    bind_garments(body, rig, garments)
    bind_headgear(rig, headgear)
    relative_error = verify_rigid_pair(rig, headgear)
    covers, faces, source_error = body_masks(body)
    bpy.ops.file.pack_all()
    report = {
        "source_sha256": source_hashes,
        "face_checks": face_checks,
        "headgear_max_head_relative_pose_error": relative_error,
        "hand_vertices_with_corrected_weights": repaired_hands,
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






