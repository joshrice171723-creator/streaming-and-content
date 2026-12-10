import bpy, importlib.util, json
from pathlib import Path
from mathutils import Vector
p=Path(r'C:\Users\joshr\Desktop\Streaming & Content\Studio Assets\Raccoon Avatar\Tencent HY 3D\Stylized Modular - Active\03 - Character and Rig\Private Preview v4')
spec=importlib.util.spec_from_file_location('repair',p/'repair_v4_dressed_v2.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
bpy.ops.wm.open_mainfile(filepath=str(m.SOURCE),load_ui=False)
crew=bpy.data.objects['Crewneck'];pants=bpy.data.objects['CargoPants'];surf=m.raw_tree(pants)
rows=[]
for v in crew.data.vertices:
 x,y,z=v.co
 if z>=.465 or abs(x)>.18 or (y>.065 and abs(x)<.070):continue
 d=Vector((x,y-.013,0));radius=d.length
 if radius<.01:continue
 d.normalize();origin=Vector((0,.013,min(.400,max(.385,z))))
 outside=m.outer_radius(surf,origin,d);blend=float(1-m.smooth(.408,.465,z));shift=max(0,outside+.003-radius)*blend
 rows.append({'id':v.index,'co':list(v.co),'radius':radius,'outside':outside,'shift':shift})
rows.sort(key=lambda x:x['shift'],reverse=True)
print('HEM_DIAGNOSTIC '+json.dumps({'pants_bounds':[[min(v.co[k] for v in pants.data.vertices),max(v.co[k] for v in pants.data.vertices)] for k in range(3)],'worst_samples':rows[:20]}),flush=True)
