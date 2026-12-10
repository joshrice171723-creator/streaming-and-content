"""Measure the current body in world coordinates for garment fitting."""

import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector

root = Path(__file__).resolve().parent
active = root.parents[1]
source = active / "02 - Tencent Source/raccoon-slim-retopo-quads.fbx"
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=str(source))
bpy.context.view_layer.update()
points = [obj.matrix_world @ vertex.co for obj in bpy.context.scene.objects
          if obj.type == "MESH" for vertex in obj.data.vertices]


def extent(selected):
    if not selected:
        return None
    return [[round(operation(point[axis] for point in selected), 6)
             for axis in range(3)] for operation in (min, max)]


report = {"source": str(source), "bounds": extent(points), "slabs": []}
for height in (.31, .35, .39, .43, .47, .51, .55, .59, .63, .67, .71, .75):
    slab = [point for point in points if abs(point.z - height) < .015]
    torso = [point for point in slab if abs(point.x) < .14 and point.y < .12]
    report["slabs"].append({"z": height, "full": extent(slab), "central": extent(torso)})
(root / "body-fit-landmarks.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report))
