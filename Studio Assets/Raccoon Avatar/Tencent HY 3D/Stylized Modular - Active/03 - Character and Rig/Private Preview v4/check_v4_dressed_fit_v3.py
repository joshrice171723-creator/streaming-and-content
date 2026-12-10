"""Measure V05 gear seating without changing the frozen dressed master."""
import argparse
import importlib.util
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
SOURCE=BUILD/'Raccoon - Dressed Master v3.blend'
SHA='56a52e2e2a95387f1d10440813a9c31521780a3d9fbfe746e5a6cb6f309097b2'
OUT=ACTIVE/'05 - Review Previews'/'Private Preview v4'/'Stage 5 - Dressed Final v3'


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def run(args):
    global SOURCE,SHA,OUT
    SOURCE=args.source.absolute();SHA=args.source_sha256.lower();OUT=args.report_dir.absolute()
    OUT.relative_to(ACTIVE/'05 - Review Previews'/'Private Preview v4')
    if (OUT/'precise-gear-fit.json').exists():raise RuntimeError('Preserve the existing precise fit report.')
    c=load('precise_v05_checks',BUILD/'check_v4_stage5_v1.py')
    r=load('precise_v05_repair',BUILD/'repair_v4_dressed_v2.py')
    if r.digest(SOURCE)!=SHA:raise RuntimeError('The frozen master changed.')
    if bool(args.gear)!=bool(args.gear_sha256):raise RuntimeError('Supply both candidate gear path and SHA.')
    if args.gear and r.digest(args.gear)!=args.gear_sha256.lower():raise RuntimeError('Candidate gear SHA mismatch.')
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE),load_ui=False)
    rig=bpy.data.objects['RaccoonRig'];body=bpy.data.objects['RaccoonBody'];rows=[];rear=[];contacts=[]
    original_core=c.core_signature();original_bones=c.bone_signature(rig);original_drivers=c.face_driver_signature()
    if args.gear:
        c.attach_gear(args.gear.absolute(),rig);c.visibility(rig)
    # Head fitting uses the complete body, independent of wardrobe masks.
    for modifier in body.modifiers:
        if modifier.type=='MASK':
            for path in ('show_viewport','show_render'):
                try:modifier.driver_remove(path)
                except TypeError:pass
                setattr(modifier,path,False)
    prefixes=('Curved cheek boom','Short flat matte microphone capsule','Snug angled temple strap',
              'Smooth rounded outer arch','Distinct arch underside padding','Readable oval cushion',
              'Slim tall charcoal cup','Clean upper yoke','Recessed optic','Independent paired optical frame',
              'Paired olive mounting rail','Small central mount','Compact','Short central mount foot')
    for headset in (1,2):
        for pose,values in [('neutral',{}),('jaw-half',{'JawOpen':.5}),('jaw-full-smile',{'JawOpen':1.,'MouthSmile':.6})]:
            c.neutral();c.controls(rig,{'Top':0,'CargoPants':0,'Vest':0,'Headset':headset});c.set_face(values)
            rig.update_tag();bpy.context.view_layer.update()
            tree=c.evaluated_tree(body);active='Headset_Teal' if headset==1 else 'Headset_B'
            whisker_tree=c.evaluated_tree(bpy.data.objects['Whiskers']) if 'Whiskers' in bpy.data.objects else None
            contacts.append({'headset':headset,'pose':pose,
                             'components':{name:c.overlap_components(bpy.data.objects[name],tree) for name in ('Goggles',active)},
                             'whisker_contacts':{name:c.overlap_components(bpy.data.objects[name],whisker_tree) for name in ('Goggles',active)} if whisker_tree else None})
            for name in ('Goggles',active):
                obj=bpy.data.objects[name];ev=obj.evaluated_get(bpy.context.evaluated_depsgraph_get());mesh=ev.to_mesh()
                try:
                    points=[ev.matrix_world@v.co for v in mesh.vertices]
                    for group in obj.vertex_groups:
                        if not group.name.startswith(prefixes):continue
                        selected=[v.index for v in obj.data.vertices if any(g.group==group.index and g.weight>.5 for g in v.groups)]
                        distances=[]
                        for i in selected:
                            point,normal,_,distance=tree.find_nearest(points[i])
                            signed=distance if (points[i]-point).dot(normal)>=0 else -distance
                            distances.append(signed)
                        rows.append({'headset':headset,'pose':pose,'slot':name,'component':group.name,
                                     'vertices':len(selected),'minimum_signed_vertex_gap_mm':min(distances)*1000,
                                     'minimum_unsigned_vertex_gap_mm':min(abs(d) for d in distances)*1000,
                                     'negative_nearest_normal_samples':sum(d<-.00005 for d in distances)})
                        if whisker_tree and group.name.startswith(('Curved cheek boom','Short flat matte microphone capsule')):
                            rows[-1]['minimum_unsigned_whisker_vertex_gap_mm']=min(whisker_tree.find_nearest(points[i])[3] for i in selected)*1000
                        if group.name=='Snug angled temple strap':
                            values=[]
                            for k in range(0,len(selected),4):
                                section=[points[i] for i in selected[k:k+4]]
                                center=sum(section,Vector())/4;angle=math.atan2(center.x,-(center.y+.012))%math.tau
                                if not 2.65<=angle<=math.tau-2.65:continue
                                direction=Vector((center.x,center.y+.012,0));radius=direction.length;direction.normalize()
                                body_radius=max(r.outer_radius(tree,Vector((0,-.012,z)),direction) for z in (min(p.z for p in section),center.z,max(p.z for p in section)))
                                if body_radius>0:values.append({'angle_degrees':math.degrees(angle),'inner_radial_gap_mm':(radius-.0018-body_radius)*1000})
                            rear.append({'headset':headset,'pose':pose,'samples':values,
                                         'minimum_gap_mm':min(v['inner_radial_gap_mm'] for v in values),
                                         'maximum_gap_mm':max(v['inner_radial_gap_mm'] for v in values)})
                finally:ev.to_mesh_clear()
    if c.core_signature()!=original_core or c.bone_signature(rig)!=original_bones or c.face_driver_signature()!=original_drivers:
        raise RuntimeError('Read-only fitting changed protected body data.')
    result={'source':str(SOURCE),'source_sha256':SHA,'gear':str(args.gear) if args.gear else 'Saved master gear',
            'gear_sha256':args.gear_sha256,'measurements':rows,'rear_strap_standoff':rear,'triangle_contacts':contacts,
            'scope':'Nearest-face vertex distances in millimeters. Normal signs are not a watertight inside/outside test. Triangle overlaps are reported separately.',
            'source_unchanged':r.digest(SOURCE)==SHA,
            'gear_unchanged':r.digest(args.gear)==args.gear_sha256.lower() if args.gear else True}
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'precise-gear-fit.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    critical=[row for row in rows if row['component'].startswith(('Curved cheek boom','Short flat matte microphone capsule','Snug angled temple strap','Smooth rounded outer arch','Distinct arch underside padding'))]
    print('V05_PRECISE_FIT '+json.dumps(critical),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--source',type=Path,default=SOURCE)
    parser.add_argument('--source-sha256',default=SHA);parser.add_argument('--report-dir',type=Path,default=OUT)
    parser.add_argument('--gear',type=Path);parser.add_argument('--gear-sha256')
    run(parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []))
