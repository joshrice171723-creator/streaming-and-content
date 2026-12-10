"""Correct annulus correspondence in the frozen V4 face proof.

Keep every original body vertex, aperture rim, mouth rim, and cavity state.
Change only the appended skin bands and their coarse transition faces.
"""
import argparse
import hashlib
import importlib.util
import json
import math
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import bpy
from mathutils import Vector, geometry


BUILD = Path(__file__).absolute().parent
ACTIVE = BUILD.parents[1]
SOURCE = BUILD / 'Raccoon - Face Proof.blend'
TARGET = BUILD / 'Raccoon - Face Proof Corrected.blend'
EXPECTED = '630e52ba515dbfafb8cb75d8915451d054bb44e05d325417889a82c799d8e24c'
REVIEW = ACTIVE / '05 - Review Previews' / 'Private Preview v4'
OUT = REVIEW / 'Corrections'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def seam(x):
    return .8005 + .0148 * (abs(x) / .060) ** 1.65 + .0012 * x / .060


def cross(a, b):
    return a.x * b.y - a.y * b.x


def inside(point, polygon):
    result = False
    for a, b in zip(polygon, polygon[1:] + polygon[:1]):
        if (a.y > point.y) != (b.y > point.y):
            if point.x < (b.x - a.x) * (point.y - a.y) / (b.y - a.y) + a.x:
                result = not result
    return result


def boundary(mesh, indices, project):
    patch_faces = [p for p in mesh.polygons if any(i in indices for i in p.vertices)]
    edges = Counter(tuple(sorted(e)) for p in patch_faces for e in p.edge_keys)
    outer_edges = [e for e, n in edges.items() if n == 1 and all(i < 8581 for i in e)]
    neighbors = defaultdict(list)
    for a, b in outer_edges:
        neighbors[a].append(b)
        neighbors[b].append(a)
    if not neighbors or any(len(v) != 2 for v in neighbors.values()):
        raise RuntimeError('The source patch has no single coarse boundary.')
    loop, previous, current = [], None, min(neighbors)
    while not loop or current != loop[0]:
        loop.append(current)
        following = next(i for i in neighbors[current] if i != previous)
        previous, current = current, following
        if len(loop) > len(neighbors):
            raise RuntimeError('The coarse boundary did not close.')
    if len(loop) != len(neighbors):
        raise RuntimeError('The coarse boundary has multiple loops.')
    p = [project(mesh.vertices[i].co) for i in loop]
    if sum(cross(a, b) for a, b in zip(p, p[1:] + p[:1])) < 0:
        loop.reverse()
    return loop, {p.index for p in patch_faces}


def ray_sample(loop, basis, project, center, inner):
    direction = project(inner) - center
    hits = []
    for a, b in zip(loop, loop[1:] + loop[:1]):
        start, end = project(basis[a]), project(basis[b])
        edge = end - start
        denominator = cross(direction, edge)
        if abs(denominator) < 1e-13:
            continue
        offset = start - center
        distance = cross(offset, edge) / denominator
        amount = cross(offset, direction) / denominator
        if distance > 1.00001 and -.000001 <= amount <= 1.000001:
            hits.append((distance, a, b, min(1., max(0., amount))))
    if not hits:
        raise RuntimeError('The preserved aperture lies outside its coarse boundary.')
    _, a, b, amount = min(hits)
    return a, b, amount


