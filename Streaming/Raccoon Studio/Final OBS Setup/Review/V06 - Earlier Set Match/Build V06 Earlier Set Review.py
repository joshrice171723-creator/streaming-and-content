"""Replace only the archived host on a saved copy of the preferred replay."""
import ctypes
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Quaternion, Vector

OUT, GLB = map(Path, sys.argv[sys.argv.index("--") + 1:])
scene=bpy.context.scene
source=Path(bpy.data.filepath)
frames=(1,47,86,138,186,216)

def sha(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle,"sha256").hexdigest()

source_hash, model_hash=sha(source),sha(GLB)
old=bpy.data.objects["RaccoonRig"]
seat=bpy.data.objects["01 Seat Swivel - animation control"]
mic=bpy.data.objects["03 Fixed Desk Microphone - no animation"]
mouse_target=bpy.data.objects["04 Fixed Mouse Wrist - x260 y792"]
can=bpy.data.objects.get("Rac_EnergyCan")
camera=scene.camera
camera_tuple=(list(camera.location),list(camera.rotation_euler),camera.data.ortho_scale)
mic_location=mic.location.copy()
base_images=[i.name for i in bpy.data.images if i.name.startswith("Motion Stage")]
scene.frame_set(1)
bpy.context.view_layer.update()

def positions(rig):
    return {b.name:rig.matrix_world @ b.head for b in rig.pose.bones}

def midpoint(dic,two):
    return (dic[two+"_L"]+dic[two+"_R"])*.5

def world_head(obj):
    return obj.matrix_world @ obj.pose.bones["Head"].matrix

def proj(point):
    ndc=world_to_camera_view(scene,camera,point)
    return [round(ndc.x*1672,2),round((1-ndc.y)*941,2)]

old_ref=positions(old)
original_head=world_head(old)
target=mouse_target.matrix_world.translation.copy()
near=min(("L","R"),key=lambda s:(old_ref["Hand_"+s]-target).length)
far="R" if near=="L" else "L"

existing=set(scene.objects)
bpy.ops.import_scene.gltf(filepath=str(GLB))
new_objects=[obj for obj in scene.objects if obj not in existing]
new=next(obj for obj in new_objects if obj.type=="ARMATURE")
bpy.context.view_layer.update()
actor_group=bpy.data.collections.new("V06 - Host Replacement Review")
scene.collection.children.link(actor_group)
placement=bpy.data.objects.new("V06 host seat mount",None)
actor_group.objects.link(placement)
placement.rotation_mode="QUATERNION"
placement.parent=seat
for obj in new_objects:
    actor_group.objects.link(obj)
    for c in list(obj.users_collection):
        if c != actor_group:
            c.objects.unlink(obj)
    if obj.parent is None:
        initial=obj.matrix_world.copy()
        obj.parent=placement
        obj.matrix_world=initial
    if obj.name in ("Headset_B","Crewneck"):
        obj.hide_render=True
for bone in new.pose.bones:
    bone.rotation_mode="QUATERNION"
bpy.context.view_layer.update()

original_collection=bpy.data.collections.get("Raccoon - Replaceable Rig")
kept_can=[]
for obj in original_collection.objects:
    if obj.type!="MESH":
        continue
    if obj.name.startswith("Rac_EnergyCan"):
        kept_can.append(obj.name)
    else:
        obj.hide_render=True
        obj.hide_viewport=True
bpy.context.view_layer.update()

def point(name,wanted):
    joint=new.pose.bones[name]
    direction=new.matrix_world.to_3x3().inverted() @ Vector(wanted)
    if direction.length<1e-7:
        return
    q=(joint.tail-joint.head).rotation_difference(direction)
    before=joint.matrix.copy()
    matrix=q.to_matrix().to_4x4() @ before
    matrix.translation=before.translation
    joint.matrix=matrix
    bpy.context.view_layer.update()

def rotate(name,q_world):
    joint=new.pose.bones[name]
    basis=new.matrix_world.to_quaternion()
    d=basis.inverted() @ q_world @ basis
    before=joint.matrix.copy()
    target_matrix=d.to_matrix().to_4x4() @ before
    target_matrix.translation=before.translation
    joint.matrix=target_matrix
    bpy.context.view_layer.update()

def world(name):
    return new.matrix_world @ new.pose.bones[name].head

def place_world(matrix):
    placement.matrix_world=matrix
    bpy.context.view_layer.update()

