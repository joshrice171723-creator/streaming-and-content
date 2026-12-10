"""Read the V1 source without saving a Blender file."""
import json
from pathlib import Path

import bpy

BUILD = Path(__file__).absolute().parent
ACTIVE = BUILD.parents[1]
SOURCE = ACTIVE / '03 - Character and Rig' / 'Private Preview v1' / 'Raccoon - Dressed Master.blend'
bpy.ops.wm.open_mainfile(filepath=str(SOURCE))
body = bpy.data.objects['RaccoonBody']
rig = bpy.data.objects['RaccoonRig']
mask = json.loads((ACTIVE / '04 - Wardrobe and Props' / 'Wardrobe - Final Fit' / 'garment-body-coverage.json').read_text(encoding='utf-8-sig'))
protected = set().union(*mask['garments'].values())
mesh = body.data
report = {
    'source': str(SOURCE),
    'body_vertices': len(mesh.vertices),
    'body_faces': len(mesh.polygons),
    'matrix': [list(row) for row in body.matrix_world],
    'protected_count': len(protected),
    'protected_z_max': max(mesh.vertices[i].co.z for i in protected),
    'bones': [{'name': b.name, 'head': list(b.head_local), 'tail': list(b.tail_local)} for b in rig.data.bones],
    'shape_keys': [(key.name, key.value) for key in mesh.shape_keys.key_blocks],
    'objects': [{'name': o.name, 'type': o.type, 'vertices': len(o.data.vertices) if o.type == 'MESH' else None} for o in bpy.context.scene.objects],
    'body_materials': [m.name for m in mesh.materials],
    'images': [{'name': im.name, 'size': list(im.size), 'packed': bool(im.packed_file)} for im in bpy.data.images],
}
def boundary_report(test):
    removed = [p for p in mesh.polygons if test(p.center)]
    edge_use = {}
    for p in removed:
        for edge in p.edge_keys:
            key = tuple(sorted(edge))
            edge_use[key] = edge_use.get(key, 0) + 1
    edges = [e for e, count in edge_use.items() if count == 1]
    neighbors = {}
    for a, b in edges:
        neighbors.setdefault(a, []).append(b)
        neighbors.setdefault(b, []).append(a)
    components = []
    todo = set(neighbors)
    while todo:
        pending = [next(iter(todo))]
        found = set()
        while pending:
            v = pending.pop()
            if v in found:
                continue
            found.add(v)
            pending.extend(neighbors[v])
        todo -= found
        components.append({'vertices': len(found), 'degrees': sorted(set(len(neighbors[v]) for v in found)), 'bounds': [[min(mesh.vertices[v].co[i] for v in found), max(mesh.vertices[v].co[i] for v in found)] for i in range(3)]})
    return {'removed_faces': len(removed), 'boundaries': components}
report['patch_dry_runs'] = {}
for side, sign in [('L', 1), ('R', -1)]:
    report['patch_dry_runs']['eye_' + side] = boundary_report(lambda p: p.y < -.114 and ((p.x - (.0003 + sign * .0561)) / .036) ** 2 + ((p.z - .902) / .032) ** 2 < 1)
report['patch_dry_runs']['mouth'] = boundary_report(lambda p: p.y < -.14 and (p.x / .071) ** 2 + ((p.z - (.800 + .017 * (abs(p.x) / .059) ** 1.63)) / .018) ** 2 < 1)
(BUILD / 'v1-source-inspection.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
print(json.dumps(report, indent=2), flush=True)
