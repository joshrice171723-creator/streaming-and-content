import bpy,importlib.util,json,numpy as np
from pathlib import Path
p=Path(r'C:\Users\joshr\Desktop\Streaming & Content\Studio Assets\Raccoon Avatar\Tencent HY 3D\Stylized Modular - Active\03 - Character and Rig\Private Preview v4')
s=importlib.util.spec_from_file_location('r',p/'repair_v4_dressed_v2.py');r=importlib.util.module_from_spec(s);s.loader.exec_module(r)
bpy.ops.wm.open_mainfile(filepath=str(p/'Raccoon - Dressed Master v2 Candidate 01.blend'),load_ui=False)
rig=bpy.data.objects['RaccoonRig'];bones=[b.name for b in rig.data.bones]
report={'bones':{b.name:{'head':list(b.head_local),'tail':list(b.tail_local)} for b in rig.data.bones},'garments':{}}
for name,top in [('Hoodie',1),('Crewneck',2)]:
 r.CHECKS.controls(rig,{'Top':top});r.viewer_pose(rig);obj=bpy.data.objects[name]
 strain=r.edge_strain(obj,lambda p:.49<p.z<.81 and .04<abs(p.x)<.25)
 weights=r.weight_matrix(obj,bones);ids=set(i for edge in strain['worst_edges'] for i in edge[1:])
 report['garments'][name]={'strain':strain,'vertices':{str(i):{'co':list(obj.data.vertices[i].co),'weights':[(bones[j],float(weights[i,j])) for j in np.flatnonzero(weights[i]>.001)]} for i in ids}}
 edges={tuple(sorted(e.vertices)):e.index for e in obj.data.edges};counts={i:0 for i in range(len(obj.data.edges))}
 for face in obj.data.polygons:
  for key in face.edge_keys:counts[edges[tuple(sorted(key))]]+=1
 boundary=set(i for edge in obj.data.edges if counts[edge.index]==1 for i in edge.vertices)
 report['garments'][name]['upper_boundary_vertices']=[{'id':i,'co':list(obj.data.vertices[i].co),'weights':[(bones[j],float(weights[i,j])) for j in np.flatnonzero(weights[i]>.001)]} for i in boundary if obj.data.vertices[i].co.z>.73][:25]
print('SHOULDER_DIAGNOSTIC '+json.dumps(report),flush=True)
