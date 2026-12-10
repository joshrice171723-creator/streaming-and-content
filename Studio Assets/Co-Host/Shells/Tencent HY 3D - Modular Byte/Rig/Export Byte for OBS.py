"""Export local rigid meshes and module labels for the OBS WebGL viewer."""

import re
import sys
from pathlib import Path

import bpy

scene = bpy.context.scene
scene.frame_set(1)
filepath = Path(sys.argv[sys.argv.index("--") + 1])
labels = {"Face": "face", "Halo": "halo", "Wearable": "wearable", "Held prop": "prop"}
for obj in scene.objects:
    drivers = list(obj.animation_data.drivers) if obj.animation_data else []
    for driver in drivers:
        if driver.data_path != "hide_render":
            continue
        target = driver.driver.variables[0].targets[0]
        slot = target.data_path[2:-2]
        if slot not in labels:
            continue
        obj["byteSlot"] = labels[slot]
        obj["byteVariant"] = int(re.search(r"!= (\d+)$", driver.driver.expression)[1])
        obj.driver_remove("hide_render")
        obj.driver_remove("hide_viewport")
        obj.hide_render = False
        obj.hide_viewport = False
        break
bpy.context.view_layer.update()
bpy.ops.export_scene.gltf(filepath=str(filepath), export_format="GLB",
                          export_apply=True, export_extras=True, export_cameras=True,
                          export_lights=False, export_animations=False)
