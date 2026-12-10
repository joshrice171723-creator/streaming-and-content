import json
import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

root = Path(__file__).resolve().parent
active = root.parents[1]
bpy.ops.wm.open_mainfile(filepath=str(root / "raccoon-wardrobe-final-fit.blend"))
report = {"meshes": [], "packed_textures": []}
for obj in bpy.context.scene.objects:
    if obj.type != "MESH":
        continue
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    boundary = [edge for edge in bm.edges if edge.is_boundary]
    remaining = set(vertex for edge in boundary for vertex in edge.verts)
    loops = []
    while remaining:
        first = remaining.pop()
        component, queue = [first], [first]
        while queue:
            vertex = queue.pop()
            for edge in vertex.link_edges:
                if not edge.is_boundary:
                    continue
                other = edge.other_vert(vertex)
                if other in remaining:
                    remaining.remove(other)
                    component.append(other)
                    queue.append(other)
        points = [vertex.co for vertex in component]
        loops.append({"vertices": len(component), "center": list(sum(points, Vector()) / len(points)),
                      "bounds": [[operation(point[axis] for point in points) for axis in range(3)]
                                 for operation in (min, max)]})
    bm.free()
    report["meshes"].append({"name": obj.name, "vertices": len(obj.data.vertices),
                              "polygons": len(obj.data.polygons), "uvs": len(obj.data.uv_layers),
                              "boundary_components": loops})
for image in bpy.data.images:
    if image.name.endswith("woven base"):
        report["packed_textures"].append({"name": image.name, "size": list(image.size),
                                            "packed": bool(image.packed_file)})
(root / "garment-geometry-review.json").write_text(json.dumps(report, indent=2))

before = set(bpy.data.objects)
bpy.ops.import_scene.fbx(filepath=str(active / "02 - Tencent Source/raccoon-slim-uv.fbx"))
body = next(obj for obj in bpy.data.objects if obj not in before and obj.type == "MESH")
body.name = "REVIEW_BODY"
body.data.transform(body.matrix_world)
body.matrix_world.identity()
body_material = bpy.data.materials.new("Review body")
body_material.diffuse_color = (.31, .34, .38, 1)
body.data.materials.clear()
body.data.materials.append(body_material)
coverage = json.loads((root / "garment-body-coverage.json").read_text())
group = body.vertex_groups.new(name="Visible body")
mask = body.modifiers.new("Garment coverage", "MASK")
mask.vertex_group = group.name
scene = bpy.context.scene
scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "MATERIAL"
scene.display.shading.show_cavity = True
scene.display.shading.cavity_type = "BOTH"
scene.display.shading.background_type = "WORLD"
scene.world.color = (.13, .13, .13)
scene.render.resolution_x = 720
scene.render.resolution_y = 800
scene.render.resolution_percentage = 100
data = bpy.data.cameras.new("Wardrobe review camera")
data.type = "ORTHO"
data.ortho_scale = 1.22
camera = bpy.data.objects.new("Wardrobe review camera", data)
scene.collection.objects.link(camera)
scene.camera = camera
target = Vector((0, -.01, .57))
for outfit, garments in (("hoodie-vest", {"Hoodie", "Vest", "CargoPants", "Gloves"}),
                         ("crewneck", {"Crewneck", "CargoPants", "Gloves"})):
    hidden = set()
    for garment in garments:
        hidden.update(coverage["garments"][garment])
    try:
        group.remove(range(len(body.data.vertices)))
    except RuntimeError:
        pass
    group.add([vertex.index for vertex in body.data.vertices if vertex.index not in hidden], 1, "REPLACE")
    for obj in bpy.context.scene.objects:
        if obj.name in coverage["garments"]:
            obj.hide_render = obj.name not in garments
            obj.hide_set(False)
    for label, angle in (("front", 0), ("side", 90), ("three-quarter", 35), ("back", 180)):
        yaw = math.radians(angle)
        camera.location = target + Vector((3 * math.sin(yaw), -3 * math.cos(yaw), .08))
        camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(root / f"wardrobe-{outfit}-{label}.png")
        bpy.ops.render.render(write_still=True)
print("WARDROBE_REVIEW_SAVED", [(item["name"], len(item["boundary_components"])) for item in report["meshes"]])
