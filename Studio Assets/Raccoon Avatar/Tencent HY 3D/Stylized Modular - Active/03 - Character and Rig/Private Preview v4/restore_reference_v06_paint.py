"""Keep C02 geometry. Restore V05 markings and trim only inner-cheek flecks."""
import hashlib,importlib.util,json
from pathlib import Path
import bpy,numpy as np

BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
SOURCE=BUILD/'Raccoon - Finished Face v06 Candidate 02.blend'
EXPECTED='1214446479ce041e3077652ccf6c5699ad7a0d6a53d005629b65c11adae34f19'
TARGET=BUILD/'Raccoon - Finished Face v06 Candidate 03.blend'
REVIEW=ACTIVE/'05 - Review Previews'/'Private Preview v4'
OUT=REVIEW/'Reference Face v06'/'Candidate 03'
MAPS=BUILD/'Finished Face Maps v06 Candidate 03'
V05_MAP=BUILD/'Finished Face Maps v05'/'Raccoon Face BaseColor v05.png'
def load(name,path):
    s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
V6=load('v06_restore_geometry',BUILD/'build_reference_v06.py')
V5,P=V6.V5,V6.P
C2=load('v06_curve_helper',BUILD/'paint_reference_v06.py')
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def paint(points,source_rgb,normals,eye_weight):
    x,y,z=np.moveaxis(points,-1,0);ax=np.abs(x-.0003)
    color=P.decode(source_rgb)
    # Follow the existing sculpted pale lobes. Keep the cheek under each eye dark.
    edge=C2.curve(z,[.825,.846,.877,.906,.930,.950],[.082,.106,.133,.127,.105,.072])
    inner=P.smooth(.078,.093,ax)*(1-P.smooth(edge-.0022,edge+.0022,ax))
    inner*=P.smooth(.834,.851,z)*(1-P.smooth(.929,.943,z))*(1-P.smooth(-.035,.055,y))
    color=P.blend(color,P.rgb(P.PALETTE['mask']),inner*.96)
    # Slightly unify the original outer pale lobes. Do not create new stripes.
    outer=P.smooth(.122,.151,ax)*P.smooth(.814,.837,z)*(1-P.smooth(.946,.967,z))*(1-P.smooth(.100,.155,y))
    luminance=np.sum(color*np.array((.2126,.7152,.0722)),axis=-1)
    pale=P.smooth(.18,.34,luminance)
    tint=P.rgb(P.PALETTE['cheek'])*.35+P.rgb(P.PALETTE['muzzle'])*.65
    color=P.blend(color,tint,outer*pale*.18)
    return color

def build():
    if TARGET.exists() or digest(SOURCE)!=EXPECTED or digest(V05_MAP)!='977fe9202ff7619764a234d327620681a145f603835b81fd2235c1d0a4654809':
        raise RuntimeError('An input changed or C03 already exists.')
    OUT.mkdir(parents=True,exist_ok=True);MAPS.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE),load_ui=False)
    body=bpy.data.objects['RaccoonBody'];mesh=body.data
    original={k.name:np.array([v.co[:] for v in k.data]) for k in mesh.shape_keys.key_blocks}
    head_index=next(i for i,m in enumerate(mesh.materials) if m and m.name=='RaccoonFace_PBR')
    image=bpy.data.images.load(str(V05_MAP),check_existing=False)
    source=P.image_pixels(image)
    old_uv=np.array([v.uv[:] for v in mesh.uv_layers[P.FACE_UV].data])
    selected={p.index for p in mesh.polygons if p.material_index==head_index}
    V5.paint=paint;V5.MAPS=MAPS
    create=P.create_image
    def named(name,values,path,data=False):
        return create(name.replace('v05','v06 C03'),values,Path(str(path).replace('v05.png','v06 C03.png')),data)
    V5.P.create_image=named
    base,rough,atlas=V5.bake(body,source,source,old_uv,selected,selected)
    P.pbr(mesh.materials[head_index],base,P.FACE_UV,.80,rough)
    V5.neutral()
    if any(not np.array_equal(original[k.name],np.array([v.co[:] for v in k.data])) for k in mesh.shape_keys.key_blocks):raise RuntimeError('Geometry changed during paint.')
    bpy.context.preferences.filepaths.save_version=0;bpy.ops.file.pack_all();bpy.ops.wm.save_as_mainfile(filepath=str(TARGET))
    report={'source':str(SOURCE),'source_sha256':EXPECTED,'target':str(TARGET),'sha256':digest(TARGET),'source_unchanged':digest(SOURCE)==EXPECTED,
            'paint_base':str(V05_MAP),'paint_base_sha256':digest(V05_MAP),'geometry_all_states_exact_C02':True,'atlas':atlas,
            'changes':'Restore V05 bowl, tapered bridge and lobes. Trim only pale inner-cheek flecks. Unify outer pale lobe tint by 18%.',
            'maps':[{'file':p.name,'sha256':digest(p)} for p in MAPS.glob('*.png')]}
    (OUT/'build-report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('V06_C03_RESTORED '+json.dumps(report),flush=True)

if __name__=='__main__':
    build();V6.TARGET=TARGET;V6.OUT=OUT;V6.render()
