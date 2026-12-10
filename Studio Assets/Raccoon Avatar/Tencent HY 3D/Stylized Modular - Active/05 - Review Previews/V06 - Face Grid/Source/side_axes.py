from pathlib import Path
import runpy,bpy,math
from mathutils import Vector,Matrix
D=Path(__file__).parent
base=(D/'project.py').read_text(encoding='utf-8')
body=base[base.index('def project('):base.index('g[\'library\'](project)')]
exec(base[:base.index('def project(')])
exec(body.replace('1282','width').replace('1106','height'))
def audit(rev,full,rig):
    global width,height
    cam=rev.camera
    scale=cam.data.ortho_scale
    H=g['head'](rig)
    for yaw in [0,-90,90]:
        width,height=(800,690) if yaw==0 else (928,801)
        a=math.radians(yaw)
        d=Vector((-math.sin(a),0,math.cos(a)))
        u=Vector((0,1,0))
        r=u.cross(d).normalized()
        cam.location=H@(r*(-.0019)+u*.154414+1.2*d)
        cam.rotation_euler=(H.to_quaternion()@Matrix((r,u,d)).transposed().to_quaternion()).to_euler()
        cam.data.ortho_scale=scale*(1.04*1.16 if yaw else 1.017)
        cam.data.shift_x=(.066 if yaw>0 else -.066) if yaw else 0.
        bpy.context.view_layer.update()
        project(rev,full,rig)
        g['stamp'](report,D/('ridges '+str(yaw)+'.json'))
g['library'](audit)
