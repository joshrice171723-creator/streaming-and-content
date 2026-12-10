from pathlib import Path
import runpy,bpy,math,json
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
D=Path(__file__).parent
g=runpy.run_path("C:/Users/joshr/Desktop/Streaming & Content/Studio Assets/Raccoon Avatar/Tencent HY 3D/Stylized Modular - Active/05 - Review Previews/V06 - Mouth and Teeth/native.py")
C=Path("C:/Users/joshr/Desktop/Streaming & Content/Studio Assets/Raccoon Avatar/Tencent HY 3D/Stylized Modular - Active/05 - Review Previews/V06 - Cheek Tips T01/Checks")
source=g['read'](C/'final02.json')
sculpt=g['read'](C/'Shape.json')
report={'checkpoint':g['sha'](g['DEST']),'guides':{}}
assert report['checkpoint']==source['fileHash']
def project(rev,full,rig):
    for focus in ['Goggles','Headphones']:g['get'](rev,'Slot | '+focus).hide_render=True
    rev.render.resolution_x=1282;rev.render.resolution_y=1106;rev.render.resolution_percentage=100
    bpy.context.view_layer.update()
    dg=bpy.context.evaluated_depsgraph_get()
    def capture(k,o,ridge):
        ev=o.evaluated_get(dg)
        def screen(i):
            co=ev.matrix_world@ev.data.vertices[int(i)].co
            p=world_to_camera_view(rev,rev.camera,co)
            return [round(p.x*1282,2),round((1-p.y)*1106,2)]
        report['guides'][k]={'object':o.name,'ridge':[screen(i) for i in ridge]}
    for n,path,prefix in [('near',"C:/Users/joshr/Desktop/Streaming & Content/Studio Assets/Raccoon Avatar/Tencent HY 3D/Stylized Modular - Active/05 - Review Previews/V06 - Cheek Reconstruction R01/Development/sculpt07.json",'Approved | '),('far',"C:/Users/joshr/Desktop/Streaming & Content/Studio Assets/Raccoon Avatar/Tencent HY 3D/Stylized Modular - Active/05 - Review Previews/V06 - Cheek Reconstruction R02/Development/sculpt06.json",'')]:
        assert g['sha'](Path(path))==sculpt[n]
        for m in g['read'](Path(path))['meshes']:
            name=prefix+m['name']
            obj=g['get'](rev,'R02 | '+name)
            assert g['F']['signature'](obj.data)==source['parts'][name]['mesh']
            for part in (['Upper','Middle','Lower'] if m['tier']=='mask' else ['']):
                ridge=m['groups'][part+'Ridge'];tip=m['groups'][part+'Tip'][0]
                if ridge[0]==tip:ridge=ridge[::-1]
                if ridge[-1]!=tip:
                    if abs(tip-ridge[0])<abs(tip-ridge[-1]):ridge=ridge[::-1]
                    ridge=ridge+[tip]
                capture((n+' '+m['name']+' '+part).strip(),obj,ridge)
    for obj in rev.objects:
        if obj.get('insert'):
            count=len(obj.data.vertices)
            assert count==466
            capture(obj.name,obj,[0]+[5+i*16 for i in range(29)]+[count-1])
    assert len(report['guides'])==28
g['library'](project)
report['restored']=True
g['stamp'](report,D/'projected.json')
