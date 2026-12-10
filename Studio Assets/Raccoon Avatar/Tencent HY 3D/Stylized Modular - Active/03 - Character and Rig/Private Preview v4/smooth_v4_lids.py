"""Fair only eyelid depth in the immutable first correction.

Keep topology, UVs, XZ coordinates, exact aperture states, and mouth geometry.
Sample the lid triangles against the eye ellipsoid before saving.
"""
import hashlib
import importlib.util
import json
import sys
from collections import defaultdict
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector


BUILD = Path(__file__).absolute().parent
ACTIVE = BUILD.parents[1]
SOURCE = BUILD / 'Raccoon - Face Proof Corrected.blend'
EXPECTED = 'fcd2adced14d84f8d531579dc9fae08f4e90e4b75891bc8fb924f73416e92d33'
TARGET = BUILD / 'Raccoon - Face Proof Corrected 02.blend'
REVIEW = ACTIVE / '05 - Review Previews' / 'Private Preview v4'
OUT = REVIEW / 'Corrections' / '02 - Lid Depth'
CLEARANCE = .00035
BLINKS = (0., .125, .25, .375, .5, .625, .75, .875, 1.)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def eye_front(point, center):
    q = 1 - ((point[0] - center[0]) / .0236) ** 2 - ((point[2] - center[2]) / .0236) ** 2
    return center[1] - .017464 * np.sqrt(q) if q > 0 else None


def harmonic_depth(points, movable, adjacency):
    ordered = sorted(movable)
    lookup = {v: i for i, v in enumerate(ordered)}
    matrix = np.eye(len(ordered), dtype=np.float64)
    rhs = np.zeros(len(ordered), dtype=np.float64)
    for v, row in lookup.items():
        neighbors = sorted(adjacency[v])
        lengths = [max(1e-7, np.linalg.norm((points[v] - points[n])[[0, 2]])) for n in neighbors]
        weights = np.array([1 / d for d in lengths], dtype=np.float64)
        weights /= weights.sum()
        for n, weight in zip(neighbors, weights):
            if n in lookup:
                matrix[row, lookup[n]] -= weight
            else:
                rhs[row] += weight * points[n, 1]
    result = points.copy()
    result[ordered, 1] = np.linalg.solve(matrix, rhs)
    return result


def triangle_samples(triangles):
    output = []
    for tri in triangles:
        # Include edge points and interior points. Corners are checked separately.
        for a in range(5):
            for b in range(5 - a):
                c = 4 - a - b
                output.append((tri, np.array((a, b, c), dtype=np.float64) / 4))
    return output


def constrain_depth(points, samples, movable, center):
    result = points.copy()
    for _ in range(12):
        worst = 0.
        for tri, weights in samples:
            p = np.sum(result[tri] * weights[:, None], axis=0)
            surface = eye_front(p, center)
            if surface is None:
                continue
            violation = p[1] - surface + CLEARANCE
            if violation > 1e-7:
                free = [n for n, v in enumerate(tri) if v in movable and weights[n] > 0]
                influence = sum(weights[n] for n in free)
                if not influence:
                    if violation > 2e-6:
                        raise RuntimeError('The preserved rim fails the eye clearance contract.')
                    continue
                correction = (violation + .00004) / influence
                for n in free:
                    result[tri[n], 1] -= correction
                worst = max(worst, violation)
        if worst <= 1e-7:
            break
    return result


