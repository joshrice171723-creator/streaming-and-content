"""Build versioned Stage 5 gear, refinement 2 from an explicit immutable face input.

The standalone mode creates three unparented rigid slots.
The dressed mode requires the final face and standalone gear hashes.
No mode exports a runtime or changes an input file.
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
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree


BUILD = Path(__file__).absolute().parent
ACTIVE = BUILD.parents[1]
REVIEW = ACTIVE / '05 - Review Previews' / 'Private Preview v4'
SLOTS = ('Goggles', 'Headset_Teal', 'Headset_B')
GARMENTS = ('Hoodie', 'Crewneck', 'Vest', 'CargoPants', 'Gloves')


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_input(path, expected):
    path = path.absolute()
    path.relative_to(ACTIVE)
    if len(expected) != 64 or any(c not in '0123456789abcdef' for c in expected.lower()):
        raise ValueError('Supply the exact verified SHA256.')
    if digest(path) != expected.lower():
        raise RuntimeError('The supplied face or gear SHA256 does not match.')
    return path


def face_signature():
    result = {}
    for name in ('RaccoonBody', 'Eyeball_L', 'Eyeball_R', 'Nose', 'Whiskers'):
        obj = bpy.data.objects.get(name)
        if obj is None:
            raise RuntimeError('Missing approved face object: ' + name)
        mesh = obj.data
        row = {'vertices': digest_array([v.co[:] for v in mesh.vertices]),
               'faces': hashlib.sha256(str([tuple(f.vertices) for f in mesh.polygons]).encode()).hexdigest(),
               'uvs': hashlib.sha256(str([[tuple(p.uv) for p in u.data] for u in mesh.uv_layers]).encode()).hexdigest()}
        if mesh.shape_keys:
            row['shapes'] = {k.name: digest_array([v.co[:] for v in k.data]) for k in mesh.shape_keys.key_blocks}
        result[name] = row
    return result


def digest_array(values):
    return hashlib.sha256(np.asarray(values, dtype=np.float32).tobytes()).hexdigest()


def tree(obj):
    return BVHTree.FromPolygons([obj.matrix_world @ v.co for v in obj.data.vertices],
                               [tuple(f.vertices) for f in obj.data.polygons])


def outer_exit(surface, origin, direction):
    origin, direction = Vector(origin), Vector(direction).normalized()
    travel, found = 0., None
    for _ in range(48):
        hit, normal, _, _ = surface.ray_cast(origin + direction * travel, direction, .30-travel)
        if hit is None:
            break
        distance = (hit-origin).dot(direction)
        if normal.dot(direction) > .05:
            found = distance
        travel = distance + .00001
        if travel >= .30:
            break
    if found is None or not .025 < found < .25:
        raise RuntimeError('The approved head has no stable strap or cushion contact ray.')
    return found


def member_indices(obj, prefix):
    group_ids = {g.index for g in obj.vertex_groups if g.name.startswith(prefix)}
    return sorted(v.index for v in obj.data.vertices if any(g.group in group_ids and g.weight > .5 for g in v.groups))


def fit_strap(goggles, surface):
    ids = member_indices(goggles, 'Snug angled temple strap')
    if len(ids) != 388:
        raise RuntimeError('The copied strap component lost its 97 ordered stations.')
    start = .73
    fits, movements = {}, []
    for height in (-.010, .010):
        radii = []
        for station in range(97):
            a = start + (math.tau-2*start)*station/96
            z = 1.004-.044*(1-math.cos(a))/2 + height
            radii.append(outer_exit(surface,(0,-.012,z),(math.sin(a),-math.cos(a),0))+.004)
        # Remove small fur dents while preserving the outer contact envelope.
        for _ in range(3):
            radii = [max(radii[i],(radii[max(0,i-1)]+2*radii[i]+radii[min(96,i+1)])/4) for i in range(97)]
        fits[height] = radii
    for station in range(97):
        a = start + (math.tau-2*start)*station/96
        direction = Vector((math.sin(a),-math.cos(a),0))
        for corner,(thickness,height) in enumerate(((-.0018,-.010),(.0018,-.010),(.0018,.010),(-.0018,.010))):
            vertex = goggles.data.vertices[ids[station*4+corner]]
            old = vertex.co.copy()
            center = Vector((0,-.012,old.z)) + direction*(fits[height][station]+thickness)
            vertex.co.x,vertex.co.y = center.x,center.y
            movements.append((vertex.co-old).length)
    for side in (-1,1):
        a = side*1.02
        station = max(0,min(96,round(((a % math.tau)-start)/(math.tau-2*start)*96)))
        radius = (fits[-.010][station]+fits[.010][station])/2
        old = Vector((.174*math.sin(a),-.012-.151*math.cos(a),0))
        new = Vector((math.sin(a)*radius,-.012-math.cos(a)*radius,0))
        delta = new-old
        for group in goggles.vertex_groups:
            if not group.name.startswith('Close narrow temple buckle'):
                continue
            members = [v for v in goggles.data.vertices if any(g.group==group.index and g.weight>.5 for g in v.groups)]
            if members and sum(v.co.x for v in members)*side > 0:
                for vertex in members:
                    vertex.co += delta
    goggles.data.update()
    return {'stations':97,'maximum_strap_fit_m':max(movements),'nominal_surface_pad_m':.004}


def fit_headset(obj, surface):
    offsets = {}
    for side in (-1,1):
        radius = outer_exit(surface,(0,.057,.910),(side,0,0))
        offsets[side] = (radius+.003-.179)*side
        if abs(offsets[side]) > .045:
            raise RuntimeError('The earcup correction exceeds the local fit limit.')
    skip = {g.index for g in obj.vertex_groups if g.name.startswith(('Curved cheek boom','Short flat matte microphone capsule'))}
    for vertex in obj.data.vertices:
        if any(g.group in skip and g.weight>.5 for g in vertex.groups):
            continue
        side = 1 if vertex.co.x >= 0 else -1
        vertex.co.x += offsets[side]*min(1.,abs(vertex.co.x)/.18)
    obj.data.update()
    return {'cup_x_offsets_m':offsets,'inner_cushion_pad_m':.003}


def gear_metrics(gear):
    result = {}
    for name,obj in gear.items():
        obj.data.calc_loop_triangles()
        result[name] = {'vertices':len(obj.data.vertices),'triangles':len(obj.data.loop_triangles),
                        'materials':len(obj.data.materials),'identity_transform':all(abs(obj.matrix_world[i][j]-(1 if i==j else 0))<1e-7 for i in range(4) for j in range(4))}
    for headset in ('Headset_Teal','Headset_B'):
        count = result['Goggles']['triangles']+result[headset]['triangles']
        if count > 45000:
            raise RuntimeError('The active headgear exceeds the 45,000-triangle budget: '+str(count))
    optics = [g for g in gear['Goggles'].vertex_groups if g.name.startswith('Recessed optic ')]
    if len(optics) != 4:
        raise RuntimeError('The gear must retain four independent lens components.')
    result['lens_components'] = [g.name for g in optics]
    result['active_triangle_budget'] = 45000
    return result


def standalone(args):
    face = validate_input(args.face,args.face_sha256)
    output = (args.output or BUILD/'Raccoon - Headgear Stage 5 v2.blend').absolute()
    output.relative_to(BUILD)
    if output.exists() or output == face:
        raise RuntimeError('Use a new standalone output. Existing files are immutable.')
    bpy.ops.wm.open_mainfile(filepath=str(face),load_ui=False)
    signature = face_signature()
    body = bpy.data.objects['RaccoonBody']
    for name in SLOTS:
        old = bpy.data.objects.get(name)
        if old is not None:
            bpy.data.objects.remove(old,do_unlink=True)
    bpy.ops.object.select_all(action='DESELECT')
    recipe = module('stage5_gear_recipe',BUILD/'stage5_headgear_recipe_v2.py')
    built = recipe.build_headgear(body)
    gear = built['objects']
    surface = tree(body)
    fit = {'Goggles':fit_strap(gear['Goggles'],surface)}
    for name in ('Headset_Teal','Headset_B'):
        fit[name] = fit_headset(gear[name],surface)
    metrics = gear_metrics(gear)
    intersections = {name:len(tree(obj).overlap(surface)) for name,obj in gear.items()}
    if face_signature() != signature:
        raise RuntimeError('The sizing pass changed approved face data.')
    # Save three gear slots. The approved face remains an input file.
    for obj in tuple(bpy.data.objects):
        if obj not in gear.values():
            bpy.data.objects.remove(obj,do_unlink=True)
    for name,obj in gear.items():
        obj.parent = None
        obj['Stage 5 slot'] = 'goggles' if name=='Goggles' else 'headset'
        obj['Stage 5 fit source SHA256'] = args.face_sha256.lower()
    bpy.data.orphans_purge(do_local_ids=True,do_linked_ids=False,do_recursive=True)
    scene = bpy.context.scene
    scene.name = 'Raccoon Stage 5 Headgear'
    scene['Stage 5 sizing face'] = str(face)
    scene['Stage 5 sizing SHA256'] = args.face_sha256.lower()
    scene['Stage 5 scope'] = 'Three unparented gear slots. No dressed rig or runtime.'
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(output))
    report = {'mode':'standalone','source_face':str(face),'source_face_sha256':args.face_sha256.lower(),
              'output':str(output),'output_sha256':digest(output),'recipe_source_sha256':built['recipe_source_sha256'],
              'builder_sha256':digest(Path(__file__)), 'recipe_helper_sha256':digest(BUILD/'stage5_headgear_recipe_v2.py'),
              'recipe_quality':built['quality'],'fit':fit,'metrics':metrics,
              'raw_body_triangle_overlaps':intersections,'face_data_unchanged':True,
              'scope':'Raw overlap counts require visible-contact review. No final rig attachment or runtime acceptance.'}
    report['source_face_unchanged'] = digest(face)==args.face_sha256.lower()
    args.report_dir.mkdir(parents=True,exist_ok=True)
    (args.report_dir/'build-report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('STAGE5_STANDALONE_SAVED '+json.dumps(report),flush=True)
    return output


def append_reference(face):
    names = ('RaccoonBody','Eyeball_L','Eyeball_R','Nose','Whiskers')
    with bpy.data.libraries.load(str(face),link=False) as (available,target):
        if set(names)-set(available.objects):
            raise RuntimeError('The approved preview reference is incomplete.')
        target.objects = list(names)
    def link(obj):
        if obj is None:return
        if obj.name not in bpy.context.scene.objects:
            bpy.context.scene.collection.objects.link(obj)
        if obj.parent:link(obj.parent)
        for mod in obj.modifiers:
            if mod.type=='ARMATURE' and mod.object:link(mod.object)
    for obj in target.objects:
        link(obj)
        obj.hide_render=obj.hide_viewport=False
        obj.hide_set(False)


def render_standalone(args,output):
    review = module('stage5_fixed_review',REVIEW/'render_v4_audit.py')
    output_hash = digest(output)
    bpy.ops.wm.open_mainfile(filepath=str(output),load_ui=False)
    append_reference(args.face)
    review.neutral()
    scene,_ = review.setup(True)
    report = {'source':str(output),'source_sha256':output_hash,'sizing_face_sha256':args.face_sha256.lower(),
              'camera_contract':review.CONTRACT,'render_preset':'proof-720-8','renders':[]}
    for variant,camera in (('Headset_Teal','front'),('Headset_Teal','three-quarter'),('Headset_Teal','profile'),('Headset_B','front'),('Headset_B','three-quarter')):
        for name in ('Headset_Teal','Headset_B'):
            obj=bpy.data.objects[name]
            obj.hide_render=obj.hide_viewport=name!=variant
            obj.hide_set(name!=variant)
        bpy.data.objects['Goggles'].hide_render=False
        bpy.data.objects['Goggles'].hide_viewport=False
        bpy.data.objects['Goggles'].hide_set(False)
        scene.camera=bpy.data.objects['V4 camera '+camera]
        path=args.report_dir/(variant+'-'+camera+'.png')
        scene.render.filepath=str(path)
        bpy.ops.render.render(write_still=True)
        report['renders'].append({'file':path.name,'sha256':digest(path),'headset':variant,'camera':camera})
        (args.report_dir/'render-manifest.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    report['source_unchanged']=digest(output)==output_hash
    report['face_unchanged']=digest(args.face)==args.face_sha256.lower()
    (args.report_dir/'render-manifest.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')


def dressed(args):
    # The final face SHA and standalone gear SHA are mandatory at integration.
    face=validate_input(args.face,args.face_sha256)
    if args.gear is None or args.gear_sha256 is None:
        raise ValueError('Dressed mode requires the verified standalone gear path and SHA256.')
    gear=validate_input(args.gear,args.gear_sha256)
    checks=module('stage5_native_checks',BUILD/'check_v4_stage5_v1.py')
    return checks.build_dressed(face,args.face_sha256.lower(),gear,args.gear_sha256.lower(),
                                args.output or BUILD/'Raccoon - Dressed Master.blend',args.report_dir)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--mode',choices=('standalone','dressed'),required=True)
    parser.add_argument('--face',type=Path,required=True)
    parser.add_argument('--face-sha256',required=True)
    parser.add_argument('--gear',type=Path)
    parser.add_argument('--gear-sha256')
    parser.add_argument('--output',type=Path)
    parser.add_argument('--report-dir',type=Path)
    parser.add_argument('--render',action='store_true')
    parser.add_argument('--render-only',action='store_true')
    args=parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    args.report_dir=(args.report_dir or REVIEW/('Stage 5 - Headgear v2' if args.mode=='standalone' else 'Stage 5 - Dressed v1')).absolute()
    args.report_dir.relative_to(REVIEW)
    if args.render_only:
        if args.mode!='standalone' or args.output is None:raise ValueError('Render-only requires a standalone output path.')
        validate_input(args.face,args.face_sha256)
        render_standalone(args,args.output)
    else:
        result=standalone(args) if args.mode=='standalone' else dressed(args)
        if args.render and args.mode=='standalone':render_standalone(args,result)

