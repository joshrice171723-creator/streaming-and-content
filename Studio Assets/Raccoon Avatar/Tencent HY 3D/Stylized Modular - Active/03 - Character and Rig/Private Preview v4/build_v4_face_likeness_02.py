"""Add a narrow connected inner eye return to immutable Likeness 01.

Keep the approved aperture, eye seat, mouth, rig, maps, and existing UVs.
Fit the new return beneath the existing moving lid and outside the eye.
"""
import argparse
import hashlib
import importlib.util
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree


BUILD = Path(__file__).absolute().parent
ACTIVE = BUILD.parents[1]
SOURCE = BUILD / 'Raccoon - Face Proof Likeness 01.blend'
EXPECTED = '7cd9c70ffd79b6bf6be5e8db8b63a8173fab7dd5d87ef0640aac512a371e2086'
TARGET = BUILD / 'Raccoon - Face Proof Likeness 02.blend'
REVIEW = ACTIVE / '05 - Review Previews' / 'Private Preview v4'
OUT = REVIEW / 'Likeness 02 - Connection'
RAY_REPORT = REVIEW / 'candidate-05-proof' / 'socket-seating-rays.json'
BLINKS = (0., .125, .25, .375, .5, .625, .75, .875, 1.)
CLEARANCE = .00018
RETURN_ROWS = 6
TOTAL_ROWS = RETURN_ROWS + 1
RETURN_DEPTH = .009


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


LIK = load_module('likeness_source_helpers', BUILD / 'build_v4_face_likeness_01.py')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bvh(points, faces):
    return BVHTree.FromPolygons([Vector(p) for p in points], faces, all_triangles=False)


def outer_radius(y, direction, center):
    rx, ry, rz = LIK.EYE_RADII
    ux, uz = direction
    required = 0.
    for degrees in LIK.GAZE_ANGLES:
        angle = math.radians(degrees)
        c, s = math.cos(angle), math.sin(angle)
        dy = y - (center[1] + c * LIK.EYE_SEAT)
        x0 = s * LIK.EYE_SEAT
        p, q = c * x0 + s * dy, -s * x0 + c * dy
        a = ux * ux * (c*c/(rx*rx) + s*s/(ry*ry)) + uz*uz/(rz*rz)
        bb = 2 * ux * (c*p/(rx*rx) - s*q/(ry*ry))
        cc = p*p/(rx*rx) + q*q/(ry*ry) - 1
        discriminant = bb*bb - 4*a*cc
        if discriminant >= 0:
            required = max(required, (-bb + math.sqrt(discriminant)) / (2*a))
    return required


def source_pose(states, side, blink):
    return states['Basis'] + blink * (states['Blink_' + side] - states['Basis']) + 4*blink*(1-blink) * (states['BlinkArc_' + side] - states['Basis'])


def constraints(points, tri, weights, free, tree, center):
    samples = np.sum(points[tri] * weights[:, :, None], axis=1)
    upper = LIK.eye_front(samples, center) - CLEARANCE
    lower = np.full(len(samples), -np.inf)
    influence = np.sum(weights * free[tri], axis=1)
    for i, p in enumerate(samples):
        if influence[i] < 1e-8:
            continue
        hit, normal, _, _ = tree.ray_cast(Vector((p[0], -1., p[2])), Vector((0., 1., 0.)))
        if hit is not None and normal.y < -.05 and hit.y < center[1] + .025:
            # Allow five microns at the parent skin contact boundary.
            lower[i] = hit.y - .000005 * influence[i]
    if np.any(lower > upper + .00001):
        raise RuntimeError('The fixed lid leaves no safe return depth.')
    return lower, upper, influence


def shifts(points, tri, weights, free, lower, upper, influence):
    y = np.sum(points[tri, 1] * weights, axis=1)
    forward = np.where(np.isfinite(upper), np.maximum(0., y-upper), 0.)
    backward = np.where(np.isfinite(lower), np.maximum(0., lower-y), 0.)
    negative, positive = np.zeros(len(points)), np.zeros(len(points))
    for column in range(3):
        enabled = free[tri[:, column]] * (weights[:, column] > 0)
        np.maximum.at(negative, tri[:, column], forward / np.maximum(1e-8, influence) * enabled)
        np.maximum.at(positive, tri[:, column], backward / np.maximum(1e-8, influence) * enabled)
    return np.where(negative >= positive, -negative, positive), float(max(np.max(forward), np.max(backward)))


