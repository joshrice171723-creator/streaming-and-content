"""Create the second immutable V06 portrait checkpoint.

Use continuous world marking fields. Keep per-chart visible-color gutters.
Do not release the new opening until its exact motion audit passes.
"""
import hashlib
import importlib.util
import json
import math
from pathlib import Path

import bpy
import numpy as np

BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
SOURCE=BUILD/'Raccoon - Finished Face v06 Candidate 01.blend'
EXPECTED='50799c445da532a54a83df265dffd86b2754a5538044edb995b1212bf6c4c755'
TARGET=BUILD/'Raccoon - Finished Face v06 Candidate 02.blend'
REVIEW=ACTIVE/'05 - Review Previews'/'Private Preview v4'
OUT=REVIEW/'Reference Face v06'/'Candidate 02'
MAPS=BUILD/'Finished Face Maps v06'

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module

V6=load('v06_geometry_checkpoint',BUILD/'build_reference_v06.py')
P,V5=V6.P,V6.V5

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def curve(x,knots,values):
    knots,values=np.array(knots),np.array(values)
    slope=np.gradient(values,knots)
    i=np.clip(np.searchsorted(knots,x)-1,0,len(knots)-2)
    width=knots[i+1]-knots[i]
    t=np.clip((x-knots[i])/width,0.,1.)
    return (2*t**3-3*t**2+1)*values[i]+(t**3-2*t**2+t)*width*slope[i]+(-2*t**3+3*t**2)*values[i+1]+(t**3-t*t)*width*slope[i+1]

def paint(points,source_rgb,normals,eye_weight):
    x,y,z=np.moveaxis(points,-1,0)
    ax=np.abs(x-.0003)
    charcoal,mask,cheek,muzzle=(P.rgb(P.PALETTE[n]) for n in ('charcoal','mask','cheek','muzzle'))
    color=P.decode(source_rgb)
    front=1-P.smooth(.085,.145,y)
    face=P.smooth(.799,.822,z)*(1-P.smooth(.969,.989,z))*front
    color=P.blend(color,charcoal,face*.98)
    # A single tapered mask runs under the brow and into the broad cheek.
    top=curve(ax,[0.,.016,.035,.062,.090,.122,.155,.205],[.921,.932,.939,.939,.933,.918,.895,.875])
    bottom=curve(ax,[0.,.025,.055,.085,.115,.150,.205],[.831,.825,.817,.818,.825,.840,.861])
    marking=P.smooth(bottom-.001,bottom+.001,z)*(1-P.smooth(top-.001,top+.001,z))
    marking*=P.smooth(.010,.021,ax)*front
    color=P.blend(color,mask,marking)
    # Four deliberate color tiers follow the jaw through the outer tuft volumes.
    tier_window=P.smooth(.083,.111,ax)*(1-P.smooth(.211,.232,ax))*P.smooth(.794,.814,z)*(1-P.smooth(.961,.979,z))*front
    tiers=np.zeros_like(z)
    for height,width in ((.939,.0155),(.905,.0170),(.870,.0175),(.835,.0160)):
        center=height-.285*(ax-.108)
        tiers=np.maximum(tiers,1-P.smooth(width*.44,width*.56,np.abs(z-center)))
    cheek_tint=cheek*.60+muzzle*.40
    color=P.blend(color,cheek_tint,tiers*tier_window)
    # One broad inward stroke replaces the broken high painted arc.
    brow_center=curve(ax,[.010,.025,.050,.080,.110,.150],[.936,.941,.944,.938,.926,.911])
    brow_width=curve(ax,[.010,.025,.050,.080,.110,.150],[0.,.007,.011,.012,.009,0.])
    brow=(1-P.smooth(brow_width*.46,brow_width*.54+.00035,np.abs(z-brow_center)))
    brow*=P.smooth(.011,.020,ax)*(1-P.smooth(.135,.151,ax))*(1-P.smooth(-.075,-.025,y))
    color=P.blend(color,muzzle,brow)
    # The tapered cream bridge flows into both pads. No projected oval is used.
    cream_top=curve(ax,[0.,.017,.036,.060,.080,.100],[.886,.878,.869,.850,.829,.811])
    cream_bottom=curve(ax,[0.,.025,.055,.078,.100],[.771,.775,.784,.804,.815])
    cream=P.smooth(cream_bottom-.001,cream_bottom+.001,z)*(1-P.smooth(cream_top-.001,cream_top+.001,z))
    cream*=(1-P.smooth(.092,.105,ax))*(1-P.smooth(-.150,-.126,y))
    color=P.blend(color,muzzle,cream)
    # The connected lids retain a coherent dark matte rim.
    color=P.blend(color,mask,np.clip(eye_weight,0.,1.))
    return color

