"""Create an inspectable garment fitting scene from Tencent exports.

Run with Blender --background --python fit_layers.py -- --hoodie FILE --vest FILE.
The output is a fitting candidate. Opening and deformation checks require review.
"""

import argparse
import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def import_meshes(path, label):
    existing = set(bpy.data.objects)
    if path.suffix.lower() == ".fbx":
        bpy.ops.import_scene.fbx(filepath=str(path))
    elif path.suffix.lower() == ".glb":
        bpy.ops.import_scene.gltf(filepath=str(path))
    else:
        raise ValueError(f"Unsupported asset format: {path.suffix}")
    meshes = [obj for obj in bpy.data.objects if obj not in existing and obj.type == "MESH"]
    if not meshes:
        raise ValueError(f"No meshes imported from {path}")
    collection = bpy.data.collections.new(label)
    bpy.context.scene.collection.children.link(collection)
    for index, obj in enumerate(meshes):
        obj.name = f"{label}_{index + 1:02}"
        for previous in tuple(obj.users_collection):
            previous.objects.unlink(obj)
        collection.objects.link(obj)
        world = obj.matrix_world.copy()
        obj.parent = None
        obj.data.transform(world)
        obj.matrix_world.identity()
    return meshes


def limits(meshes):
    points = [obj.matrix_world @ vertex.co for obj in meshes for vertex in obj.data.vertices]
    return [Vector(tuple(operation(point[axis] for point in points) for axis in range(3)))
            for operation in (min, max)]


def fit_bounds(meshes, target):
    low, high = limits(meshes)
    destination_low, destination_high = map(Vector, target)
    size = high - low
    if min(size) < 1e-6:
        raise ValueError("An asset has an invalid bounding box.")
    scale = Vector(tuple((destination_high[i] - destination_low[i]) / size[i] for i in range(3)))
    for obj in meshes:
        for vertex in obj.data.vertices:
            vertex.co = destination_low + Vector(tuple((vertex.co[i] - low[i]) * scale[i] for i in range(3)))
        obj.data.update()
    return list(scale)


def topology_report(meshes):
    reports = []
    for obj in meshes:
        edge_use = {}
        for polygon in obj.data.polygons:
            for edge in polygon.edge_keys:
                edge_use[edge] = edge_use.get(edge, 0) + 1
        reports.append({
            "name": obj.name,
            "vertices": len(obj.data.vertices),
            "faces": len(obj.data.polygons),
            "boundary_edges": sum(count == 1 for count in edge_use.values()),
            "nonmanifold_edges": sum(count > 2 for count in edge_use.values()),
            "uv_layers": [uv.name for uv in obj.data.uv_layers],
        })
    return reports


def proximity_report(inner_meshes, outer_meshes):
    vertices, faces = [], []
    for obj in inner_meshes:
        offset = len(vertices)
        vertices.extend(obj.matrix_world @ vertex.co for vertex in obj.data.vertices)
        faces.extend(tuple(offset + index for index in face.vertices) for face in obj.data.polygons)
    tree = BVHTree.FromPolygons(vertices, faces)
    distances = []
    signed = []
    for obj in outer_meshes:
        for vertex in obj.data.vertices:
            point = obj.matrix_world @ vertex.co
            result = tree.find_nearest(point)
            if result[0] is None:
                continue
            location, normal, _, distance = result
            distances.append(distance)
            signed.append((point - location).dot(normal))
    distances.sort()
    return {
        "samples": len(distances),
        "minimum_distance": distances[0] if distances else None,
        "median_distance": distances[len(distances) // 2] if distances else None,
        "vertices_within_2mm": sum(distance < .002 for distance in distances),
        "negative_normal_distance_samples": sum(value < -.002 for value in signed),
        "interpretation": "Proximity flags need visual review. Inner cloth surfaces can have negative normal distances.",
    }


def material(meshes, name, color):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Roughness"].default_value = .85
    for obj in meshes:
        if not obj.data.materials:
            obj.data.materials.append(mat)


parser = argparse.ArgumentParser()
parser.add_argument("--body", type=Path)
parser.add_argument("--hoodie", required=True, type=Path)
parser.add_argument("--vest", required=True, type=Path)
parser.add_argument("--hoodie-bounds", nargs=6, type=float,
                    default=[-.323, -.16, .335, .324, .115, .825])
parser.add_argument("--vest-bounds", nargs=6, type=float,
                    default=[-.163, -.18, .365, .164, .12, .745])
args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
root = Path(__file__).resolve().parent
active = root.parents[1]
body_path = args.body or active / "02 - Tencent Source/raccoon-slim-retopo-quads.fbx"
output = root / "hoodie-vest-fit-candidate.blend"
if output.exists():
    raise FileExistsError(f"Review or rename the existing candidate before rerunning: {output}")
bpy.ops.wm.read_factory_settings(use_empty=True)
body = import_meshes(body_path, "REFERENCE_BODY")
hoodie = import_meshes(args.hoodie, "HOODIE")
vest = import_meshes(args.vest, "TACTICAL_VEST")
report = {
    "status": "Initial bounding-box fit. Openings, alignment, and bends await visual review.",
    "sources": {"body": str(body_path), "hoodie": str(args.hoodie), "vest": str(args.vest)},
    "original_bounds": {name: [list(vector) for vector in limits(meshes)]
                        for name, meshes in (("body", body), ("hoodie", hoodie), ("vest", vest))},
}
report["scales"] = {
    "hoodie": fit_bounds(hoodie, [args.hoodie_bounds[:3], args.hoodie_bounds[3:]]),
    "vest": fit_bounds(vest, [args.vest_bounds[:3], args.vest_bounds[3:]]),
}
material(body, "Body review", (.29, .32, .36))
material(hoodie, "Charcoal cloth", (.075, .082, .09))
material(vest, "Vest charcoal", (.04, .045, .05))
report["topology"] = {"hoodie": topology_report(hoodie), "vest": topology_report(vest)}
report["body_to_hoodie"] = proximity_report(body, hoodie)
report["hoodie_to_vest"] = proximity_report(hoodie, vest)
report["pending_checks"] = [
    "View all eight sleeve, neck, hem, and armhole openings.",
    "Check front, side, rear, and three-quarter sleeve alignment.",
    "Check hood against cheek tufts, neck, and vest straps.",
    "Transfer weights from the final shared body rig.",
    "Raise each upper arm and bend each elbow.",
    "Check vest clearance while bending and twisting the torso.",
]
bpy.ops.wm.save_as_mainfile(filepath=str(output))
(root / "hoodie-vest-fit-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
print("FIT_CANDIDATE_SAVED", output)