def fit_state(points, tri, weights, free, tree, center):
    result = points.copy()
    lower, upper, influence = constraints(points, tri, weights, free, tree, center)
    for _ in range(35):
        change, worst = shifts(result, tri, weights, free, lower, upper, influence)
        if worst < 2e-6:
            return result
        result[:, 1] += change * .8
    # Resolve competing neighboring constraints without simultaneous overshoot.
    movable_weights = weights * free[tri]
    denominators = np.sum(movable_weights * movable_weights, axis=1)
    for _ in range(160):
        y = np.sum(result[tri, 1] * weights, axis=1)
        violations = np.maximum(np.maximum(0., y-upper), np.maximum(0., lower-y))
        if np.max(violations) < 2e-6:
            return result
        for i in np.flatnonzero(violations > 1e-6):
            current = float(np.dot(result[tri[i], 1], weights[i]))
            target = float(np.clip(current, lower[i], upper[i]))
            if denominators[i] > 1e-12:
                result[tri[i], 1] += (target-current) * movable_weights[i] / denominators[i]
    worst = float(np.max(violations))
    selected = np.argsort(violations)[-5:]
    print('RETURN_CONSTRAINT_DIAGNOSTIC ' + json.dumps([{'sample':int(i),'point':np.sum(result[tri[i]]*weights[i,:,None],axis=0).tolist(),
          'lower':float(lower[i]),'upper':float(upper[i]),'tri':tri[i].tolist(),'weights':weights[i].tolist(),
          'y':result[tri[i],1].tolist()} for i in selected]),flush=True)
    raise RuntimeError('Return depth constraints did not converge: ' + str(worst))


