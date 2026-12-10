import json
from pathlib import Path

import bpy

root = Path(__file__).resolve().parent
bpy.ops.wm.open_mainfile(filepath=str(root / "hoodie-vest-removable-prototype.blend"))
garments = [obj for obj in bpy.context.scene.objects
            if obj.type == "MESH" and obj.name.startswith(("HOODIE", "TACTICAL_VEST"))]
assert len(garments) == 2, "Expected one hoodie and one vest mesh."
bpy.ops.object.select_all(action="DESELECT")
for obj in garments:
    obj.select_set(True)
    obj["wardrobe_slot"] = "upper_garment" if obj.name.startswith("HOODIE") else "vest"
    obj["asset_status"] = "Fitted unrigged prototype"
    obj["shared_rig_required"] = True
bpy.context.view_layer.objects.active = garments[0]
bpy.ops.export_scene.gltf(filepath=str(root / "hoodie-vest-removable-prototype.glb"),
                         export_format="GLB", use_selection=True, export_animations=False)
report = {"garments": [{"name": obj.name, "vertices": len(obj.data.vertices),
                         "polygons": len(obj.data.polygons),
                         "uv_layers": [uv.name for uv in obj.data.uv_layers],
                         "armature_modifiers": sum(mod.type == "ARMATURE" for mod in obj.modifiers)}
                        for obj in garments]}
body = next(obj for obj in bpy.context.scene.objects if obj.name.startswith("REFERENCE_BODY"))
group = body.vertex_groups["Visible_with_Hoodie"]
visible = {vertex.index for vertex in body.data.vertices
           if any(member.group == group.index and member.weight > .5 for member in vertex.groups)}
report["covered_body_vertex_indices"] = [vertex.index for vertex in body.data.vertices
                                          if vertex.index not in visible]
report["body_vertex_count"] = len(body.data.vertices)
report["mask_usage"] = "Apply only while the hoodie is visible. Disable for the base character."
(root / "prototype-integration.json").write_text(json.dumps(report, indent=2))
bpy.ops.wm.save_as_mainfile(filepath=str(root / "hoodie-vest-removable-prototype.blend"))
print("PROTOTYPE_EXPORTED", report["garments"], "masked vertices", len(report["covered_body_vertex_indices"]))
