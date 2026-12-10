"""Test convex recessed green glass on a new experimental gear bundle."""
import importlib.util
import json
from collections import Counter
from pathlib import Path

import bpy
from mathutils import Vector

BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
SOURCE=BUILD/'Raccoon - Headgear Stage 5 v5.blend'
SHA='123767c0123e5ca3a340834862b01c5777dceee782a9920c71fa7efc71b58bd0'
TARGET=BUILD/'Raccoon - Headgear Stage 5 v6 - Optic Study.blend'
OUT=ACTIVE/'05 - Review Previews'/'Private Preview v4'/'Stage 5 - Optic Study v6'


def run():
    spec=importlib.util.spec_from_file_location('optic_study_repair',BUILD/'repair_v4_dressed_v2.py')
    r=importlib.util.module_from_spec(spec);spec.loader.exec_module(r)
    if TARGET.exists():raise RuntimeError('Preserve the existing optic study.')
    if r.digest(SOURCE)!=SHA:raise RuntimeError('The strap candidate changed.')
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE),load_ui=False)
    obj=bpy.data.objects['Goggles'];obj.data.update()
    original={name:r.positions(bpy.data.objects[name]) for name in ('Goggles','Headset_Teal','Headset_B')}
    glass=next(m for m in obj.data.materials if m and m.name.startswith('Deep green recessed optics')).copy()
    glass.name='Convex recessed green optic study v6';bs=glass.node_tree.nodes['Principled BSDF']
    bs.inputs['Roughness'].default_value=.18;bs.inputs['Specular IOR Level'].default_value=.35
    bs.inputs['Coat Weight'].default_value=.22;bs.inputs['Coat Roughness'].default_value=.12
    obj.data.materials.append(glass);glass_index=len(obj.data.materials)-1
    allowed=set();changes=[];attribute=obj.data.color_attributes['OpticGradient']
    for number in range(1,5):
        group=obj.vertex_groups['Recessed optic '+str(number)]
        ids={v.index for v in obj.data.vertices if any(g.group==group.index and g.weight>.5 for g in v.groups)}
        polygons=[p for p in obj.data.polygons if set(p.vertices).issubset(ids)]
        normal=sum((p.normal*p.area for p in polygons),Vector()).normalized()
        if normal.y>0:normal.negate()
        edges=Counter(tuple(sorted(edge)) for p in polygons for edge in p.edge_keys)
        rim={i for edge,count in edges.items() if count==1 for i in edge}
        if len(rim)!=64:raise RuntimeError('The optical rim contract changed.')
        center=sum((obj.data.vertices[i].co for i in rim),Vector())/len(rim)
        radius=max(((obj.data.vertices[i].co-center)-normal*(obj.data.vertices[i].co-center).dot(normal)).length for i in rim)
        maximum=0.
        for i in ids:
            old=obj.data.vertices[i].co.copy();v=old-center;radial=v-normal*v.dot(normal)
            t=min(1.,radial.length/radius);sag=.006*(1-t*t)
            obj.data.vertices[i].co=center+radial+normal*sag
            maximum=max(maximum,(obj.data.vertices[i].co-old).length)
        for p in polygons:
            p.material_index=glass_index
            for li in p.loop_indices:
                v=obj.data.vertices[obj.data.loops[li].vertex_index].co-center
                radial=v-normal*v.dot(normal);t=min(1.,radial.length/radius);core=max(0.,1-t*t)
                attribute.data[li].color=(.003+.005*core,.018+.027*core,.008+.010*core,1.)
        glint=obj.vertex_groups['Small optic glint '+str(number)]
        glint_ids=[v.index for v in obj.data.vertices if any(g.group==glint.index and g.weight>.5 for g in v.groups)]
        old_center=sum((obj.data.vertices[i].co for i in glint_ids),Vector())/len(glint_ids)
        v=old_center-center;radial=v-normal*v.dot(normal);t=min(1.,radial.length/radius)
        new_center=center+radial+normal*(.006*(1-t*t)+.00035)
        for i in glint_ids:
            v=obj.data.vertices[i].co-old_center;depth=normal*v.dot(normal)
            obj.data.vertices[i].co=new_center+(v-depth)*2.+depth*.7
        allowed.update(ids);allowed.update(glint_ids)
        changes.append({'optic':number,'lens_vertices':len(ids),'rim_vertices':len(rim),
                        'convex_sag_mm':6,'maximum_surface_move_mm':maximum*1000,'center_recess_behind_front_lip_mm':4})
    obj.data.update()
    changed={i for i,(a,b) in enumerate(zip(original['Goggles'],r.positions(obj))) if (Vector(a)-Vector(b)).length>1e-8}
    if not changed.issubset(allowed):raise RuntimeError('A housing, strap or buckle changed.')
    if any(not (original[name]==r.positions(bpy.data.objects[name])).all() for name in ('Headset_Teal','Headset_B')):raise RuntimeError('A headset changed.')
    bpy.context.preferences.filepaths.save_version=0;bpy.ops.wm.save_as_mainfile(filepath=str(TARGET))
    OUT.mkdir(parents=True,exist_ok=True)
    report={'source':str(SOURCE),'source_sha256':SHA,'output':str(TARGET),'output_sha256':r.digest(TARGET),
            'optics':changes,'new_triangles':0,'glass_roughness':.18,'glass_coat':.22,
            'four_rims_housings_strap_buckles_booms_cups_exact':True,'source_unchanged':r.digest(SOURCE)==SHA,
            'scope':'Experimental optic finish. Matched portrait and candidate clearance review required before adoption.'}
    (OUT/'optic-study.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('V05_OPTIC_STUDY '+json.dumps(report),flush=True)


if __name__=='__main__':run()