def build():
    if TARGET.exists():
        raise RuntimeError('Likeness 02 already exists. Use a new versioned target.')
    if digest(SOURCE) != EXPECTED:
        raise RuntimeError('Likeness 01 changed.')
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE), load_ui=False)
    body, rig = bpy.data.objects['RaccoonBody'], bpy.data.objects['RaccoonRig']
    old = body.data
    original_count = len(old.vertices)
    old_states = {k.name: np.array([v.co[:] for v in k.data]) for k in old.shape_keys.key_blocks}
    old_faces = [list(p.vertices) for p in old.polygons]
    signatures = {o.name: LIK.immutable_signature(o) for o in bpy.context.scene.objects if o.name != body.name}
    all_additions = {name: [] for name in old_states}
    append_faces, rim_origins, reports = [], [], {}
    for side in ('L', 'R'):
        rim = list(body['V4 eye rim ' + side])
        count = len(rim)
        center = np.array(rig.data.bones['Eye_' + side].head_local[:])
        neutral = np.empty((count * (TOTAL_ROWS + 1), 3))
        full = np.empty_like(neutral)
        arc = np.zeros_like(neutral)
        neutral[:count] = old_states['Basis'][rim]
        full[:count] = old_states['Blink_' + side][rim]
        arc[:count] = old_states['BlinkArc_' + side][rim] - old_states['Basis'][rim]
        source_trees = {blink:bvh(source_pose(old_states, side, blink),old_faces) for blink in BLINKS}
        full_tree = source_trees[1.]
        for column, rim_id in enumerate(rim):
            p = neutral[column]
            radial = p[[0, 2]] - center[[0, 2]]
            radius = np.linalg.norm(radial)
            direction = radial / radius
            end_y = p[1] + RETURN_DEPTH
            end_radius = max(.0305, radius + .001, outer_radius(end_y, direction, center) + .00055)
            end_xz = center[[0, 2]] + direction * end_radius
            for row in range(RETURN_ROWS):
                fraction = (row + 1) / RETURN_ROWS
                i = count * (row + 1) + column
                y = p[1] + RETURN_DEPTH * fraction
                r = max(radius * (1-fraction) + end_radius*fraction, outer_radius(y, direction, center) + .00055)
                xz = center[[0, 2]] + direction * r
                neutral[i] = (xz[0], y, xz[1])
                xz_closed = full[column, [0, 2]] * (1-fraction) + end_xz * fraction
                hit, normal, _, _ = full_tree.ray_cast(Vector((xz_closed[0], -1., xz_closed[1])), Vector((0., 1., 0.)))
                if hit is None or normal.y > -.05:
                    raise RuntimeError('The closed return has no parent lid surface.')
                full[i] = (xz_closed[0], hit.y + .00015, xz_closed[1])
                arc[i, 1] = arc[column, 1] * (1-fraction)
                if row == RETURN_ROWS-1:
                    # The collar end remains under the skin throughout the blink.
                    end_depth = neutral[i,1]
                    for tree in source_trees.values():
                        skin, normal, _, _ = tree.ray_cast(Vector((xz[0],-1.,xz[1])),Vector((0.,1.,0.)))
                        if skin is not None and normal.y < -.05:
                            end_depth = max(end_depth,skin.y+.002)
                    neutral[i,1] = full[i,1] = end_depth
                    full[i,[0,2]] = neutral[i,[0,2]]
                    arc[i] = 0.
            tail = count*(TOTAL_ROWS)+column
            neutral[tail] = neutral[count*RETURN_ROWS+column]
            neutral[tail,1] = max(neutral[tail,1],center[1]+.026)
            full[tail] = neutral[tail]
            arc[tail] = 0.
        faces = []
        for row in range(TOTAL_ROWS):
            for column in range(count):
                a = row * count + column
                b = row * count + (column + 1) % count
                faces.append([a, b, b + count, a + count])
        triangles = [part for f in faces for part in ([f[0], f[1], f[2]], [f[0], f[2], f[3]])]
        tri, weights = LIK.sample_table(triangles)
        free = (np.arange(len(neutral)) >= count) & (np.arange(len(neutral)) < count*RETURN_ROWS)
        neutral = fit_state(neutral, tri, weights, free, source_trees[0.], center)
        full = fit_state(full, tri, weights, free, full_tree, center)
        pose_bounds = []
        for blink in BLINKS[1:-1]:
            linear = neutral*(1-blink) + full*blink
            bounds = constraints(linear, tri, weights, free, source_trees[blink], center)
            pose_bounds.append((blink, bounds))
        for _ in range(45):
            maximum = 0.
            for blink, (lower, upper, influence) in pose_bounds:
                factor = 4*blink*(1-blink)
                posed = neutral*(1-blink) + full*blink + arc*factor
                change, worst = shifts(posed, tri, weights, free, lower, upper, influence)
                arc[:, 1] += change * .75 / factor
                maximum = max(maximum, worst)
            if maximum < 3e-6:
                break
        else:
            if maximum > .00005:
                raise RuntimeError('The return cannot fit blink and eye depth without exposing the lid: ' + str(maximum))
        checks = {}
        for blink in BLINKS:
            posed = neutral*(1-blink) + full*blink + arc*(4*blink*(1-blink))
            tree = source_trees[blink]
            lower, upper, influence = constraints(posed, tri, weights, free, tree, center)
            _, worst = shifts(posed, tri, weights, free, lower, upper, influence)
            samples = np.sum(posed[tri] * weights[:, :, None], axis=1)
            surface = LIK.eye_front(samples, center)
            valid = np.isfinite(surface)
            eye_error = float(np.max(np.where(valid,samples[:,1]-upper,0.)))
            contact_error = float(np.max(np.where(np.isfinite(lower),lower-samples[:,1],0.)))
            if eye_error > .00001 or contact_error > .00005:
                raise RuntimeError('A return pose failed final depth validation: '+str((eye_error,contact_error)))
            checks[str(blink)] = {'minimum_eye_clearance_m': float(np.min(surface[valid] - samples[valid, 1])),
                                  'maximum_eye_constraint_error_m':max(0.,eye_error),
                                  'maximum_parent_contact_error_m':max(0.,contact_error)}
        global_start = original_count + len(all_additions['Basis'])
        global_ids = rim + list(range(global_start, global_start + count*TOTAL_ROWS))
        append_faces.extend([[global_ids[i] for i in f] for f in faces])
        rim_origins.extend(rim * TOTAL_ROWS)
        for name in all_additions:
            new = neutral[count:].copy()
            if name == 'Blink_' + side:
                new = full[count:].copy()
            elif name == 'BlinkArc_' + side:
                new += arc[count:]
            all_additions[name].extend(new)
        reports[side] = {'return_rows': TOTAL_ROWS, 'return_vertices': count*TOTAL_ROWS, 'moving_collar_depth_m': RETURN_DEPTH,
                         'fixed_socket_wall_back_y_m':float(center[1]+.026),
                         'samples_per_pose': len(tri), 'gaze_angles_deg': LIK.GAZE_ANGLES, 'poses': checks}
    states = {name: np.vstack((row, all_additions[name])) for name, row in old_states.items()}
    mesh = bpy.data.meshes.new('V4 likeness connected inner eye returns')
    mesh.from_pydata(states['Basis'], [], old_faces + append_faces)
    mesh.update()
    for mat in old.materials:
        mesh.materials.append(mat)
    uv_names = [u.name for u in old.uv_layers]
    color_specs = [(c.name, c.data_type, c.domain) for c in old.color_attributes]
    rim_uv, rim_colors = {}, {}
    first_loop = {}
    for loop in old.loops:
        first_loop.setdefault(loop.vertex_index, loop.index)
    for name in uv_names:
        mesh.uv_layers.new(name=name)
    for name, kind, domain in color_specs:
        mesh.color_attributes.new(name=name, type=kind, domain=domain)
    for p in mesh.polygons:
        p.use_smooth = True
        p.material_index = old.polygons[p.index].material_index if p.index < len(old.polygons) else 0
        for loop in p.loop_indices:
            v = mesh.loops[loop].vertex_index
            source_loop = loop if loop < len(old.loops) else first_loop[v if v < original_count else rim_origins[v-original_count]]
            for name in uv_names:
                mesh.uv_layers[name].data[loop].uv = old.uv_layers[name].data[source_loop].uv
            for name, _, domain in color_specs:
                if domain == 'CORNER':
                    mesh.color_attributes[name].data[loop].color = old.color_attributes[name].data[source_loop].color
    for name, _, domain in color_specs:
        if domain == 'POINT':
            for v, item in enumerate(mesh.color_attributes[name].data):
                source_v = v if v < original_count else rim_origins[v-original_count]
                item.color = old.color_attributes[name].data[source_v].color
    old_weights = [{g.group: g.weight for g in v.groups} for v in old.vertices]
    groups = [g.name for g in body.vertex_groups]
    body.data = mesh
    for group in list(body.vertex_groups):
        body.vertex_groups.remove(group)
    for name in groups:
        body.vertex_groups.new(name=name)
    for i, row in enumerate(old_weights):
        for group, weight in row.items():
            body.vertex_groups[group].add([i], weight, 'REPLACE')
    body.vertex_groups['Head'].add(list(range(original_count, len(mesh.vertices))), 1., 'REPLACE')
    for name, points in states.items():
        key = body.shape_key_add(name=name)
        for entry, point in zip(key.data, points):
            entry.co = point
        key.value = 0.
    for side in ('L', 'R'):
        driver = mesh.shape_keys.key_blocks['BlinkArc_' + side].driver_add('value').driver
        driver.expression = '4*b*(1-b)'
        variable = driver.variables.new()
        variable.name = 'b'
        variable.targets[0].id_type = 'KEY'
        variable.targets[0].id = mesh.shape_keys
        variable.targets[0].data_path = 'key_blocks["Blink_' + side + '"].value'
    if any(not np.array_equal(np.array([v.co[:] for v in mesh.shape_keys.key_blocks[name].data])[:original_count], row.astype(np.float32).astype(np.float64)) for name, row in old_states.items()):
        raise RuntimeError('An existing facial coordinate changed.')
    for name in uv_names:
        if any((mesh.uv_layers[name].data[i].uv - old.uv_layers[name].data[i].uv).length > 0 for i in range(len(old.loops))):
            raise RuntimeError('An existing UV coordinate changed.')
    if [list(p.vertices) for p in mesh.polygons[:len(old.polygons)]] != old_faces:
        raise RuntimeError('Existing topology changed.')
    for name, signature in signatures.items():
        if LIK.immutable_signature(bpy.data.objects[name]) != signature:
            raise RuntimeError('An unrelated object changed: ' + name)
    bpy.context.view_layer.update()
    report = {'source': str(SOURCE), 'source_sha256': EXPECTED, 'target': str(TARGET),
              'existing_vertices_and_all_shape_states_exact': original_count, 'new_return_vertices': len(mesh.vertices)-original_count,
              'existing_topology_uv_materials_and_objects_unchanged': True, 'return_binding': 'Existing Head bone, weight 1', 'eyes': reports}
    # The exact audit rays must reach the new return instead of the deep head.
    ray_data = json.loads(RAY_REPORT.read_text(encoding='utf-8'))
    review = load_module('return_review', REVIEW / 'render_v4_audit.py')
    target = Vector(review.CONTRACT['target_m'])
    angle = math.radians(-34)
    camera = target + Vector((2.7*math.sin(angle), -2.7*math.cos(angle), .15))
    rotation = (target-camera).to_track_quat('-Z', 'Y')
    right, up, forward = (rotation @ Vector(v) for v in ((1,0,0),(0,1,0),(0,0,-1)))
    tree = bvh(states['Basis'], old_faces + append_faces)
    ray_results = []
    for side in ('L','R'):
        for item in ray_data['eyes'][side]['dark_pixels']:
            x, y = item['pixel_x'], item['pixel_y_from_top']
            origin = camera + right * (((x+.5)/720-.5)*.62) + up * ((.5-(y+.5)/720)*.62)
            hit, normal, polygon, distance = tree.ray_cast(origin, forward)
            caught = hit is not None and polygon >= len(old_faces)
            ray_results.append({'side':side,'pixel_x':x,'pixel_y_from_top':y,'return_hit':caught,
                                'polygon':polygon,'distance_m':distance})
    report['original_crescent_rays'] = {'count':len(ray_results), 'caught_by_return':sum(r['return_hit'] for r in ray_results)}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'gap-ray-diagnostic.json').write_text(json.dumps(ray_results,indent=2)+'\n',encoding='utf-8')
    if not all(r['return_hit'] for r in ray_results):
        raise RuntimeError('The new return does not close every audited crescent ray: ' + str(report['original_crescent_rays']))
    body['V4 inner eye return'] = 'Connected narrow return. Original rim, eye seat, body states, and UV prefix retained.'
    if old.users == 0:
        bpy.data.meshes.remove(old)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(TARGET))
    report['target_sha256'] = digest(TARGET)
    report['source_unchanged'] = digest(SOURCE) == EXPECTED
    (OUT / 'build-report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('LIKENESS_02_SAVED ' + json.dumps(report), flush=True)


def render():
    review = load_module('connection_review', REVIEW / 'render_v4_audit.py')
    bpy.ops.wm.open_mainfile(filepath=str(TARGET),load_ui=False)
    review.neutral(); review.bare()
    scene, gray = review.setup(True)
    scene.view_layers[0].material_override = gray
    fixtures = [('gray-three-quarter','three-quarter',0.,None),('gray-profile','profile',0.,None),
                ('gray-half-blink','three-quarter',.5,None),('gray-full-blink','three-quarter',1.,None),
                ('gray-gaze-left','three-quarter',0.,15),('gray-gaze-right','three-quarter',0.,-15)]
    report = {'source':str(TARGET),'source_sha256':digest(TARGET),'contract':review.CONTRACT,'render_preset':'proof-720-8','renders':[]}
    for name,camera,blink,gaze in fixtures:
        review.neutral()
        review.set_shapes({'Blink_L':blink,'Blink_R':blink})
        if gaze is not None: review.set_gaze(gaze)
        scene.camera = bpy.data.objects['V4 camera '+camera]
        path = OUT/(name+'.png')
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        report['renders'].append({'file':path.name,'sha256':digest(path),'blink':blink,'gaze_degrees':gaze})
        (OUT/'render-manifest.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    report['source_unchanged'] = digest(TARGET) == report['source_sha256']
    (OUT/'render-manifest.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--render',action='store_true')
    parser.add_argument('--render-only',action='store_true')
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    if not args.render_only: build()
    if args.render or args.render_only: render()
