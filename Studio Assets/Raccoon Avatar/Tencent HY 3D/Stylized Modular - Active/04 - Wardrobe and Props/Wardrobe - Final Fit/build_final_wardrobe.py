import json
import math
import os
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.kdtree import KDTree

root = Path(__file__).resolve().parent
active = root.parents[1]
prototype = active / "04 - Wardrobe and Props/Hoodie_and_Vest/hoodie-vest-removable-prototype.blend"
body_source = active / "02 - Tencent Source/raccoon-slim-uv.fbx"
output = root / "raccoon-wardrobe-final-fit.blend"
if output.exists() and os.environ.get("WARDROBE_REVISE_DRAFT") != "1":
    raise FileExistsError(output)
bpy.ops.wm.open_mainfile(filepath=str(prototype))
hoodie = next(obj for obj in bpy.context.scene.objects if obj.name.startswith("HOODIE"))
vest = next(obj for obj in bpy.context.scene.objects if obj.name.startswith("TACTICAL_VEST"))
for obj in tuple(bpy.data.objects):
    if obj not in (hoodie, vest):
        bpy.data.objects.remove(obj, do_unlink=True)
for collection in tuple(bpy.data.collections):
    if not collection.objects and not collection.children:
        bpy.data.collections.remove(collection)


def collection_for(obj, name):
    collection = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(collection)
    for old in tuple(obj.users_collection):
        old.objects.unlink(obj)
    collection.objects.link(obj)
    obj.name = name
    obj["garment_slot"] = name
    obj["shared_rig_required"] = True
    return collection


hoodie_collection = collection_for(hoodie, "Hoodie")
vest_collection = collection_for(vest, "Vest")
before = set(bpy.data.objects)
bpy.ops.import_scene.fbx(filepath=str(body_source))
body = next(obj for obj in bpy.data.objects if obj not in before and obj.type == "MESH")
body.data.transform(body.matrix_world)
body.matrix_world.identity()
body_points = [vertex.co.copy() for vertex in body.data.vertices]


