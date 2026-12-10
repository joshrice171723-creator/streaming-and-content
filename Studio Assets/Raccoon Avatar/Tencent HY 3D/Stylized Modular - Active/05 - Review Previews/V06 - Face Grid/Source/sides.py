from pathlib import Path
import runpy,bpy
g=runpy.run_path("C:/Users/joshr/Desktop/Streaming & Content/Studio Assets/Raccoon Avatar/Tencent HY 3D/Stylized Modular - Active/05 - Review Previews/V06 - Mouth and Teeth/native.py")
D=Path(__file__).parent
receipt={'renders':{},'frame':153,'checkpoint':g['sha'](g['DEST'])}
def study(rev,full,rig):
    for name in ('Headphones','Goggles'):g['get'](rev,'Slot | '+name).hide_render=True
    bpy.context.view_layer.update()
    snap=g['F']['snap'];snap.__globals__['REVIEW']=D
    rev.camera.data.ortho_scale*=1.16
    for yaw in (-90,90):
        rev.camera.data.shift_x=0.066*(1 if yaw>0 else -1)
        snap(rev,rig,receipt,'Profile '+str(yaw),yaw,928,5)
g['library'](study)
receipt['restored']=True
g['stamp'](receipt,D/'sides.json')
