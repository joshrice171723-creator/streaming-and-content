"""Inspect the frozen face proof without saving it."""
import json
from pathlib import Path
import bpy

root = Path(__file__).absolute().parent
bpy.ops.wm.open_mainfile(filepath=str(root / 'Raccoon - Face Proof.blend'))
body = bpy.data.objects['RaccoonBody']
mesh = body.data
report = {}
for side, lo, hi in [('L', 8581, 8965), ('R', 8965, 9349), ('mouth', 9349, 10230)]:
    faces = [p for p in mesh.polygons if any(lo <= i < hi for i in p.vertices)]
    reverse = [p for p in faces if p.normal.y > .05]
    report[side] = {'faces': len(faces), 'back_facing': len(reverse), 'back_faces': [{'face': p.index, 'vertices': list(p.vertices), 'center': list(p.center), 'normal': list(p.normal)} for p in reverse[:40]], 'y_normals': [min(p.normal.y for p in faces), max(p.normal.y for p in faces)]}
report['body_shader_links'] = [(l.from_node.name, l.from_socket.name, l.to_node.name, l.to_socket.name) for l in mesh.materials[0].node_tree.links]
report['new_eye_colors'] = [(i, list(mesh.color_attributes['V4 local face tint'].data[i].color)) for p in mesh.polygons if 8901 in p.vertices for i in p.loop_indices]
(root / 'candidate-02-patch-diagnostic.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
print(json.dumps(report, indent=2))