def smooth(obj, iterations, factor):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    for _ in range(iterations):
        bmesh.ops.smooth_vert(bm, verts=list(bm.verts), factor=factor,
                              use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()


def body_shell(name, predicate, inflation, iterations):
    faces = [tuple(face.vertices) for face in body.data.polygons
             if predicate(sum((body_points[index] for index in face.vertices), Vector()) / len(face.vertices))]
    used = sorted({index for face in faces for index in face})
    remap = {index: position for position, index in enumerate(used)}
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([body_points[index] for index in used], [],
                     [tuple(remap[index] for index in face) for face in faces])
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    collection = collection_for(obj, name)
    smooth(obj, iterations, .38)
    obj.data.update()
    for vertex in obj.data.vertices:
        vertex.co += vertex.normal * inflation
    obj.data.update()
    for face in obj.data.polygons:
        face.use_smooth = True
    solidify = obj.modifiers.new("Fabric thickness", "SOLIDIFY")
    solidify.thickness = .0025
    solidify.offset = -1
    return obj, collection, used


def upper_region(point):
    return (.37 < point.z < .775 and not (point.y > .125 and point.z < .52)
            and not (abs(point.x) > .255 and point.z < .425))


def pants_region(point):
    return .065 < point.z < .425 and abs(point.x) < .19 and point.y < .13


def glove_region(point):
    return abs(point.x) > .265 and .345 < point.z < .423


crewneck, crew_collection, crew_covered = body_shell("Crewneck", upper_region, .012, 16)
bpy.data.objects.remove(crewneck, do_unlink=True)
vertices, polygons = [], []


def tube(rings, side=0):
    offset = len(vertices)
    count = 40
    for center, width, depth in rings:
        center = Vector(center)
        for index in range(count):
            angle = math.tau * index / count
            if side:
                cross = Vector((.866 * side, 0, .5))
                point = center + cross * (width * math.cos(angle)) + Vector((0, depth * math.sin(angle), 0))
            else:
                point = center + Vector((width * math.cos(angle), depth * math.sin(angle), 0))
            vertices.append(point)
    for ring in range(len(rings) - 1):
        for index in range(count):
            following = (index + 1) % count
            base = offset + ring * count
            polygons.append((base + index, base + following, base + following + count, base + index + count))
    polygons.append(tuple(offset + index for index in reversed(range(count))))
    polygons.append(tuple(offset + (len(rings) - 1) * count + index for index in range(count)))


tube([((0, -.035, z), width, depth) for z, width, depth in
      ((.355, .111, .104), (.43, .107, .100), (.53, .104, .107), (.61, .124, .116),
       (.675, .150, .118), (.715, .132, .105), (.755, .085, .080), (.800, .080, .075))])
for side in (-1, 1):
    tube([((side * x, -.035, z), radius, radius * 1.10)
          for x, z, radius in ((.085, .704, .075), (.140, .650, .066), (.180, .605, .058),
                               (.232, .525, .046), (.281, .438, .037), (.303, .399, .037))], side)
mesh = bpy.data.meshes.new("Crewneck smooth cloth")
mesh.from_pydata(vertices, [], polygons)
mesh.update()
bm = bmesh.new()
bm.from_mesh(mesh)
bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
bm.to_mesh(mesh)
bm.free()
crewneck = bpy.data.objects.new("Crewneck", mesh)
crew_collection.objects.link(crewneck)
crewneck["garment_slot"] = "Crewneck"
crewneck["shared_rig_required"] = True
bpy.context.view_layer.objects.active = crewneck
crewneck.select_set(True)
crewneck.data.remesh_voxel_size = .004
crewneck.data.remesh_voxel_adaptivity = 0
bpy.ops.object.voxel_remesh()
smooth(crewneck, 10, .35)
bm = bmesh.new()
bm.from_mesh(crewneck.data)
for height, normal in ((.378, (0, 0, -1)), (.778, (0, 0, 1))):
    bmesh.ops.bisect_plane(bm, geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
                          plane_co=(0, 0, height), plane_no=normal, clear_outer=True)
for side in (-1, 1):
    selection = {vertex for vertex in bm.verts if vertex.co.x * side > .20 and vertex.co.z < .50}
    geometry = list(selection) + [edge for edge in bm.edges if all(v in selection for v in edge.verts)]
    geometry += [face for face in bm.faces if all(v in selection for v in face.verts)]
    bmesh.ops.bisect_plane(bm, geom=geometry, plane_co=(side * .287, -.035, .427),
                          plane_no=(side * .5, 0, -.866), clear_outer=True)
bm.to_mesh(crewneck.data)
bm.free()
solidify = crewneck.modifiers.new("Fabric thickness", "SOLIDIFY")
solidify.thickness = .0025
solidify.offset = -1
pants, pants_collection, pants_covered = body_shell("CargoPants", pants_region, .010, 9)
bm = bmesh.new()
bm.from_mesh(pants.data)
boundary = [edge for edge in bm.edges if edge.is_boundary]
filled = bmesh.ops.holes_fill(bm, edges=boundary, sides=0).get("faces", [])
bmesh.ops.triangulate(bm, faces=filled)
for height, normal in ((.085, (0, 0, -1)), (.405, (0, 0, 1))):
    bmesh.ops.bisect_plane(bm, geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
                          plane_co=(0, 0, height), plane_no=normal, clear_outer=True)
bm.to_mesh(pants.data)
bm.free()
gloves, gloves_collection, glove_covered = body_shell("Gloves", glove_region, .006, 3)


def rounded_box(name, center, size, collection):
    bpy.ops.mesh.primitive_cube_add(size=1, location=center)
    obj = bpy.context.object
    obj.name = name
    obj.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    for old in tuple(obj.users_collection):
        old.objects.unlink(obj)
    collection.objects.link(obj)
    bevel = obj.modifiers.new("Soft stitched edge", "BEVEL")
    bevel.width = .004
    bevel.segments = 3
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=bevel.name)
    for face in obj.data.polygons:
        face.use_smooth = True
    return obj


extras = []
for side in (-1, 1):
    pocket = rounded_box(f"CargoPocket_{side:+d}", (side * .12, -.055, .285), (.072, .055, .100), pants_collection)
    flap = rounded_box(f"CargoPocketFlap_{side:+d}", (side * .12, -.088, .329), (.077, .012, .023), pants_collection)
    extras.extend([pocket, flap])


def join_meshes(main, additions):
    bpy.ops.object.select_all(action="DESELECT")
    main.select_set(True)
    for item in additions:
        item.select_set(True)
    bpy.context.view_layer.objects.active = main
    bpy.ops.object.join()


join_meshes(pants, extras)


def srgb_linear(value):
    return value / 12.92 if value < .04045 else ((value + .055) / 1.055) ** 2.4