def annulus_faces(outer, inner, basis, project):
    ids = outer + inner
    points = [project(basis[i]) for i in ids]
    n = len(outer)
    constraints = [(i, (i + 1) % n) for i in range(n)]
    constraints += [(n + i, n + (i + 1) % len(inner)) for i in range(len(inner))]
    result = geometry.delaunay_2d_cdt(points, constraints, [], 0, 1e-9, True)
    vertices, _, triangles, origins, _, _ = result
    remap = []
    for point, original in zip(vertices, origins):
        if not original:
            crossings = []
            for edge_index, (a, b) in enumerate(constraints):
                for c, d in constraints[edge_index + 1:]:
                    if len({a, b, c, d}) < 4:
                        continue
                    e, f = points[b] - points[a], points[d] - points[c]
                    denominator = cross(e, f)
                    if abs(denominator) < 1e-13:
                        continue
                    t = cross(points[c] - points[a], f) / denominator
                    u = cross(points[c] - points[a], e) / denominator
                    if 1e-7 < t < 1 - 1e-7 and 1e-7 < u < 1 - 1e-7:
                        crossings.append([ids[a], ids[b], ids[c], ids[d]])
            raise RuntimeError('Crossing constraints: ' + str(crossings) + '; point ' + str(tuple(point)))
        remap.append(ids[original[0]])
    output = []
    outer_poly, inner_poly = points[:n], points[n:]
    for tri in triangles:
        centroid = sum((vertices[i] for i in tri), Vector((0., 0.))) / len(tri)
        if inside(centroid, outer_poly) and not inside(centroid, inner_poly):
            face = [remap[i] for i in tri]
            projected = [project(basis[i]) for i in face]
            if sum(cross(a, b) for a, b in zip(projected, projected[1:] + projected[:1])) < 0:
                face.reverse()
            output.append(face)
    if not output:
        raise RuntimeError('The constrained skin annulus is empty.')
    return output


def eye_surface(p, center):
    radial = 1 - ((p.x - center.x) / .0236) ** 2 - ((p.z - center.z) / .0236) ** 2
    return center.y - .017464 * math.sqrt(radial) if radial > 0 else None


