import bpy,json
from pathlib import Path
p=Path(r'C:\Users\joshr\Desktop\Streaming & Content\Studio Assets\Raccoon Avatar\Tencent HY 3D\Stylized Modular - Active\03 - Character and Rig\Private Preview v4')
bpy.ops.wm.open_mainfile(filepath=str(p/'Raccoon - Dressed Master.blend'),load_ui=False)
obj=bpy.data.objects['CargoPants']
rows=[]
for mat in obj.data.materials:
 if not mat or not mat.use_nodes:continue
 for node in mat.node_tree.nodes:
  if node.type=='TEX_IMAGE':
   rows.append({'material':mat.name,'texture':node.name,'image':node.image.name if node.image else None,'vector_links':[{'node':l.from_node.name,'type':l.from_node.type,'socket':l.from_socket.name,'attribute_name':getattr(l.from_node,'attribute_name',None)} for l in node.inputs['Vector'].links]})
print('CARGO_SOURCE_VECTORS '+json.dumps(rows),flush=True)