def woven_material(name, rgb, roughness):
    size = 1024
    y, x = np.mgrid[:size, :size]
    rng = np.random.default_rng(741)
    grain = rng.normal(0, .012, (size, size))
    weave = .018 * np.sin(x * math.tau / 5) * np.cos(y * math.tau / 5)
    broad = .015 * np.sin(x * math.tau / 210) * np.sin(y * math.tau / 173)
    variation = (grain + weave + broad).astype(np.float32)
    pixels = np.ones((size, size, 4), dtype=np.float32)
    for channel, color in enumerate(rgb):
        pixels[:, :, channel] = np.clip(srgb_linear(color / 255) * (1 + variation), 0, 1)
    image = bpy.data.images.new(name + " woven base", width=size, height=size, alpha=True)
    image.colorspace_settings.name = "Linear Rec.709"
    image.pixels.foreach_set(pixels.ravel())
    image.filepath_raw = str(root / (name.replace(" ", "-").lower() + "-base.png"))
    image.file_format = "PNG"
    image.save()
    image.pack()
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    material.diffuse_color = (*[srgb_linear(color / 255) for color in rgb], 1)
    nodes = material.node_tree.nodes
    shader = nodes.get("Principled BSDF")
    texture = nodes.new("ShaderNodeTexImage")
    texture.image = image
    material.node_tree.links.new(texture.outputs["Color"], shader.inputs["Base Color"])
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Specular IOR Level"].default_value = .22
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 330
    noise.inputs["Roughness"].default_value = .62
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = .16
    bump.inputs["Distance"].default_value = .00035
    material.node_tree.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    material.node_tree.links.new(bump.outputs["Normal"], shader.inputs["Normal"])
    return material


charcoal = woven_material("Charcoal hoodie 1C2227", (28, 34, 39), .83)
vest_mat = woven_material("Tactical graphite webbing", (24, 29, 32), .88)
crew_mat = woven_material("Charcoal crewneck", (34, 39, 43), .88)
pants_mat = woven_material("Charcoal cargo twill", (25, 30, 33), .86)
glove_mat = woven_material("Dark glove fabric", (21, 24, 26), .74)

for obj, mat in ((hoodie, charcoal), (vest, vest_mat), (crewneck, crew_mat), (pants, pants_mat), (gloves, glove_mat)):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    for face in obj.data.polygons:
        face.material_index = 0
        face.use_smooth = True
    if not obj.data.uv_layers:
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=.012)
        bpy.ops.object.mode_set(mode="OBJECT")
    if obj in (hoodie, vest, crewneck):
        decimate = obj.modifiers.new("Garment detail reduction", "DECIMATE")
        decimate.ratio = .30 if obj == crewneck else .46
        bpy.ops.object.modifier_move_up(modifier=decimate.name) if obj == crewneck else None
        bpy.ops.object.modifier_apply(modifier=decimate.name)

original_contract = json.loads((active / "04 - Wardrobe and Props/Hoodie_and_Vest/prototype-integration.json").read_text())
before = set(bpy.data.objects)
bpy.ops.import_scene.fbx(filepath=str(active / "02 - Tencent Source/raccoon-slim-retopo-quads.fbx"))
original_body = next(obj for obj in bpy.data.objects if obj not in before and obj.type == "MESH")
tree = KDTree(len(body_points))
for index, point in enumerate(body_points):
    tree.insert(point, index)
tree.balance()
mapped_hoodie = []
mapping_error = 0
same_indices = True
for index in original_contract["covered_body_vertex_indices"]:
    point = original_body.matrix_world @ original_body.data.vertices[index].co
    _, destination, distance = tree.find(point)
    mapping_error = max(mapping_error, distance)
    same_indices = same_indices and index == destination
    mapped_hoodie.append(destination)
assert mapping_error < .00001, mapping_error
bpy.data.objects.remove(original_body, do_unlink=True)
crew_covered = [index for index, point in enumerate(body_points)
               if .37 < point.z < .775 and not (point.y > .125 and point.z < .52)
               and not (abs(point.x) > .255 and point.z < .425)]
pants_covered = [index for index, point in enumerate(body_points)
                 if .10 < point.z < .425 and abs(point.x) < .19 and point.y < .13
                 and not (abs(point.x) < .10 and point.y > .08)]
coverage = {
    "body_source": str(body_source),
    "body_vertices": len(body.data.vertices),
    "old_hoodie_vertex_indices_valid": same_indices,
    "hoodie_mask_remapped_by_coordinate": True,
    "hoodie_mask_maximum_mapping_error": mapping_error,
    "garments": {
        "Hoodie": mapped_hoodie,
        "Crewneck": crew_covered,
        "CargoPants": pants_covered,
        "Gloves": [],
        "Vest": [],
    },
    "coordinates": {str(index): [round(v, 7) for v in point] for index, point in enumerate(body_points)},
    "usage": "Hide the union of coverage indices for currently visible garments. Restore indices when removing garments.",
}
(root / "garment-body-coverage.json").write_text(json.dumps(coverage, indent=2))
bpy.data.objects.remove(body, do_unlink=True)
crewneck.hide_render = True
crewneck.hide_set(True)
scene = bpy.context.scene
scene.world = bpy.data.worlds.new("Wardrobe review")
scene.world.color = (.08, .08, .08)
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=str(output))
print("FINAL_WARDROBE_SAVED", output)
print("GARMENTS", [(obj.name, len(obj.data.vertices), len(obj.data.polygons), len(obj.data.uv_layers))
                   for obj in (hoodie, vest, crewneck, pants, gloves)])