def correct():
    if TARGET.exists():
        raise RuntimeError('This correction is frozen. Use a new versioned target.')
    if digest(SOURCE) != EXPECTED:
        raise RuntimeError('The frozen candidate hash changed.')
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE), load_ui=False)
    body = bpy.data.objects['RaccoonBody']
    old = body.data
    key_data = old.shape_keys
    states = {k.name: [v.co.copy() for v in k.data] for k in key_data.key_blocks}
    original = {name: [p.copy() for p in row] for name, row in states.items()}
    basis = states['Basis']
    weights = [{g.group: g.weight for g in v.groups} for v in old.vertices]
    group_names = [g.name for g in body.vertex_groups]
    removed, replacement, sections = set(), [], {}
    project_eye = lambda p: Vector((p.x, p.z))
    for side in ('L', 'R'):
        rim = list(body['V4 eye rim ' + side])
        count, rows = len(rim), 6
        start = min(rim) - (rows - 1) * count
        indices = set(range(start, max(rim) + 1))
        outer, old_faces = boundary(old, indices, project_eye)
        removed.update(old_faces)
        center = bpy.data.objects['RaccoonRig'].data.bones['Eye_' + side].head_local.copy()
        for column, rim_id in enumerate(rim):
            a, b, amount = ray_sample(outer, original['Basis'], project_eye,
                                      Vector((center.x, center.z)), original['Basis'][rim_id])
            anchor = original['Basis'][a].lerp(original['Basis'][b], amount)
            for row in range(rows - 1):
                t = (.42, .55, .68, .81, .91)[row]
                i = start + row * count + column
                inner = original['Basis'][rim_id]
                point = anchor.lerp(inner, t)
                # The XZ map stays linear and cannot acquire cubic foldovers.
                blend = t * t * (3 - 2 * t)
                point.y = anchor.y * (1 - blend) + inner.y * blend
                surface = eye_surface(point, center)
                if surface is not None:
                    point.y = min(point.y, surface - .00065)
                closed_rim = original['Blink_' + side][rim_id]
                closed = anchor.lerp(closed_rim, t)
                closed.y = anchor.y * (1 - blend) + closed_rim.y * blend
                closure_weight = max(0., (t - .42) / .58)
                closure_weight = closure_weight * closure_weight * (3 - 2 * closure_weight)
                closed = point.lerp(closed, closure_weight)
                surface = eye_surface(closed, center)
                if surface is not None:
                    closed.y = min(closed.y, surface - .0010)
                for name, positions in states.items():
                    positions[i] = point + (original[name][i] - original['Basis'][i])
                states['Basis'][i] = point
                states['Blink_' + side][i] = closed
                arc = 0.
                for blink in (.125, .25, .375, .5, .625, .75, .875):
                    check = point.lerp(closed, blink)
                    surface = eye_surface(check, center)
                    if surface is not None:
                        arc = max(arc, (check.y - surface + .0008) / (4 * blink * (1 - blink)))
                states['BlinkArc_' + side][i] = point + Vector((0., -max(0., arc), 0.))
                # Other face controls have zero differential on this skin band.
                for name in states:
                    if name not in ('Basis', 'Blink_' + side, 'BlinkArc_' + side):
                        states[name][i] = point.copy()
        first = list(range(start, start + count))
        new_faces = annulus_faces(outer, first, basis, project_eye)
        for row in range(rows - 1):
            for column in range(count):
                a = start + row * count + column
                b = start + row * count + (column + 1) % count
                new_faces.append([a, b, b + count, a + count])
        sections['eye_' + side] = {'indices': indices, 'faces': new_faces, 'outer': outer}
        replacement.extend((face, 0, 'eye') for face in new_faces)

    # Use the same correspondence repair below the muzzle. Keep the lip and bowl.
    mouth_rim = list(body['V4 mouth rim'])
    count, rows = len(mouth_rim), 7
    start = min(mouth_rim) - (rows - 1) * count
    indices = set(range(start, max(mouth_rim) + 1))
    project_mouth = lambda p: Vector((p.x, p.z - seam(p.x)))
    outer, old_faces = boundary(old, indices, project_mouth)
    # Boundary() also sees the cavity through the shared rim. Retain those faces.
    old_faces = {p for p in old_faces if all(i <= max(mouth_rim) for i in old.polygons[p].vertices)}
    removed.update(old_faces)
    for column, rim_id in enumerate(mouth_rim):
        a, b, amount = ray_sample(outer, original['Basis'], project_mouth,
                                  Vector((0., 0.)), original['Basis'][rim_id])
        for row in range(rows - 1):
            t = (.36, .49, .62, .75, .86, .95)[row]
            i = start + row * count + column
            for name, positions in states.items():
                anchor = original[name][a].lerp(original[name][b], amount)
                inner = original[name][rim_id]
                p2 = project_mouth(anchor).lerp(project_mouth(inner), t)
                positions[i] = Vector((p2.x, anchor.y * (1 - t) + inner.y * t - .0018 * math.sin(math.pi * t),
                                       seam(p2.x) + p2.y))
    first = list(range(start, start + count))
    new_faces = annulus_faces(outer, first, basis, project_mouth)
    lip_index = next(i for i, m in enumerate(old.materials) if m and m.name.startswith('V4 lip'))
    replacement.extend((face, 0, 'mouth') for face in new_faces)
    for row in range(rows - 1):
        for column in range(count):
            a = start + row * count + column
            b = start + row * count + (column + 1) % count
            face = [a, b, b + count, a + count]
            new_faces.append(face)
            replacement.append((face, lip_index if row == rows - 2 else 0, 'mouth'))
    sections['mouth_skin'] = {'indices': indices, 'faces': new_faces, 'outer': outer}

    # Keep source UVs and corner colors on untouched polygons.
    uv_names = [layer.name for layer in old.uv_layers]
    color_specs = [(layer.name, layer.data_type, layer.domain) for layer in old.color_attributes]
    vertex_uv = {name: {} for name in uv_names}
    vertex_color = {name: {} for name, _, _ in color_specs}
    for face in old.polygons:
        if face.index not in removed:
            continue
        for loop in face.loop_indices:
            i = old.loops[loop].vertex_index
            for name in uv_names:
                vertex_uv[name].setdefault(i, old.uv_layers[name].data[loop].uv.copy())
            for name, _, domain in color_specs:
                value = old.color_attributes[name].data[loop if domain == 'CORNER' else i].color[:]
                vertex_color[name].setdefault(i, value)
    face_data = []
    for face in old.polygons:
        if face.index not in removed:
            face_data.append((list(face.vertices), face.material_index, face.index))
    face_data.extend((face, material, None) for face, material, _ in replacement)
    mesh = bpy.data.meshes.new('V4 corrected monotone face transitions')
    mesh.from_pydata(basis, [], [face for face, _, _ in face_data])
    mesh.update()
    for mat in old.materials:
        mesh.materials.append(mat)
    for name in uv_names:
        mesh.uv_layers.new(name=name)
    for name, kind, domain in color_specs:
        mesh.color_attributes.new(name=name, type=kind, domain=domain)
    for face, (_, mat, source_index) in zip(mesh.polygons, face_data):
        face.material_index = mat
        face.use_smooth = True
        source_loops = list(old.polygons[source_index].loop_indices) if source_index is not None else None
        for n, loop in enumerate(face.loop_indices):
            i = mesh.loops[loop].vertex_index
            for name in uv_names:
                mesh.uv_layers[name].data[loop].uv = (old.uv_layers[name].data[source_loops[n]].uv
                    if source_loops is not None else vertex_uv[name][i])
            for name, _, domain in color_specs:
                if domain == 'CORNER':
                    color = old.color_attributes[name].data[source_loops[n]].color if source_loops is not None else vertex_color[name][i]
                    mesh.color_attributes[name].data[loop].color = color
    for name, _, domain in color_specs:
        if domain == 'POINT':
            for i, item in enumerate(mesh.color_attributes[name].data):
                item.color = old.color_attributes[name].data[i].color
    body.data = mesh
    for group in list(body.vertex_groups):
        body.vertex_groups.remove(group)
    for name in group_names:
        body.vertex_groups.new(name=name)
    for i, row in enumerate(weights):
        for group, weight in row.items():
            body.vertex_groups[group].add([i], weight, 'REPLACE')
    for name, positions in states.items():
        key = body.shape_key_add(name=name)
        for entry, p in zip(key.data, positions):
            entry.co = p
        key.value = 0.
    for side in ('L', 'R'):
        driver = mesh.shape_keys.key_blocks['BlinkArc_' + side].driver_add('value').driver
        driver.expression = '4*b*(1-b)'
        variable = driver.variables.new()
        variable.name = 'b'
        variable.targets[0].id_type = 'KEY'
        variable.targets[0].id = mesh.shape_keys
        variable.targets[0].data_path = 'key_blocks["Blink_' + side + '"].value'
    bpy.context.view_layer.update()

    report = {'source': str(SOURCE), 'source_sha256': EXPECTED, 'started_utc': datetime.now(timezone.utc).isoformat(),
              'method': 'True radial correspondence. Constrained coarse annuli. Linear XZ and fair depth. Rim states retained.',
              'vertex_count': len(mesh.vertices), 'original_prefix_preserved': True, 'rim_states_preserved': True,
              'removed_faces': len(removed), 'replacement_faces': len(replacement), 'geometry_checks': {}}
    for name in states:
        if any((states[name][i] - original[name][i]).length > 1e-8 for i in range(8581)):
            raise RuntimeError('An original body coordinate or shape state changed.')
        for rim in (mouth_rim, list(body['V4 eye rim L']), list(body['V4 eye rim R'])):
            if any((states[name][i] - original[name][i]).length > 1e-8 for i in rim):
                raise RuntimeError('An aperture or shared lip rim changed.')
        if any((states[name][i] - original[name][i]).length > 1e-8 for i in range(max(mouth_rim) + 1, len(basis))):
            raise RuntimeError('A mouth cavity state changed.')
    for side in ('L', 'R'):
        section = sections['eye_' + side]
        for blink in (0., .25, .5, .75, 1.):
            points = [p.copy() for p in basis]
            for i in section['indices']:
                points[i] += (states['Blink_' + side][i] - basis[i]) * blink
                points[i] += (states['BlinkArc_' + side][i] - basis[i]) * (4 * blink * (1 - blink))
            inverted = sum(sum(cross(project_eye(points[a]), project_eye(points[b]))
                               for a, b in zip(face, face[1:] + face[:1])) < -1e-11 for face in section['faces'])
            report['geometry_checks'][side + '_blink_' + str(blink)] = {'projected_foldovers': inverted}
            if inverted:
                raise RuntimeError('Eye projected foldovers: ' + side + ' blink=' + str(blink) + ' count=' + str(inverted))
    mask = json.loads((ACTIVE / '04 - Wardrobe and Props' / 'Wardrobe - Final Fit' / 'garment-body-coverage.json').read_text(encoding='utf-8-sig'))
    protected = set().union(*mask['garments'].values())
    error = max((mesh.vertices[i].co - Vector(mask['coordinates'][str(i)])).length for i in protected)
    report['wardrobe_points'] = len(protected)
    report['wardrobe_error_m'] = error
    report['bones'] = len(bpy.data.objects['RaccoonRig'].data.bones)
    if error > .000004 or report['bones'] != 25:
        raise RuntimeError('Wardrobe or skeleton contract failed.')
    body['V4 correction'] = 'Monotone eye and muzzle skin transitions. Aperture, lip, cavity, and original prefix retained.'
    if old.users == 0:
        bpy.data.meshes.remove(old)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(TARGET))
    if digest(SOURCE) != EXPECTED:
        raise RuntimeError('The frozen proof changed during correction.')
    report['target'] = str(TARGET)
    report['target_sha256'] = digest(TARGET)
    report['source_unchanged'] = True
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'correction-report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print('CORRECTED_FACE_SAVED ' + json.dumps(report), flush=True)
    return report


