import bpy
import json
import math
from pathlib import Path
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

OUT=Path(__file__).resolve().parent
SOURCE=OUT/'Headgear - Paired Final Fit.blend'
TARGET=OUT/'Headgear - Paired Mouth Clearance.blend'
bpy.ops.wm.open_mainfile(filepath=str(SOURCE))
body=bpy.data.objects['REFERENCE_Slim_UV_Body']
goggles=bpy.data.objects['Goggles']
headsets=[bpy.data.objects[n] for n in ('Headset_Teal','Headset_B')]
def central_count(obj):
    return sum(abs(v.co.x)<.06 and v.co.y<-.20 and .755<v.co.z<.84 for v in obj.data.vertices)
def tree(obj):
    return BVHTree.FromPolygons([v.co for v in obj.data.vertices],[tuple(p.vertices) for p in obj.data.polygons])
report={}
for obj in headsets:
    before=central_count(obj)
    moved=0
    for vertex in obj.data.vertices:
        p=vertex.co
        weight=min(1,max(0,(-p.y-.17)/.09))
        if weight==0 or p.z>.86 or p.z<.74:
            continue
        if obj.name=='Headset_Teal' and p.x>-.14:
            p.x+=( -.14+.30*(p.x+.14)-p.x)*weight
            moved+=1
        elif obj.name=='Headset_B' and p.x<.14:
            original_x=p.x
            p.x+=(.14+.25*(p.x-.14)-p.x)*weight
            shrink=min(1,max(0,(.05-original_x)/.07))*weight
            p.z=.791+(p.z-.791)*(1-.4*shrink)
            p.y=-.316+(p.y+.316)*(1-.25*shrink)
            moved+=1
    obj.data.update()
    after=central_count(obj)
    assert after==0,(obj.name,after)
    assert obj.matrix_world==Matrix.Identity(4)
    report[obj.name]={'central_lip_region_vertices_before':before,'central_lip_region_vertices_after':after,'boom_vertices_adjusted':moved,'body_intersections':len(tree(obj).overlap(tree(body))),'goggle_intersections':len(tree(obj).overlap(tree(goggles)))}
    assert report[obj.name]['body_intersections']==0,report[obj.name]
    assert report[obj.name]['goggle_intersections']==0,report[obj.name]
    points=[v.co for v in obj.data.vertices if v.co.y<-.27 and .755<v.co.z<.84]
    report[obj.name]['forward_boom_x_bounds_m']=[min(p.x for p in points),max(p.x for p in points)]
bpy.ops.wm.save_as_mainfile(filepath=str(TARGET))
(OUT/'mouth-clearance-report.json').write_text(json.dumps({'source':SOURCE.name,'target':TARGET.name,'central_lip_test':{'abs_x_below_m':.06,'y_below_m':-.20,'z_range_m':[.755,.84]},'headsets':report},indent=2)+'\n')
print('MOUTH_CLEARANCE_STABLE',json.dumps(report))
