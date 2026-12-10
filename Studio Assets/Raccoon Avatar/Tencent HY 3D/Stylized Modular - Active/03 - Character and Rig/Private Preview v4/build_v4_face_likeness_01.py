"""Revise Candidate 04 geometry. Keep maps, UVs, gear, and the shared rig.

Use a new immutable output. Fair the wider lids against the gaze envelope.
Apply each muzzle displacement to every stored facial shape state.
"""
import argparse
import hashlib
import importlib.util
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import bpy
import numpy as np
from mathutils import Quaternion, Vector


BUILD = Path(__file__).absolute().parent
ACTIVE = BUILD.parents[1]
SOURCE = BUILD / 'Raccoon - Face Proof Corrected 02.blend'
EXPECTED = 'e4474da4282427bc19ec1324b75847c88bbff8eda070590bec43e3e057177917'
TARGET = BUILD / 'Raccoon - Face Proof Likeness 01.blend'
REVIEW = ACTIVE / '05 - Review Previews' / 'Private Preview v4'
OUT = REVIEW / 'Likeness 01 - Draft'
EYE_RADII = np.array((.0280, .017464, .0270))
EYE_SEAT = .0035
GAZE_ANGLES = (-15., -7.5, 0., 7.5, 15.)
BLINKS = (0., .125, .25, .375, .5, .625, .75, .875, 1.)
CLEARANCE = .00055


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def smooth(low, high, value):
    t = np.clip((value - low) / (high - low), 0., 1.)
    return t * t * (3 - 2 * t)


def immutable_signature(obj):
    result = {'matrix': [list(r) for r in obj.matrix_world],
              'parent': obj.parent.name if obj.parent else None,
              'parent_type': obj.parent_type, 'parent_bone': obj.parent_bone,
              'modifiers': [(m.name, m.type, m.object.name if m.type == 'ARMATURE' and m.object else None) for m in obj.modifiers]}
    if obj.type == 'MESH':
        result['vertices'] = hashlib.sha256(np.array([v.co[:] for v in obj.data.vertices], dtype=np.float32).tobytes()).hexdigest()
        result['weights'] = hashlib.sha256(str([[(g.group, g.weight) for g in v.groups] for v in obj.data.vertices]).encode()).hexdigest()
    return result


def eye_front(points, bone_center):
    """Return the nearest front surface over the approved gaze travel."""
    output = np.full(len(points), np.inf)
    rx, ry, rz = EYE_RADII
    for degrees in GAZE_ANGLES:
        angle = math.radians(degrees)
        c, s = math.cos(angle), math.sin(angle)
        center = bone_center + np.array((-s * EYE_SEAT, c * EYE_SEAT, 0.))
        dx, dz = points[:, 0] - center[0], points[:, 2] - center[2]
        a = s*s/(rx*rx) + c*c/(ry*ry)
        b = 2*dx*c*s*(1/(rx*rx)-1/(ry*ry))
        cc = dx*dx*(c*c/(rx*rx)+s*s/(ry*ry)) + dz*dz/(rz*rz) - 1
        discriminant = b*b - 4*a*cc
        valid = discriminant >= 0
        front = center[1] + (-b - np.sqrt(np.maximum(0., discriminant))) / (2*a)
        output[valid] = np.minimum(output[valid], front[valid])
    return output


def harmonic(points, movable, adjacency):
    ids = sorted(movable)
    lookup = {v: i for i, v in enumerate(ids)}
    matrix, rhs = np.eye(len(ids)), np.zeros(len(ids))
    for v, row in lookup.items():
        neighbors = sorted(adjacency[v])
        lengths = np.linalg.norm((points[neighbors] - points[v])[:, [0, 2]], axis=1)
        weights = 1 / np.maximum(1e-7, lengths)
        weights /= weights.sum()
        for n, weight in zip(neighbors, weights):
            if n in lookup:
                matrix[row, lookup[n]] -= weight
            else:
                rhs[row] += weight * points[n, 1]
    result = points.copy()
    result[ids, 1] = np.linalg.solve(matrix, rhs)
    return result


def sample_table(triangles):
    barycentric = []
    for a in range(6):
        for b in range(6-a):
            barycentric.append((a/5, b/5, (5-a-b)/5))
    tri = np.repeat(np.array(triangles, dtype=np.int64), len(barycentric), axis=0)
    weights = np.tile(np.array(barycentric), (len(triangles), 1))
    return tri, weights


