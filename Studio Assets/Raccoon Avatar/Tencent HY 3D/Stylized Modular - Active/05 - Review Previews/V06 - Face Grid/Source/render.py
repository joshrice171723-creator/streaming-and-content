from pathlib import Path
import bpy,os,runpy
g=runpy.run_path("C:/Users/joshr/Desktop/Streaming & Content/Studio Assets/Raccoon Avatar/Tencent HY 3D/Stylized Modular - Active/05 - Review Previews/V06 - Mouth and Teeth/native.py")
p=Path(__file__).parent
receipt={'renders':{},'frame':153,'checkpoint':g['sha'](g['DEST']),'pid':os.getpid()}
def study(rev,full,rig):
    assert rev.frame_current==153
    for label in ['Headphones','Goggles']:
        slot=g['get'](rev,'Slot | '+label)
        assert slot.instance_collection and slot.instance_collection.name.startswith(label+' | G01')
        slot.hide_render=True
    bpy.context.view_layer.update()
    snap=g['F']['snap']
    snap.__globals__['REVIEW']=p
    for yaw,width,n in [(27,1282,8),(33,900,5),(0,800,4)]:
        snap(rev,rig,receipt,'V06 '+str(yaw),yaw,width,n)
g['library'](study)
receipt['restored']=True
g['stamp'](receipt,p/'render-check.json')