def adapt(side,goal,guide,axis):
    a0,b0,c0=(world(n+"_"+side) for n in ("UpperArm","Forearm","Hand"))
    a,b=(b0-a0).length,(c0-b0).length
    step=goal-a0
    requested=step.length
    allowed=min(a+b-.001,max(abs(a-b)+.001,requested))
    v=step.normalized()
    bend=(Vector(guide)-v*(v@Vector(guide))).normalized()
    a_pos=(a*a-b*b+allowed*allowed)/(2*allowed)
    elbow=a0+v*a_pos+bend*math.sqrt(max(0,a*a-a_pos*a_pos))
    point("UpperArm_"+side,elbow-a0)
    point("Forearm_"+side,a0+v*allowed-world("Forearm_"+side))
    point("Hand_"+side,axis)
    wrist=world("Hand_"+side)
    return {"held_wrist_goal_px":proj(goal),"wrist_px":proj(wrist),
            "wrist_error_mm":round((wrist-goal).length*1e3,2),
            "requested_m":round(requested,5),"limit_m":round(a+b,5),
            "clamped":requested>allowed+.002}

def flatten_palm(side):
    glove=bpy.data.objects.get("Gloves")
    if not glove:
        return
    group=glove.vertex_groups.get("Hand_"+side)
    dep=bpy.context.evaluated_depsgraph_get()
    obj=glove.evaluated_get(dep)
    mesh=obj.to_mesh(preserve_all_data_layers=True,depsgraph=dep)
    p=[obj.matrix_world @ v.co for v in mesh.vertices if
       any(w.group==group.index and w.weight>.42 for w in v.groups)]
    obj.to_mesh_clear()
    if not p:
        return
    b=new.pose.bones["Hand_"+side]
    axis=(new.matrix_world.to_3x3() @ (b.tail-b.head)).normalized()
    lateral=axis.cross(Vector((0,0,1))).normalized()
    up=lateral.cross(axis).normalized()
    middle=sum(p,Vector((0,0,0)))/len(p)
    u=[(x-middle)@lateral for x in p]
    v=[(x-middle)@up for x in p]
    th=.5*math.atan2(2*sum(a*b for a,b in zip(u,v)),sum(x*x for x in u)-sum(y*y for y in v))
    normal=-math.sin(th)*lateral+math.cos(th)*up
    phi=math.atan2(axis@normal.cross(up),normal@up)
    rotate("Hand_"+side,Quaternion(axis,phi))

def render_face_bounds(name):
    source_obj=bpy.data.objects.get(name)
    if not source_obj:
        return None
    obj=source_obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh=obj.to_mesh()
    data=[proj(obj.matrix_world@v.co) for v in mesh.vertices]
    obj.to_mesh_clear()
    return [min(x[0] for x in data),min(x[1] for x in data),
            max(x[0] for x in data),max(x[1] for x in data)] if data else None

eyes_before=midpoint(positions(new),"Eye")
hips_before=world("Hips")
old_eye_height=midpoint(old_ref,"Eye").z-old_ref["Hips"].z
scale=min(1.60,max(1.10,old_eye_height/(eyes_before.z-hips_before.z)))
old_heading_ref=old_ref["UpperArm_L"]-old_ref["UpperArm_R"]
ref_yaw=math.atan2(old_heading_ref.y,old_heading_ref.x)
rest_positions=positions(new)
arm_heading=rest_positions["UpperArm_L"]-rest_positions["UpperArm_R"]
original_yaw=math.atan2(arm_heading.y,arm_heading.x)
notes=[]