def constrain(points, triangles, weights, movable, center, clearance=CLEARANCE):
    result = points.copy()
    free = np.array([i in movable for i in range(len(points))])
    influence = np.sum(weights * free[triangles], axis=1)
    for _ in range(18):
        samples = np.sum(result[triangles] * weights[:, :, None], axis=1)
        surface = eye_front(samples, center)
        violation = samples[:, 1] - surface + clearance
        impossible = (violation > 3e-6) & (influence < 1e-8)
        if np.any(impossible):
            raise RuntimeError('A fixed eye boundary does not clear the gaze envelope.')
        needed = np.where(np.isfinite(surface), np.maximum(0., violation + .000025) / np.maximum(1e-8, influence), 0.)
        shift = np.zeros(len(points))
        for column in range(3):
            np.maximum.at(shift, triangles[:, column], needed * free[triangles[:, column]] * (weights[:, column] > 0))
        result[:, 1] -= shift
        if np.max(np.where(np.isfinite(surface), violation, 0.)) <= 1e-7:
            break
    samples = np.sum(result[triangles] * weights[:, :, None], axis=1)
    surface = eye_front(samples, center)
    valid = np.isfinite(surface)
    minimum = float(np.min(surface[valid] - samples[valid, 1]))
    if minimum < clearance - 3e-6:
        raise RuntimeError('Eye triangle clearance did not converge: ' + str(minimum))
    return result, minimum


def muzzle_offsets(points):
    x, y, z = points.T
    ax = np.abs(x - .0003)
    front = 1 - smooth(-.235, -.145, y)
    height = smooth(.758, .783, z) * (1 - smooth(.865, .901, z))
    width = 1 - smooth(.072, .118, ax)
    mask = front * height * width
    pair = np.exp(-((ax-.036)/.027)**2 - ((z-.829)/.026)**2) * mask
    result = np.zeros_like(points)
    result[:, 0] = np.sign(x-.0003) * .0055 * pair
    result[:, 1] = .017 * mask - .0038 * pair
    result[:, 2] = .0030 * np.clip((z-.828)/.024, -1., 1.) * pair
    return result


def reshape_eyeball(obj, center):
    original = np.array([v.co[:] for v in obj.data.vertices])
    radius = .0236
    for v, p in zip(obj.data.vertices, original):
        d = p - center
        angle = math.acos(float(np.clip(-d[1]/.017464, -1., 1.)))
        phi = math.atan2(d[2], d[0])
        # Increase iris area while keeping a restrained pupil size.
        iris_scale = 1.03 + .09 * float(smooth(.235, .40, angle))
        globe_scale = (EYE_RADII[0] + EYE_RADII[2]) / (2 * radius)
        physical_scale = iris_scale * (1 - float(smooth(.455, .74, angle))) + globe_scale * float(smooth(.455, .74, angle))
        if angle < math.pi/2:
            new_angle = math.asin(min(.999999, radius * math.sin(angle) * physical_scale / ((EYE_RADII[0]+EYE_RADII[2])/2)))
        else:
            new_angle = angle
        point = center + np.array((EYE_RADII[0]*math.sin(new_angle)*math.cos(phi),
                                   EYE_SEAT-EYE_RADII[1]*math.cos(new_angle),
                                   EYE_RADII[2]*math.sin(new_angle)*math.sin(phi)))
        v.co = point
    obj.data.update()
    return float(np.max(np.linalg.norm(np.array([v.co[:] for v in obj.data.vertices])-original, axis=1)))


