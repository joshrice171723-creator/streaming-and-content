"""Map Study 01 contacts and mask its saved delta before any new blend save."""
import hashlib,heapq,importlib.util,json,math
from pathlib import Path
from collections import defaultdict
import bpy,numpy as np
from mathutils import Euler,Vector
from mathutils.bvhtree import BVHTree
from bpy_extras.object_utils import world_to_camera_view

BUILD=Path(__file__).absolute().parent
ACTIVE=BUILD.parents[1]
SOURCE=BUILD/'Raccoon - Dressed Master v5 - Boom Fit Study.blend'
SOURCE_HASH='b8801f2ecc695cfce6b31ff127f61a15a5c4380884294812e54ea71695adbe52'
REJECTED=BUILD/'Raccoon - Cheek Sweep Study 01.blend'
REJECTED_HASH='22c96aa9b1f7786cb431a652582161c7826af816f801c2fd2ce71530ca47349e'
REVIEW=ACTIVE/'05 - Review Previews'/'Private Preview v4'
OLD=REVIEW/'Cheek Sweep Study 01'/'clearance-comparison.json'
OUT=REVIEW/'Cheek Sweep Constrained Study 02'

def load(name,path):
    s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m

C=load('cheek02_controls',BUILD/'check_v4_stage5_v1.py')
P=load('cheek02_fields',BUILD/'finish_v4_face.py')
R=load('cheek02_review',REVIEW/'render_v4_audit.py')

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def contact_corridor(report):
    new_ids=set();all_ids=set();traces=[]
    for before,after,comparison in zip(report['source_cases'],report['study_cases'],report['comparisons']):
        key={n:after[n] for n in ('Top','Headset','fixture')}
        groups={}
        for slot,data in after['gear'].items():
            new_faces=set(comparison['gear'][slot]['new_contact_faces'])
            for component,faces in data['components'].items():
                selected=set(faces)&new_faces
                body_ids=sorted({pid for face,pid in data['pairs'] if face in selected})
                if body_ids:
                    groups[slot+':'+component]={'new_gear_faces':sorted(selected),'body_polygons':body_ids}
                    new_ids.update(body_ids)
            all_ids.update(pid for _,pid in data['pairs'])
            all_ids.update(pid for _,pid in before['gear'][slot]['pairs'])
        traces.append({**key,'new_contact_corridors':groups})
    return new_ids,all_ids,traces

def graph_distance(mesh,points,seeds):
    adjacency=[[] for _ in mesh.vertices]
    for e in mesh.edges:
        a,b=e.vertices;length=float(np.linalg.norm(points[a]-points[b]))
        adjacency[a].append((b,length));adjacency[b].append((a,length))
    distance=np.full(len(points),np.inf);queue=[]
    for i in seeds:distance[i]=0.;heapq.heappush(queue,(0.,i))
    while queue:
        d,i=heapq.heappop(queue)
        if d>distance[i]:continue
        for j,length in adjacency[i]:
            amount=d+length
            if amount<distance[j]:distance[j]=amount;heapq.heappush(queue,(amount,j))
    return distance

def disable_masks(body):
    if body.animation_data:
        for f in body.animation_data.drivers:
            if 'modifiers[' in f.data_path and 'Hide under ' in f.data_path:f.mute=True
    for m in body.modifiers:
        if m.type=='MASK':m.show_viewport=False;m.show_render=False

def visible_tree():
    points=[];faces=[]
    for obj in bpy.context.scene.objects:
        if obj.type!='MESH' or obj.hide_render:continue
        ev=obj.evaluated_get(bpy.context.evaluated_depsgraph_get());mesh=ev.to_mesh()
        try:
            start=len(points);points.extend(ev.matrix_world@v.co for v in mesh.vertices)
            faces.extend([start+i for i in p.vertices] for p in mesh.polygons)
        finally:ev.to_mesh_clear()
    return BVHTree.FromPolygons(points,faces)

