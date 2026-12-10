"""Make a reversible portrait-fit study from frozen V05.

Candidate 01 is a geometry checkpoint. It is not the final motion release.
Never save a comparison revision twice.
"""
import hashlib
import importlib.util
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Quaternion, Vector

BUILD = Path(__file__).absolute().parent
ACTIVE = BUILD.parents[1]
SOURCE = BUILD / 'Raccoon - Finished Face v05.blend'
EXPECTED = '80aad719b629ed31cf26e6e628f6af8389c1449d9ca0105e23d03b9a2f2bc330'
TARGET = BUILD / 'Raccoon - Finished Face v06 Candidate 01.blend'
REVIEW = ACTIVE / '05 - Review Previews' / 'Private Preview v4'
OUT = REVIEW / 'Reference Face v06' / 'Candidate 01'
REFERENCE = ACTIVE / '01 - References' / '01_raccoon_crop.png'
RX_SCALE = 1.12
APERTURE_OUTWARD = .0015


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


P = load('v06_paint_helpers', BUILD / 'finish_v4_face.py')
V5 = load('v06_source_helpers', BUILD / 'build_reference_v05.py')
S = load('v06_signature_helpers', BUILD / 'seat_v04_teeth.py')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def muzzle_delta(points):
    x, y, z = points.T
    ax = np.abs(x - .0003)
    front = 1 - P.smooth(-.166, -.115, y)
    height = P.smooth(.802, .824, z) * (1 - P.smooth(.862, .889, z))
    paired = np.exp(-((ax-.037)/.032)**2 - ((z-.840)/.032)**2) * front * height
    paired *= P.smooth(.009, .021, ax) * (1-P.smooth(.080, .102, ax))
    center = (1-P.smooth(.015, .032, ax)) * P.smooth(.823, .840, z) * (1-P.smooth(.880, .895, z))
    center *= 1-P.smooth(-.220, -.183, y)
    move = np.zeros_like(points)
    move[:, 0] = np.sign(x-.0003) * .0058 * paired
    move[:, 1] = -.0031 * paired + .0038 * center
    move[:, 2] = .0013 * paired
    return move


def style_delta(body, basis, protected):
    move = muzzle_delta(basis)
    x, y, z = basis.T
    ax = np.abs(x-.0003)
    # Reduce only the small underslung shelf tips. Retain the upper cheek tiers.
    lower = P.smooth(.102, .152, ax) * (1-P.smooth(.817, .850, z))
    lower *= P.smooth(.777, .800, z) * (1-P.smooth(.090, .155, y))
    move[:, 0] -= np.sign(x-.0003) * .0100 * lower
    move[:, 1] += .0040 * lower
    move[:, 2] += .0015 * lower
    # Fair tiny secondary points between the three main swept cheek levels.
    cheek = P.smooth(.120, .170, ax) * P.smooth(.824, .850, z) * (1-P.smooth(.930, .960, z))
    cheek *= 1-P.smooth(.100, .165, y)
    move[:, 1] += .0018 * cheek
    move[:, 2] -= .0015 * cheek
    move[8581:9349] = 0.
    move[10230:] = 0.
    move[list(protected)] = 0.
    return move


def eye_fit(states, rig, body, protected):
    basis = states['Basis'].copy()
    # Use one bilateral fit. Do not force the source portrait's unknown perspective.
    for side, return_start in [('L', 10230), ('R', 10678)]:
        center = np.array(rig.data.bones['Eye_'+side].head_local[:])
        sign = np.sign(center[0]-.0003)
        rim = list(body['V4 eye rim '+side])
        start = min(rim)-320
        ids = np.arange(len(basis))
        radius = np.sqrt(((basis[:, 0]-center[0])/.052)**2 + ((basis[:, 2]-center[2])/.050)**2)
        weight = 1-P.smooth(.70, 1.22, radius)
        weight *= 1-P.smooth(-.085, -.030, basis[:, 1])
        weight[8581:9349] = 0.
        weight[10230:] = 0.
        weight[start:start+384] = 1.
        weight[return_start:return_start+448] = 1.
        weight[list(protected)] = 0.
        rim_weight = np.zeros(len(basis))
        for row in range(6):
            rim_weight[start+row*64:start+(row+1)*64] = row/5
        for row in range(7):
            rim_weight[return_start+row*64:return_start+(row+1)*64] = 1-(row+1)/7
        for points in states.values():
            points[:, 0] += (points[:, 0]-center[0])*(RX_SCALE-1)*weight
            points[:, 0] += sign*APERTURE_OUTWARD*rim_weight
            points[:, 2] += (points[:, 2]-center[2])*(-.04)*rim_weight
        eye = bpy.data.objects['Eyeball_'+side]
        for vertex in eye.data.vertices:
            vertex.co.x = center[0]+(vertex.co.x-center[0])*RX_SCALE
        eye.data.update()


def source_snapshot(body, rig):
    return {'topology': [list(p.vertices) for p in body.data.polygons],
            'weights': [[(g.group, g.weight) for g in v.groups] for v in body.data.vertices],
            'uv': [np.array([v.uv[:] for v in layer.data]) for layer in body.data.uv_layers],
            'bones': [(b.name, tuple(b.head_local), tuple(b.tail_local), b.parent.name if b.parent else None) for b in rig.data.bones],
            'other': {name: S.signature(bpy.data.objects[name]) for name in ('Hoodie', 'Crewneck', 'Vest', 'CargoPants', 'Gloves', 'Goggles', 'Headset_Teal', 'Headset_B', 'UpperTeeth', 'LowerTeeth')},
            'covers': {p.index: (p.material_index, body.data.materials[p.material_index].name) for p in body.data.polygons if body.data.materials[p.material_index] and body.data.materials[p.material_index].name.startswith('BodyCover_')}}


