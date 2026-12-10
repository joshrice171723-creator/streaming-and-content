"""Derive a material-only rail and backing comparison from immutable gear v3."""
import hashlib
import json
from pathlib import Path

import bpy

BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
SOURCE=BUILD/'Raccoon - Headgear Stage 5 v3.blend'
SOURCE_SHA='6dd638b6e6430a70c263b3e4dfca319009fdb1e175c3f7279fe4e547d4bd0643'
TARGET=BUILD/'Raccoon - Headgear Stage 5 v4.blend'
OUT=ACTIVE/'05 - Review Previews'/'Private Preview v4'/'Stage 5 - Rail Finish v4'


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def geometry(obj):
    return {'positions':[tuple(v.co) for v in obj.data.vertices],
            'faces':[tuple(p.vertices) for p in obj.data.polygons],
            'colors':{a.name:[tuple(d.color) for d in a.data] for a in obj.data.color_attributes}}


def color(hex_value):
    srgb=[int(hex_value[i:i+2],16)/255 for i in (0,2,4)]
    return tuple(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in srgb)+(1.,)


def run():
    if TARGET.exists():raise RuntimeError('Gear v4 already exists. Preserve it.')
    if digest(SOURCE)!=SOURCE_SHA:raise RuntimeError('Gear v3 SHA mismatch.')
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE),load_ui=False)
    slots=('Goggles','Headset_Teal','Headset_B')
    before={name:geometry(bpy.data.objects[name]) for name in slots}
    obj=bpy.data.objects['Goggles'];changes=[]
    for prefixes,hex_value,label in (
        (('Independent paired optical frame',),'202923','Satin graphitic olive backing v4'),
        (('Paired olive mounting rail','Small central mount'),'28332B','Satin graphitic olive rail v4')):
        groups=[g for g in obj.vertex_groups if g.name.startswith(prefixes)]
        if not groups:raise RuntimeError('Missing rail or backing component group.')
        indices={g.index for g in groups}
        selected={v.index for v in obj.data.vertices if any(g.group in indices and g.weight>.5 for g in v.groups)}
        faces=[p for p in obj.data.polygons if set(p.vertices).issubset(selected)]
        if not faces:raise RuntimeError('No rail or backing faces selected.')
        old=obj.data.materials[faces[0].material_index]
        mat=old.copy();mat.name=label;mat.diffuse_color=color(hex_value)
        bs=mat.node_tree.nodes['Principled BSDF']
        if bs.inputs['Base Color'].is_linked:raise RuntimeError('The selected hardware color is not constant.')
        bs.inputs['Base Color'].default_value=color(hex_value)
        bs.inputs['Roughness'].default_value=.70
        bs.inputs['Metallic'].default_value=.03
        bs.inputs['Specular IOR Level'].default_value=.22
        obj.data.materials.append(mat);index=len(obj.data.materials)-1
        for face in faces:face.material_index=index
        changes.append({'components':[g.name for g in groups],'polygons':len(faces),
                        'prior_material':old.name,'new_material':mat.name,'new_srgb_hex':hex_value,
                        'roughness':.70,'metallic':.03})
    if any(geometry(bpy.data.objects[name])!=before[name] for name in slots):raise RuntimeError('A geometry or optic color attribute changed.')
    if any(obj.type=='ARMATURE' for obj in bpy.context.scene.objects):raise RuntimeError('Standalone gear must remain unbound.')
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(TARGET))
    OUT.mkdir(parents=True,exist_ok=True)
    report={'source':str(SOURCE),'source_sha256':SOURCE_SHA,'output':str(TARGET),'output_sha256':digest(TARGET),
            'changes':changes,'all_geometry_and_optic_gradient_exact':True,'both_headsets_unchanged':True,
            'four_optics_and_pair_layout_unchanged':True,'strap_geometry_unchanged':True,
            'source_unchanged':digest(SOURCE)==SOURCE_SHA,
            'scope':'Material-only comparison candidate. Final V05 clearance and portrait review remain.'}
    (OUT/'material-change.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('RAIL_FINISH_V4 '+json.dumps(report),flush=True)


if __name__=='__main__':run()