def correct():
    if TARGET.exists():
        raise RuntimeError('This correction is frozen. Use a new versioned target.')
    if digest(SOURCE) != EXPECTED:
        raise RuntimeError('The first correction hash changed.')
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE), load_ui=False)
    body = bpy.data.objects['RaccoonBody']
    mesh = body.data
    original = {k.name: np.array([v.co[:] for v in k.data], dtype=np.float64) for k in mesh.shape_keys.key_blocks}
    states = {name: row.copy() for name, row in original.items()}
    mesh.calc_loop_triangles()
    reports = {}
    changed = set()
    for side in ('L', 'R'):
        rim = list(body['V4 eye rim ' + side])
        start = min(rim) - 5 * len(rim)
        movable = set(range(start, min(rim)))
        changed.update(movable)
        patch = set(range(start, max(rim) + 1))
        polygons = [p for p in mesh.polygons if any(v in patch for v in p.vertices)]
        polygon_ids = {p.index for p in polygons}
        triangles = [list(t.vertices) for t in mesh.loop_triangles if t.polygon_index in polygon_ids]
        adjacency = defaultdict(set)
        for p in polygons:
            for a, b in p.edge_keys:
                adjacency[a].add(b)
                adjacency[b].add(a)
        samples = triangle_samples(triangles)
        center = np.array(bpy.data.objects['RaccoonRig'].data.bones['Eye_' + side].head_local[:])
        neutral = constrain_depth(harmonic_depth(original['Basis'], movable, adjacency), samples, movable, center)
        full = constrain_depth(harmonic_depth(original['Blink_' + side], movable, adjacency), samples, movable, center)
        ids = sorted(movable)
        for name in states:
            states[name][ids] = neutral[ids]
        states['Blink_' + side][ids] = full[ids]
        arc = np.zeros(len(mesh.vertices), dtype=np.float64)
        # Keep the original nonlinear correction on the exact aperture rim.
        arc[rim] = original['Basis'][rim, 1] - original['BlinkArc_' + side][rim, 1]
        for _ in range(5):
            worst = 0.
            for blink in BLINKS[1:-1]:
                factor = 4 * blink * (1 - blink)
                posed = neutral * (1 - blink) + full * blink
                posed[:, 1] -= arc * factor
                for tri, weights in samples:
                    p = np.sum(posed[tri] * weights[:, None], axis=0)
                    surface = eye_front(p, center)
                    if surface is None:
                        continue
                    violation = p[1] - surface + CLEARANCE
                    if violation > 1e-7:
                        free = [n for n, v in enumerate(tri) if v in movable and weights[n] > 0]
                        influence = sum(weights[n] for n in free)
                        if not influence:
                            if violation > 2e-6:
                                raise RuntimeError('The preserved rim fails intermediate clearance.')
                            continue
                        adjustment = (violation + .00004) / (factor * influence)
                        for n in free:
                            arc[tri[n]] += adjustment
                        worst = max(worst, violation)
            if worst < 1e-7:
                break
        states['BlinkArc_' + side][ids] = neutral[ids]
        states['BlinkArc_' + side][ids, 1] -= arc[ids]
        minimums = {}
        for blink in BLINKS:
            posed = neutral * (1 - blink) + full * blink
            posed[:, 1] -= arc * (4 * blink * (1 - blink))
            distances = []
            for tri, weights in samples:
                p = np.sum(posed[tri] * weights[:, None], axis=0)
                surface = eye_front(p, center)
                if surface is not None:
                    distances.append(surface - p[1])
            minimums[str(blink)] = min(distances)
            if minimums[str(blink)] < CLEARANCE - 2e-6:
                raise RuntimeError('The new lid depth fails sampled triangle clearance.')
        reports[side] = {'movable_vertices': len(movable), 'triangle_samples_per_pose': len(samples),
                         'minimum_sampled_eye_clearance_m': minimums,
                         'max_neutral_depth_change_m': float(np.max(np.abs(neutral[ids, 1] - original['Basis'][ids, 1]))),
                         'max_closed_depth_change_m': float(np.max(np.abs(full[ids, 1] - original['Blink_' + side][ids, 1])))}
    unchanged = [i for i in range(len(mesh.vertices)) if i not in changed]
    for name, points in states.items():
        if not np.array_equal(points[unchanged], original[name][unchanged]):
            raise RuntimeError('A vertex outside the eyelid depth region changed.')
        if not np.array_equal(points[:, [0, 2]], original[name][:, [0, 2]]):
            raise RuntimeError('An XZ coordinate changed.')
        for entry, p in zip(mesh.shape_keys.key_blocks[name].data, points):
            entry.co = p
    for v, p in zip(mesh.vertices, states['Basis']):
        v.co = p
    for key in list(mesh.shape_keys.key_blocks)[1:]:
        key.value = 0.
    bpy.context.view_layer.update()
    body['V4 lid depth correction'] = 'Harmonic depth with sampled ellipsoid clearance. No XZ, rim, mouth, topology, or UV change.'
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(TARGET))
    if digest(SOURCE) != EXPECTED:
        raise RuntimeError('The immutable first correction changed.')
    report = {'source': str(SOURCE), 'source_sha256': EXPECTED, 'target': str(TARGET), 'target_sha256': digest(TARGET),
              'changed_vertices': len(changed), 'only_eye_band_depth_changed': True, 'original_body_and_rims_unchanged': True,
              'topology_uv_materials_and_mouth_unchanged': True, 'source_unchanged': True, 'eyes': reports}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'correction-report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print('LID_DEPTH_CORRECTION_SAVED ' + json.dumps(report), flush=True)


def render():
    spec = importlib.util.spec_from_file_location('v4_review', REVIEW / 'render_v4_audit.py')
    review = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(review)
    bpy.ops.wm.open_mainfile(filepath=str(TARGET), load_ui=False)
    review.neutral()
    review.bare()
    scene, gray = review.setup(True)
    scene.view_layers[0].material_override = gray
    scene.camera = bpy.data.objects['V4 camera three-quarter']
    report = {'source': str(TARGET), 'source_sha256': digest(TARGET), 'contract': review.CONTRACT,
              'render_preset': 'proof-720-8', 'renders': []}
    for name, value in (('gray-neutral', 0.), ('gray-half-blink', .5), ('gray-full-blink', 1.)):
        review.neutral()
        review.set_shapes({'Blink_L': value, 'Blink_R': value})
        path = OUT / (name + '.png')
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        report['renders'].append({'file': path.name, 'sha256': digest(path), 'blink': value})
        (OUT / 'render-manifest.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    report['source_unchanged'] = digest(TARGET) == report['source_sha256']
    (OUT / 'render-manifest.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')


def verify():
    report = json.loads((OUT / 'render-manifest.json').read_text(encoding='utf-8'))
    if digest(TARGET) != report['source_sha256'] or not report['source_unchanged']:
        raise RuntimeError('The frozen correction changed.')
    if len(report['renders']) != 3:
        raise RuntimeError('The gray proof is incomplete.')
    for item in report['renders']:
        if digest(OUT / item['file']) != item['sha256']:
            raise RuntimeError('A gray proof image changed.')
    print('VERIFIED_THREE_GRAY_PROOFS ' + report['source_sha256'], flush=True)


if __name__ == '__main__':
    if '--verify-only' in sys.argv:
        verify()
    else:
        if '--render-only' not in sys.argv:
            correct()
        if '--render' in sys.argv or '--render-only' in sys.argv:
            render()
