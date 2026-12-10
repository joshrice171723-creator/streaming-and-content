import json
import os
from collections import Counter, defaultdict, deque
from pathlib import Path

import bpy
from mathutils import Vector


def bounds(points):
    return [[round(f(point[i] for point in points), 5) for i in range(3)] for f in (min, max)]


def components(obj):
    mesh = obj.data
    neighbors = defaultdict(list)
    for edge in mesh.edges:
        a, b = edge.vertices
        neighbors[a].append(b)
        neighbors[b].append(a)
    remaining = set(range(len(mesh.vertices)))
    parts = []
    while remaining:
        start = remaining.pop()
        part = [start]
        queue = deque(part)
        while queue:
            for vertex in neighbors[queue.popleft()]:
                if vertex in remaining:
                    remaining.remove(vertex)
                    part.append(vertex)
                    queue.append(vertex)
        parts.append(part)
    return [
        {"vertices": len(part), "bounds": bounds([obj.matrix_world @ mesh.vertices[i].co for i in part])}
        for part in sorted(parts, key=len, reverse=True)[:30]
    ], len(parts)


def mesh_info(obj):
    mesh = obj.data
    parts, count = components(obj)
    return {
        "name": obj.name,
        "vertices": len(mesh.vertices),
        "polygons": len(mesh.polygons),
        "face_edges": dict(Counter(len(face.vertices) for face in mesh.polygons)),
        "bounds": bounds([obj.matrix_world @ v.co for v in mesh.vertices]),
        "transform": [[round(x, 5) for x in row] for row in obj.matrix_world],
        "uv": [layer.name for layer in mesh.uv_layers],
        "materials": [m.name for m in mesh.materials if m],
        "components": count,
        "largest_components": parts,
        "armatures": [m.object.name for m in obj.modifiers if m.type == "ARMATURE" and m.object],
        "groups": [group.name for group in obj.vertex_groups],
        "unweighted": sum(not any(group.weight > 0 for group in v.groups) for v in mesh.vertices),
        "shape_keys": [key.name for key in mesh.shape_keys.key_blocks] if mesh.shape_keys else [],
    }


source = Path(os.environ["RACCOON_INSPECT_SOURCE"])
if source.suffix.lower() == ".blend":
    bpy.ops.wm.open_mainfile(filepath=str(source))
else:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if source.suffix.lower() == ".fbx":
        bpy.ops.import_scene.fbx(filepath=str(source), use_anim=True)
    else:
        bpy.ops.import_scene.gltf(filepath=str(source))

bpy.context.view_layer.update()
scene = bpy.context.scene
materials = {}
for material in bpy.data.materials:
    if not material.use_nodes:
        continue
    materials[material.name] = {
        "images": [
            {
                "name": node.image.name,
                "size": list(node.image.size),
                "packed": bool(node.image.packed_files),
                "color_space": node.image.colorspace_settings.name,
                "links": [f"{link.to_node.type}.{link.to_socket.name}" for output in node.outputs for link in output.links],
            }
            for node in material.node_tree.nodes
            if node.type == "TEX_IMAGE" and node.image
        ]
    }

report = {
    "source": source.name,
    "meshes": [mesh_info(obj) for obj in scene.objects if obj.type == "MESH"],
    "materials": materials,
    "armatures": [
        {
            "name": obj.name,
            "bones": [
                {
                    "name": bone.name,
                    "parent": bone.parent.name if bone.parent else None,
                    "head": [round(x, 5) for x in obj.matrix_world @ bone.head_local],
                    "tail": [round(x, 5) for x in obj.matrix_world @ bone.tail_local],
                }
                for bone in obj.data.bones
            ],
        }
        for obj in scene.objects
        if obj.type == "ARMATURE"
    ],
    "actions": [{"name": action.name, "frames": list(action.frame_range)} for action in bpy.data.actions],
    "reference_axis": list(Vector((0, -1, 0))),
}
target = Path(os.environ["RACCOON_INSPECT_REPORT"])
target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(
    "INSPECTED",
    source.name,
    [(m["vertices"], m["face_edges"], m["uv"], m["components"]) for m in report["meshes"]],
    "armatures",
    [len(rig["bones"]) for rig in report["armatures"]],
    "maps",
    [(image["size"], image["packed"], image["links"]) for mat in materials.values() for image in mat["images"]],
)