for frame in frames:
    scene.frame_set(frame)
    bpy.context.view_layer.update()
    v=positions(old)
    for bone in new.pose.bones:
        bone.matrix_basis=Matrix.Identity(4)
    bpy.context.view_layer.update()
    line=v["UpperArm_L"]-v["UpperArm_R"]
    yaw=math.atan2(line.y,line.x)-original_yaw
    placement_world=Matrix.Rotation(yaw,4,"Z") @ Matrix.Scale(scale,4)
    place_world(placement_world)
    placement_world.translation=v["Hips"]-world("Hips")
    place_world(placement_world)

    for label,end in (("Spine","Chest"),("Chest","Neck"),("Neck","Head")):
        point(label,v[end]-v[label])
    for side in ("L","R"):
        point("Thigh_"+side,(.24,-.91,-.135))
        point("Shin_"+side,(.03,-.10,-.99))
    curr=positions(new)
    desired=v["Eye_L"]-v["Eye_R"]
    current=curr["Eye_L"]-curr["Eye_R"]
    rotate("Head",current.rotation_difference(desired))
    head_delta=(world_head(old).to_quaternion() @ original_head.to_quaternion().inverted()).to_euler()
    # Eye line already sets yaw/roll. Apply the original rig's bounded nod only.
    rotate("Head",Quaternion(Vector((1,0,0)),min(.16,max(-.16,head_delta.x))))
    fore_goal = mouse_target.matrix_world.translation.copy()
    near_axis=(.49,-.79,-.37)
    near_guide=(-1,-.13,.04) if near=="R" else (1,-.13,.04)
    near_report=adapt(near,fore_goal,near_guide,near_axis)
    flatten_palm(near)
    carry_target=v["Hand_"+far]
    carry_axis=(.35,-.3,.65)
    if can:
        bbox=[can.matrix_world @ Vector(p) for p in can.bound_box]
        can_center=sum(bbox,Vector((0,0,0)))/len(bbox)
        approach=can_center-carry_target
        if .02<approach.length<.4:
            carry_axis=approach
    far_guide=(1,.22,0) if far=="L" else (-1,.22,0)
    far_report=adapt(far,carry_target,far_guide,carry_axis)
    for prop in ("location","rotation_quaternion","scale"):
        placement.keyframe_insert(data_path=prop,frame=frame)
    for b in new.pose.bones:
        for prop in ("location","rotation_quaternion","scale"):
            b.keyframe_insert(data_path=prop,frame=frame)
    entry={"frame":frame,"old_eye_px":proj(midpoint(v,"Eye")),"V06_eye_px":proj(midpoint(positions(new),"Eye")),
           "hip_match_mm":round((v["Hips"]-world("Hips")).length*1e3,3),
           "near":near_report,"far":far_report}
    if frame in (1,86):
        entry["nose_px"]=render_face_bounds("Nose")
        entry["whiskers_px"]=render_face_bounds("Whiskers")
    notes.append(entry)
    print("SET_FIT_ANCHOR "+json.dumps(entry),flush=True)

# Keep the proven stage controls, masks, camera, and packed image.
assert (list(camera.location),list(camera.rotation_euler),camera.data.ortho_scale)==camera_tuple
assert (mic.location-mic_location).length<1e-7
scene.frame_set(1)
scene.name="Earlier Set Match - V06 Host Review"
bpy.context.preferences.filepaths.save_version=0
project=OUT/"V06 - Earlier Set Match Review.blend"
if project.exists():
    raise RuntimeError("Refusing overwrite")
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=str(project),compress=True)
assert sha(source)==source_hash and sha(GLB)==model_hash

report={"source":source.name,"source_sha256":source_hash,"V06_sha256":model_hash,
        "same_fixed_camera":True,"same_corrected_mic":True,"corrected_mic_location":list(mic_location),
        "packed_stage_images":base_images,"byte_and_gameplay":"Baked into exact older still; no duplicate Byte",
        "preserved_can_objects":kept_can,"near_side":near,"scale":scale,"anchors":notes,
        "limits":"Six retargeted anchors; interpolation, mouse grip, can contact and tracker not verified."}
(OUT/"V06 - Earlier Set Host Retarget Measurements.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")

# Lower quality only for the diagnostic stills. Saved copy keeps original stage render settings.
scene.render.resolution_percentage=55
scene.render.threads_mode="FIXED"
scene.render.threads=3
scene.cycles.device="CPU"
scene.cycles.samples=12
scene.cycles.use_denoising=True
scene.render.image_settings.file_format="PNG"
scene.render.image_settings.color_mode="RGB"
class Memory(ctypes.Structure):
    _fields_=[("length",ctypes.c_ulong),("load",ctypes.c_ulong)]+[(x,ctypes.c_ulonglong) for x in
    ("total","available","page","availpage","virtual","availvirt","extended")]
def free_memory():
    m=Memory()
    m.length=ctypes.sizeof(m)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.available/(1024**3)

for f,label in ((1,"Neutral"),(86,"Deepest Lean")):
    free=free_memory()
    print(f"PROOF_FREE_GIB {free:.2f}",flush=True)
    if free<1.5:
        print("STOPPED_BEFORE_RENDER low-memory safety cap",flush=True)
        break
    scene.frame_set(f)
    scene.render.filepath=str(OUT/f"V06 - Earlier Set - {label}.png")
    bpy.ops.render.render(write_still=True)
    print("SET_FIT_STILL_OK "+label,flush=True)
assert sha(source)==source_hash and sha(GLB)==model_hash