def build():
    if TARGET.exists():
        raise RuntimeError('The likeness candidate exists. Use a new versioned target.')
    if digest(SOURCE) != EXPECTED:
        raise RuntimeError('Candidate 04 source hash changed.')
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE), load_ui=False)
    body, rig = bpy.data.objects['RaccoonBody'], bpy.data.objects['RaccoonRig']
    mesh = body.data
    original = {key.name: np.array([v.co[:] for v in key.data]) for key in mesh.shape_keys.key_blocks}
    states = {name: p.copy() for name, p in original.items()}
    original_bones = [(b.name, list(b.head_local), list(b.tail_local), b.parent.name if b.parent else None) for b in rig.data.bones]
    unchanged_objects = {obj.name: immutable_signature(obj) for obj in bpy.context.scene.objects if obj.name not in ('RaccoonBody', 'Eyeball_L', 'Eyeball_R', 'Nose', 'Whiskers')}
    uv_hash = hashlib.sha256(str([[tuple(i.uv) for i in layer.data] for layer in mesh.uv_layers]).encode()).hexdigest()
    topology_hash = hashlib.sha256(str([tuple(p.vertices) for p in mesh.polygons]).encode()).hexdigest()
    mask = json.loads((ACTIVE/'04 - Wardrobe and Props'/'Wardrobe - Final Fit'/'garment-body-coverage.json').read_text(encoding='utf-8-sig'))
    protected = sorted(set().union(*mask['garments'].values()))
    offsets = muzzle_offsets(original['Basis'])
    offsets[protected] = 0.
    for name in states:
        states[name] += offsets
    reports = {}
    mesh.calc_loop_triangles()
    for side in ('L', 'R'):
        center = np.array(rig.data.bones['Eye_'+side].head_local[:])
        rim = list(body['V4 eye rim '+side])
        count = len(rim)
        start = min(rim)-5*count
        patch = set(range(start, max(rim)+1))
        bands = set(range(start, min(rim)))
        polygons = [p for p in mesh.polygons if any(i in patch for i in p.vertices)]
        polygon_ids = {p.index for p in polygons}
        triangles = [list(t.vertices) for t in mesh.loop_triangles if t.polygon_index in polygon_ids]
        tri, weights = sample_table(triangles)
        adjacency = defaultdict(set)
        for p in polygons:
            for a, b in p.edge_keys:
                adjacency[a].add(b)
                adjacency[b].add(a)
        neutral, full = states['Basis'].copy(), states['Blink_'+side].copy()
        for column, rim_id in enumerate(rim):
            old = original['Basis'][rim_id]
            target = old.copy()
            target[0] = center[0] + (old[0]-center[0]) * (52/44)
            target[2] = center[2] + (old[2]-center[2]) * (36/29.2) - .001
            target[1] = eye_front(target[None, :], center)[0] - .0012
            closed = original['Blink_'+side][rim_id].copy()
            closed[0] = target[0]
            closed[2] -= .001
            closed[1] = center[1] + EYE_SEAT - .0198 + .0023 * ((closed[0]-center[0])/.026)**2
            closed[1] = min(closed[1], eye_front(closed[None, :], center)[0]-.0012)
            first_id = start+column
            first_neutral = original['Basis'][first_id]
            first_closed = original['Blink_'+side][first_id]
            for row, fraction in enumerate((0., .24, .48, .72, .89, 1.)):
                i = start+row*count+column
                neutral[i] = first_neutral*(1-fraction)+target*fraction
                full[i] = first_closed*(1-fraction)+closed*fraction
        neutral, neutral_clearance = constrain(harmonic(neutral, bands, adjacency), tri, weights, bands, center)
        full, full_clearance = constrain(harmonic(full, bands, adjacency), tri, weights, bands, center)
        arc = np.zeros(len(mesh.vertices))
        free_arc = np.array([i in patch for i in range(len(mesh.vertices))])
        influence = np.sum(weights * free_arc[tri], axis=1)
        for _ in range(6):
            maximum = 0.
            for blink in BLINKS[1:-1]:
                factor = 4*blink*(1-blink)
                posed = neutral*(1-blink)+full*blink
                posed[:, 1] -= arc*factor
                samples = np.sum(posed[tri]*weights[:, :, None], axis=1)
                surface = eye_front(samples, center)
                violation = samples[:, 1]-surface+CLEARANCE
                needed = np.where(np.isfinite(surface), np.maximum(0., violation+.000025)/np.maximum(1e-8, factor*influence), 0.)
                change = np.zeros(len(mesh.vertices))
                for corner in range(3):
                    np.maximum.at(change, tri[:, corner], needed*free_arc[tri[:, corner]]*(weights[:, corner]>0))
                arc += change
                maximum = max(maximum, float(np.max(np.where(np.isfinite(surface), violation, 0.))))
            if maximum <= 1e-7:
                break
        ids = sorted(patch)
        for name in states:
            states[name][ids] = neutral[ids]
        states['Blink_'+side][ids] = full[ids]
        states['BlinkArc_'+side][ids] = neutral[ids]
        states['BlinkArc_'+side][ids, 1] -= arc[ids]
        foldovers = {}
        clearances = {}
        for blink in BLINKS:
            posed = neutral*(1-blink)+full*blink
            posed[:, 1] -= arc*(4*blink*(1-blink))
            signed = []
            for face in polygons:
                points = posed[list(face.vertices)]
                signed.append(float(np.sum(points[:, 0]*np.roll(points[:, 2], -1)-np.roll(points[:, 0], -1)*points[:, 2])))
            folded = sum(area < -1e-11 for area in signed)
            foldovers[str(blink)] = folded
            if folded:
                raise RuntimeError('The wider eye band has projected foldovers: '+side+' '+str(blink)+' '+str(folded))
            samples = np.sum(posed[tri]*weights[:, :, None], axis=1)
            surface = eye_front(samples, center)
            valid = np.isfinite(surface)
            clearances[str(blink)] = float(np.min(surface[valid]-samples[valid, 1]))
            if clearances[str(blink)] < CLEARANCE-3e-6:
                raise RuntimeError('Intermediate gaze clearance failed.')
        globe_change = reshape_eyeball(bpy.data.objects['Eyeball_'+side], center)
        reports[side] = {'width_before_m': float(np.ptp(original['Basis'][rim, 0])),
                         'width_after_m': float(np.ptp(neutral[rim, 0])),
                         'height_before_m': float(np.ptp(original['Basis'][rim, 2])),
                         'height_after_m': float(np.ptp(neutral[rim, 2])),
                         'eye_seat_back_m': EYE_SEAT, 'globe_max_change_m': globe_change,
                         'sampled_gaze_angles_deg': GAZE_ANGLES, 'minimum_clearances_m': clearances,
                         'projected_foldovers': foldovers}
    for name, points in states.items():
        if not np.array_equal(points[protected], original[name][protected]):
            raise RuntimeError('A covered body coordinate changed in '+name)
        for entry, point in zip(mesh.shape_keys.key_blocks[name].data, points):
            entry.co = point
    for vertex, point in zip(mesh.vertices, states['Basis']):
        vertex.co = point
    nose = bpy.data.objects['Nose']
    for vertex in nose.data.vertices:
        vertex.co.y += .017
    nose.data.update()
    whiskers = bpy.data.objects['Whiskers']
    whisker_points = np.array([v.co[:] for v in whiskers.data.vertices])
    for vertex, point in zip(whiskers.data.vertices, whisker_points+muzzle_offsets(whisker_points)):
        vertex.co = point
    whiskers.data.update()
    for bone in rig.pose.bones:
        bone.rotation_mode = 'QUATERNION'
        bone.rotation_quaternion = Quaternion()
        bone.location = (0, 0, 0)
        bone.scale = (1, 1, 1)
    for key in list(mesh.shape_keys.key_blocks)[1:]:
        key.value = 0.
    mesh.update()
    bpy.context.view_layer.update()
    if len(rig.data.bones) != 25 or [(b.name, list(b.head_local), list(b.tail_local), b.parent.name if b.parent else None) for b in rig.data.bones] != original_bones:
        raise RuntimeError('The shared skeleton changed.')
    for name, signature in unchanged_objects.items():
        if immutable_signature(bpy.data.objects[name]) != signature:
            raise RuntimeError('An unrelated object changed: '+name)
    if uv_hash != hashlib.sha256(str([[tuple(i.uv) for i in layer.data] for layer in mesh.uv_layers]).encode()).hexdigest():
        raise RuntimeError('UV coordinates changed.')
    if topology_hash != hashlib.sha256(str([tuple(p.vertices) for p in mesh.polygons]).encode()).hexdigest():
        raise RuntimeError('Body topology changed.')
    report = {'source': str(SOURCE), 'source_sha256': EXPECTED, 'target': str(TARGET),
              'body_vertices': len(mesh.vertices), 'bones': len(rig.data.bones),
              'covered_coordinates_exact': len(protected), 'body_topology_unchanged': True,
              'uv_materials_and_gear_unchanged': True, 'neutral_startup': True,
              'muzzle_max_back_m': float(np.max(offsets[:, 1])),
              'muzzle_max_widen_each_side_m': float(np.max(np.abs(offsets[:, 0]))),
              'muzzle_max_vertical_change_m': float(np.max(np.abs(offsets[:, 2]))),
              'nose_back_m': .017, 'eyes': reports}
    body['V4 likeness source'] = EXPECTED
    body['V4 likeness changes'] = 'Wider oval apertures. Recessed gaze envelope. Fuller shorter paired muzzle. Maps and gear retained.'
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(TARGET))
    report['target_sha256'] = digest(TARGET)
    report['source_unchanged'] = digest(SOURCE) == EXPECTED
    if not report['source_unchanged']:
        raise RuntimeError('The source changed during the build.')
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT/'build-report.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    print('LIKENESS_01_SAVED '+json.dumps(report), flush=True)


def render():
    spec = importlib.util.spec_from_file_location('likeness_review', REVIEW/'render_v4_audit.py')
    review = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(review)
    source_hash = digest(TARGET)
    bpy.ops.wm.open_mainfile(filepath=str(TARGET), load_ui=False)
    review.neutral()
    review.bare()
    scene, gray = review.setup(True)
    scene.view_layers[0].material_override = gray
    report = {'source': str(TARGET), 'source_sha256': source_hash, 'contract': review.CONTRACT, 'renders': []}
    for name, camera in [('gray-three-quarter', 'three-quarter'), ('gray-profile', 'profile')]:
        scene.camera = bpy.data.objects['V4 camera '+camera]
        path = OUT/(name+'.png')
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        report['renders'].append({'file': path.name, 'sha256': digest(path), 'camera': camera})
        (OUT/'render-manifest.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    report['source_unchanged'] = digest(TARGET) == source_hash
    (OUT/'render-manifest.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    print('LIKENESS_01_GRAY_PROOF_COMPLETE '+source_hash, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--render', action='store_true')
    parser.add_argument('--render-only', action='store_true')
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    if not args.render_only:
        build()
    if args.render or args.render_only:
        render()