def geometry(body):
    mesh=body.data;rig=bpy.data.objects['RaccoonRig']
    states={k.name:np.array([v.co[:] for v in k.data]) for k in mesh.shape_keys.key_blocks}
    original={name:p.copy() for name,p in states.items()}
    for side,rs in [('L',10230),('R',10678)]:
        center=np.array(rig.data.bones['Eye_'+side].head_local[:])+np.array((0.,.0035,0.))
        sign=np.sign(center[0]-.0003);rim=list(body['V4 eye rim '+side]);start=min(rim)-320
        weight=np.zeros(len(mesh.vertices))
        for row,w in enumerate((0.,.24,.48,.72,.89,1.)):
            weight[start+row*64:start+(row+1)*64]=w
        for row in range(7):
            weight[rs+row*64:rs+(row+1)*64]=1-(row+1)/7
        theta=sign*math.radians(20)*weight;c,s=np.cos(theta),np.sin(theta)
        for points in states.values():
            dx,dy=points[:,0]-center[0],points[:,1]-center[1]
            points[:,0]=center[0]+c*dx-s*dy
            points[:,1]=center[1]+s*dx+c*dy
    p=original['Basis'];x,y,z=p.T;ax=np.abs(x-.0003)
    pad=np.exp(-((ax-.037)/.034)**2-((z-.842)/.025)**2)
    pad*=P.smooth(.813,.827,z)*(1-P.smooth(.865,.886,z))
    pad*=P.smooth(.009,.022,ax)*(1-P.smooth(.085,.105,ax))*(1-P.smooth(-.168,-.120,y))
    delta=np.stack((np.sign(x-.0003)*.0022*pad,-.0028*pad,.0008*pad),axis=1)
    delta[8581:9349]=0.;delta[10230:]=0.
    for name,points in states.items():
        points+=delta
        for entry,point in zip(mesh.shape_keys.key_blocks[name].data,points):entry.co=point
    for v,p in zip(mesh.vertices,states['Basis']):v.co=p
    mesh.update()
    return original,states

def build():
    if TARGET.exists() or digest(SOURCE)!=EXPECTED:
        raise RuntimeError('Candidate 01 changed or Candidate 02 exists.')
    OUT.mkdir(parents=True,exist_ok=True);MAPS.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE),load_ui=False)
    body=bpy.data.objects['RaccoonBody'];mesh=body.data
    before=V6.source_snapshot(body,bpy.data.objects['RaccoonRig'])
    original,states=geometry(body)
    head_index=next(i for i,m in enumerate(mesh.materials) if m and m.name=='RaccoonFace_PBR')
    source_image=next(n.image for n in mesh.materials[head_index].node_tree.nodes if n.type=='TEX_IMAGE' and 'BaseColor' in n.image.name)
    head_source=P.image_pixels(source_image)
    body_image=next(n.image for n in mesh.materials[0].node_tree.nodes if n.type=='TEX_IMAGE' and 'BaseColor' in n.image.name)
    body_source=P.image_pixels(body_image)
    old_uv=np.array([v.uv[:] for v in mesh.uv_layers[P.FACE_UV].data])
    selected={p.index for p in mesh.polygons if p.material_index==head_index}
    V5.paint=paint;V5.MAPS=MAPS
    create=P.create_image
    def named_image(name,values,path,data=False):
        return create(name.replace('v05','v06'),values,Path(str(path).replace('v05.png','v06.png')),data)
    V5.P.create_image=named_image
    base,rough,atlas=V5.bake(body,head_source,body_source,old_uv,selected,selected)
    P.pbr(mesh.materials[head_index],base,P.FACE_UV,.80,rough)
    V5.neutral()
    after=V6.source_snapshot(body,bpy.data.objects['RaccoonRig'])
    for name in ('topology','weights','bones','other','covers'):
        if before[name]!=after[name]:raise RuntimeError('A protected contract changed: '+name)
    mask=json.loads((ACTIVE/'04 - Wardrobe and Props'/'Wardrobe - Final Fit'/'garment-body-coverage.json').read_text(encoding='utf-8-sig'))
    protected=sorted(set().union(*mask['garments'].values()))
    for key in mesh.shape_keys.key_blocks:
        if not np.array_equal(original[key.name][protected],np.array([v.co[:] for v in key.data])[protected]):
            raise RuntimeError('A covered point changed: '+key.name)
    if not np.array_equal(before['uv'][0],after['uv'][0]):raise RuntimeError('The original Tencent UV changed.')
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.file.pack_all();bpy.ops.wm.save_as_mainfile(filepath=str(TARGET))
    report={'source':str(SOURCE),'source_sha256':EXPECTED,'target':str(TARGET),'sha256':digest(TARGET),'source_unchanged':digest(SOURCE)==EXPECTED,
            'aperture_outward_degrees':20,'eye_globe_from_C01_unchanged':True,'protected_points_exact_all_states':len(protected),
            'extra_pad_front_max_m':.0028,'atlas':atlas,'scope':'Paint and portrait checkpoint. Exact motion fitting remains pending.',
            'maps':[{'file':p.name,'sha256':digest(p)} for p in MAPS.glob('*.png')]}
    (OUT/'build-report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('V06_CANDIDATE_02_SAVED '+json.dumps(report),flush=True)

def render():
    V6.TARGET=TARGET;V6.OUT=OUT;V6.render()

if __name__=='__main__':
    build();render()
