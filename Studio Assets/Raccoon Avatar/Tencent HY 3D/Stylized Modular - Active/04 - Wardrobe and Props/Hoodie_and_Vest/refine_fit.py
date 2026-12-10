import json
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

root = Path(__file__).resolve().parent
bpy.ops.wm.open_mainfile(filepath=str(root / "hoodie-vest-fit-candidate.blend"))
body = [obj for obj in bpy.context.scene.objects if obj.name.startswith("REFERENCE_BODY")]
hoodie = [obj for obj in bpy.context.scene.objects if obj.name.startswith("HOODIE")]
vest = [obj for obj in bpy.context.scene.objects if obj.name.startswith("TACTICAL_VEST")]


def tree_for(meshes):
    verts, faces = [], []
    for obj in meshes:
        offset = len(verts)
        verts.extend(obj.matrix_world @ vertex.co for vertex in obj.data.vertices)
        faces.extend(tuple(offset + index for index in face.vertices) for face in obj.data.polygons)
    return BVHTree.FromPolygons(verts, faces)


def expand_outside(meshes, tree, gap, limit):
    moved = 0
    max_move = 0
    for obj in meshes:
        for vertex in obj.data.vertices:
            location, normal, _, distance = tree.find_nearest(vertex.co)
            signed = (vertex.co - location).dot(normal)
            if signed < gap and distance < limit:
                displacement = gap - signed
                vertex.co += normal * displacement
                max_move = max(max_move, displacement)
                moved += 1
        obj.data.update()
    return {"moved_vertices": moved, "maximum_displacement": max_move}


body_tree = tree_for(body)
adjustments = []
for obj in hoodie:
    for vertex in obj.data.vertices:
        x, y, z = vertex.co
        arm = min(1, max(0, (abs(x) - .10) / .10))
        vertex.co.y += .05 * arm
        vertex.co.y = -.025 + (vertex.co.y + .025) * (1.10 + .16 * arm)
    obj.data.update()
for _ in range(3):
    adjustments.append({"hoodie": expand_outside(hoodie, body_tree, .005, .055)})
hoodie_tree = tree_for(hoodie)
for _ in range(3):
    adjustments.append({"vest": expand_outside(vest, hoodie_tree, .004, .065)})

opening_checks = []
hoodie_tree = tree_for(hoodie)
for label, start, direction, reach in [
    ("hoodie_neck", (0, -.035, .855), (0, 0, -1), .08),
    ("hoodie_hem", (0, -.025, .30), (0, 0, 1), .10),
    ("right_cuff", (.335, -.015, .33), (-.50, 0, .866), .09),
    ("left_cuff", (-.335, -.015, .33), (.50, 0, .866), .09),
]:
    hit, normal, face, distance = hoodie_tree.ray_cast(Vector(start), Vector(direction), reach)
    opening_checks.append({"name": label, "ray_start": start, "direction": direction,
                           "maximum_distance": reach, "hit_distance": distance,
                           "hit_position": list(hit) if hit else None,
                           "status": "Check visually. Probe alignment is estimated."})

output = root / "hoodie-vest-fit-refined.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(output))
(root / "refinement-report.json").write_text(json.dumps({"adjustments": adjustments,
                                                         "opening_checks": opening_checks}, indent=2))
for obj in vest:
    obj.hide_render = True
for obj in body:
    obj.hide_render = True
bpy.ops.wm.save_as_mainfile(filepath=str(root / "hoodie-isolated-review.blend"))
print("REFINED_FIT", output)
print(json.dumps(opening_checks))