def visibility_metrics(body,delta,candidate):
    disable_masks(body);C.neutral();rig=bpy.data.objects['RaccoonRig'];C.controls(rig);C.set_face({'JawOpen':.32,'MouthSmile':.72})
    for side in ('L','R'):rig.pose.bones['Eye_'+side].rotation_quaternion=Euler((0,math.radians(5),0)).to_quaternion()
    rig.update_tag();bpy.context.view_layer.update();scene,_=R.setup(True)
    tree=visible_tree();ev=body.evaluated_get(bpy.context.evaluated_depsgraph_get());mesh=ev.to_mesh()
    try:
        if len(mesh.vertices)!=len(body.data.vertices):raise RuntimeError('The full-body mapping changed.')
        points=np.array([(ev.matrix_world@v.co)[:] for v in mesh.vertices]);mesh.calc_loop_triangles()
        triangles=np.array([list(t.vertices) for t in mesh.loop_triangles])
    finally:ev.to_mesh_clear()
    changed=np.linalg.norm(delta,axis=1)>1e-8
    triangles=triangles[np.any(changed[triangles],axis=1)]
    centers=points[triangles].mean(axis=1);old=delta[triangles].mean(axis=1);new=candidate[triangles].mean(axis=1)
    transform=np.array(body.matrix_world.to_3x3());old=old@transform.T;new=new@transform.T
    rows={}
    for view in ('three-quarter','profile'):
        camera=bpy.data.objects['V4 camera '+view]
        if view=='three-quarter':camera.location.z-=.063;camera.data.ortho_scale=.63
        bpy.context.view_layer.update();rotation=camera.matrix_world.to_quaternion();direction=rotation@Vector((0,0,-1))
        right=np.array(rotation@Vector((1,0,0)));up=np.array(rotation@Vector((0,1,0)))
        visible=[]
        for center in centers:
            p=Vector(center);hit,_,_,_=tree.ray_cast(p-direction*2,direction)
            visible.append(hit is not None and (hit-p).length<.0003)
        visible=np.array(visible);scale=720/camera.data.ortho_scale
        original_px=np.sqrt((old@right)**2+(old@up)**2)*scale
        constrained_px=np.sqrt((new@right)**2+(new@up)**2)*scale
        world_screen=np.array([world_to_camera_view(scene,camera,Vector(p))[:] for p in centers])*720
        good=visible&(constrained_px>=2.)
        projected=np.array([[[np.dot(p,right),np.dot(p,up)] for p in tri] for tri in points[triangles]])*scale
        edges1=projected[:,1]-projected[:,0];edges2=projected[:,2]-projected[:,0]
        area=np.abs(edges1[:,0]*edges2[:,1]-edges1[:,1]*edges2[:,0])*.5
        rows[view]={'visible_affected_triangle_samples':int(np.count_nonzero(visible)),
            'source_study_mean_projected_displacement_px':float(np.mean(original_px[visible])) if np.any(visible) else 0.,
            'masked_mean_projected_displacement_px':float(np.mean(constrained_px[visible])) if np.any(visible) else 0.,
            'masked_max_projected_displacement_px':float(np.max(constrained_px[visible])) if np.any(visible) else 0.,
            'samples_retaining_two_pixels':int(np.count_nonzero(good)),
            'estimated_projected_area_retaining_two_pixels':float(np.sum(area[good])),
            'retained_sample_bounds_px':[np.min(world_screen[good,:2],axis=0).tolist(),np.max(world_screen[good,:2],axis=0).tolist()] if np.any(good) else None,
            'scope':'Source triangle-centroid visibility and projected common delta. Area is a sample estimate, not a pixel segmentation.'}
    return rows

def run():
    if OUT.exists():raise RuntimeError('Preserve the existing constrained study proof.')
    if digest(SOURCE)!=SOURCE_HASH or digest(REJECTED)!=REJECTED_HASH:raise RuntimeError('An exact input changed.')
    OUT.mkdir(parents=True)
    data=json.loads(OLD.read_text(encoding='utf-8-sig'))
    new_pids,corridor_pids,traces=contact_corridor(data)
    bpy.ops.wm.open_mainfile(filepath=str(REJECTED),load_ui=False)
    rejected=np.array([v.co[:] for v in bpy.data.objects['RaccoonBody'].data.shape_keys.key_blocks['Basis'].data])
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE),load_ui=False)
    body=bpy.data.objects['RaccoonBody'];mesh=body.data;basis=np.array([v.co[:] for v in mesh.shape_keys.key_blocks['Basis'].data])
    delta=rejected-basis
    seeds=set(i for pid in corridor_pids for i in mesh.polygons[pid].vertices)
    distances=graph_distance(mesh,basis,seeds)
    mask=P.smooth(.004,.019,distances)
    mask[~np.isfinite(distances)]=1.
    candidate=delta*mask[:,None]
    changed=np.linalg.norm(delta,axis=1)>1e-8;surviving=np.linalg.norm(candidate,axis=1)>=.0005
    metrics=visibility_metrics(body,delta,candidate)
    report={'source':str(SOURCE),'source_sha256':SOURCE_HASH,'rejected':str(REJECTED),'rejected_sha256':REJECTED_HASH,
        'contact_report_sha256':digest(OLD),'new_contact_body_polygons':sorted(new_pids),'all_contact_corridor_body_polygons':sorted(corridor_pids),
        'trace_by_pose':traces,'seed_vertices':sorted(seeds),'mask_zero_buffer_m':.004,'mask_full_distance_m':.019,
        'original_changed_vertices':int(np.count_nonzero(changed)),'vertices_retaining_half_mm':int(np.count_nonzero(surviving)),
        'maximum_retained_displacement_m':float(np.max(np.linalg.norm(candidate,axis=1))),
        'retained_squared_displacement_fraction':float(np.sum(candidate*candidate)/np.sum(delta*delta)),
        'visibility':metrics,'source_unchanged':digest(SOURCE)==SOURCE_HASH,'rejected_unchanged':digest(REJECTED)==REJECTED_HASH,
        'status':'Preflight only. No new blend saved or rendered.'}
    np.savez(OUT/'constrained-delta.npz',source_basis=basis,original_delta=delta,mask=mask,delta=candidate,seed_vertices=sorted(seeds),graph_distance=distances)
    (OUT/'corridor-preflight.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('CHEEK02_REGION_REPORT '+json.dumps({k:v for k,v in report.items() if k not in ('trace_by_pose','new_contact_body_polygons','all_contact_corridor_body_polygons','seed_vertices')}),flush=True)

if __name__=='__main__':run()