def build():
    if TARGET.exists() or digest(SOURCE) != EXPECTED:
        raise RuntimeError('V05 changed or Candidate 01 already exists.')
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE), load_ui=False)
    body, rig = bpy.data.objects['RaccoonBody'], bpy.data.objects['RaccoonRig']
    mesh = body.data
    before = source_snapshot(body, rig)
    original = {k.name: np.array([v.co[:] for v in k.data]) for k in mesh.shape_keys.key_blocks}
    mask = json.loads((ACTIVE/'04 - Wardrobe and Props'/'Wardrobe - Final Fit'/'garment-body-coverage.json').read_text(encoding='utf-8-sig'))
    protected = set().union(*mask['garments'].values())
    delta = style_delta(body, original['Basis'], protected)
    states = {name: points+delta for name, points in original.items()}
    eye_fit(states, rig, body, protected)
    for name, points in states.items():
        for entry, point in zip(mesh.shape_keys.key_blocks[name].data, points):
            entry.co = point
    for vertex, point in zip(mesh.vertices, states['Basis']):
        vertex.co = point
    mesh.update()
    for vertex in bpy.data.objects['Nose'].data.vertices:
        vertex.co.y += .0038
    bpy.data.objects['Nose'].data.update()
    whiskers = bpy.data.objects['Whiskers']
    old_whiskers = np.array([v.co[:] for v in whiskers.data.vertices])
    for vertex, point in zip(whiskers.data.vertices, old_whiskers+muzzle_delta(old_whiskers)):
        vertex.co = point
    whiskers.data.update()
    for name, color in [('V4 inner iris', '302019'), ('V4 amber iris', '452D22'), ('V4 iris rim', '100D0C')]:
        bpy.data.materials[name].node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value = (*P.rgb(color), 1.)
    V5.neutral()
    after = source_snapshot(body, rig)
    for name in ('topology', 'weights', 'bones', 'other', 'covers'):
        if before[name] != after[name]:
            raise RuntimeError('An unrelated contract changed: '+name)
    if not all(np.array_equal(a, b) for a, b in zip(before['uv'], after['uv'])):
        raise RuntimeError('A UV layer changed.')
    ids = sorted(protected)
    for key in mesh.shape_keys.key_blocks:
        if not np.array_equal(np.array([v.co[:] for v in key.data])[ids], original[key.name][ids]):
            raise RuntimeError('A wardrobe point changed in '+key.name)
    report = {'source': str(SOURCE), 'source_sha256': EXPECTED, 'reference_sha256': digest(REFERENCE), 'target': str(TARGET),
              'purpose': 'First portrait geometry checkpoint. Motion fitting and final paint are pending.',
              'eye_horizontal_scale': RX_SCALE, 'rim_outward_m': APERTURE_OUTWARD, 'aperture_height_scale': .96,
              'muzzle_max_delta_xyz_m': np.max(np.abs(delta), axis=0).tolist(), 'protected_points': len(protected),
              'protected_all_states_exact': True, 'topology_weights_bones_gear_uv_exact': True,
              'body_bounds': [np.min(states['Basis'], axis=0).tolist(), np.max(states['Basis'], axis=0).tolist()]}
    body['V06 checkpoint'] = report['purpose']
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(TARGET))
    report['sha256'] = digest(TARGET)
    report['source_unchanged'] = digest(SOURCE) == EXPECTED
    (OUT/'build-report.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    print('V06_CANDIDATE_01_SAVED '+json.dumps(report), flush=True)


def render():
    source_hash = digest(TARGET)
    bpy.ops.wm.open_mainfile(filepath=str(TARGET), load_ui=False)
    review = load('v06_first_portrait', REVIEW/'render_v4_audit.py')
    review.neutral()
    review.bare()
    scene, gray = review.setup(True)
    scene.view_settings.exposure = -1.38
    review.set_shapes({'JawOpen': .32, 'MouthSmile': .72})
    review.set_gaze(5)
    camera = bpy.data.objects['V4 camera three-quarter']
    camera.location.z -= .063
    camera.data.ortho_scale = .63
    scene.camera = camera
    scene.render.filepath = str(OUT/'portrait-geometry-three-quarter.png')
    bpy.ops.render.render(write_still=True)
    record = {'source': str(TARGET), 'source_sha256': source_hash, 'file': Path(scene.render.filepath).name,
              'sha256': digest(Path(scene.render.filepath)), 'camera_yaw': -34, 'target_z': .85, 'ortho_m': .63,
              'JawOpen': .32, 'MouthSmile': .72, 'gaze_yaw': 5., 'exposure': -1.38, 'source_unchanged': digest(TARGET) == source_hash}
    (OUT/'render-manifest.json').write_text(json.dumps(record, indent=2)+'\n', encoding='utf-8')
    print('V06_FIRST_PORTRAIT_READY '+json.dumps(record), flush=True)


if __name__ == '__main__':
    if '--render-only' not in sys.argv:
        build()
    render()
