import bpy, json
from pathlib import Path
root=Path(__file__).resolve().parent
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=str(root.parents[1]/'02 - Tencent Source/raccoon-wardrobe-goggles-multiview.fbx'))
o=next(o for o in bpy.context.scene.objects if o.type=='MESH')
vs=[o.matrix_world@v.co for v in o.data.vertices]
for lo,hi in [(-.4,-.18),(-.18,0),(0,.18),(.18,.4)]:
 p=[v for v in vs if lo<v.x<hi and v.y<-.16]
 print('LENS',lo,hi,len(p),'bounds',[[min(v[i] for v in p) for i in range(3)],[max(v[i] for v in p) for i in range(3)]])
