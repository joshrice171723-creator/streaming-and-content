import bpy, json
from pathlib import Path
from mathutils import Vector
root=Path(__file__).resolve().parent
active=root.parents[1]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=str(active/'02 - Tencent Source/raccoon-slim-retopo-quads.fbx'))
obj=next(o for o in bpy.context.scene.objects if o.type=='MESH')
coords=[obj.matrix_world@v.co for v in obj.data.vertices]
report=[]
for low, high in [(0.88,0.91),(.91,.94),(.94,.97),(.97,1.0),(1.0,1.03),(1.03,1.06)]:
    vs=[v for v in coords if low<=v.z<high]
    report.append({'z':[low,high],'count':len(vs),'x':[min(v.x for v in vs),max(v.x for v in vs)],'y':[min(v.y for v in vs),max(v.y for v in vs)]})
(root/'head_fit_measurements.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report))
