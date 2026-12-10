import json
from pathlib import Path

import bpy

root = Path(__file__).resolve().parent
bpy.ops.wm.open_mainfile(filepath=str(root / "hoodie-vest-fit-candidate.blend"))
for obj in bpy.context.scene.objects:
    if obj.name.startswith("HOODIE"):
        for vertex in obj.data.vertices:
            influence = min(1, max(0, (abs(vertex.co.x) - .12) / .10))
            vertex.co.y += .035 * influence
            vertex.co.y = -.025 + (vertex.co.y + .025) * 1.12
            torso = min(1, max(0, (.20 - abs(vertex.co.x)) / .06))
            back = min(1, max(0, (vertex.co.y + .09) / .10))
            height = min(1, max(0, (vertex.co.z - .34) / .05)) * min(1, max(0, (.79 - vertex.co.z) / .05))
            vertex.co.y += .065 * torso * back * height
        obj.data.update()
    elif obj.name.startswith("TACTICAL_VEST"):
        for vertex in obj.data.vertices:
            vertex.co.x *= 1.045
            vertex.co.y = -.03 + (vertex.co.y + .03) * 1.12
        obj.data.update()

mask_report = []
for obj in bpy.context.scene.objects:
    if not obj.name.startswith("REFERENCE_BODY"):
        continue
    group = obj.vertex_groups.new(name="Visible_with_Hoodie")
    visible = []
    covered = []
    for vertex in obj.data.vertices:
        x, y, z = vertex.co
        # The tail sits behind the torso. Keep it visible with the outfit.
        is_tail = y > .125 and z < .52
        torso = abs(x) < .20 and .38 < z < .765 and not is_tail
        arm = abs(x) >= .20 and .43 < z < .745
        (covered if torso or arm else visible).append(vertex.index)
    group.add(visible, 1, "REPLACE")
    modifier = obj.modifiers.new("Hide covered body while hoodie is visible", "MASK")
    modifier.vertex_group = group.name
    mask_report.append({"object": obj.name, "covered_vertices": len(covered),
                        "visible_vertices": len(visible), "modifier": modifier.name,
                        "usage": "Disable this mask when the hoodie is removed."})

bpy.ops.wm.save_as_mainfile(filepath=str(root / "hoodie-vest-removable-prototype.blend"))
for obj in bpy.context.scene.objects:
    if not obj.name.startswith("HOODIE"):
        obj.hide_render = True
bpy.ops.wm.save_as_mainfile(filepath=str(root / "hoodie-original-openings-review.blend"))
(root / "body-mask-report.json").write_text(json.dumps(mask_report, indent=2))
print("PROTOTYPE_SAVED", mask_report)