def render():
    spec = importlib.util.spec_from_file_location('v4_review', REVIEW / 'render_v4_audit.py')
    review = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(review)
    bpy.ops.wm.open_mainfile(filepath=str(TARGET), load_ui=False)
    review.neutral()
    review.bare()
    scene, gray = review.setup(False)
    fixtures = [('neutral-front', 'front', {}, False),
                ('neutral-three-quarter', 'three-quarter', {}, False),
                ('gray-three-quarter', 'three-quarter', {}, True),
                ('blink-half', 'front', {'Blink_L': .5, 'Blink_R': .5}, False),
                ('blink-full', 'front', {'Blink_L': 1., 'Blink_R': 1.}, False),
                ('gray-blink-full', 'front', {'Blink_L': 1., 'Blink_R': 1.}, True),
                ('jaw-full', 'three-quarter', {'JawOpen': 1.}, False)]
    report = {'source': str(TARGET), 'source_sha256': digest(TARGET), 'contract': review.CONTRACT, 'renders': []}
    for name, camera, values, gray_on in fixtures:
        review.neutral()
        applied, missing = review.set_shapes(values)
        if missing:
            raise RuntimeError('Missing face controls: ' + str(missing))
        scene.camera = bpy.data.objects['V4 camera ' + camera]
        scene.view_layers[0].material_override = gray if gray_on else None
        path = OUT / (name + '.png')
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        report['renders'].append({'file': name + '.png', 'sha256': digest(path), 'camera': camera,
                                  'gray_override': gray_on, 'requested_values': applied,
                                  'evaluated_values': {k.name: k.value for k in bpy.data.objects['RaccoonBody'].data.shape_keys.key_blocks}})
        (OUT / 'render-manifest.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    report['source_unchanged'] = digest(TARGET) == report['source_sha256']
    (OUT / 'render-manifest.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--render', action='store_true')
    parser.add_argument('--render-only', action='store_true')
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
    if not args.render_only:
        correct()
    if args.render or args.render_only:
        render()
