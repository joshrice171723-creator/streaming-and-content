import bpy
import json
import math
from pathlib import Path

folder=Path(__file__).resolve().parent
results=[]
for variant in ('headset-teal','headset-b'):
    path=folder/f'{variant}-fit-candidate.blend'
    bpy.ops.wm.open_mainfile(filepath=str(path))
    anchor=bpy.data.objects['HeadGearAnchor']
    mesh=next(o for o in anchor.children if o.type=='MESH')
    original=anchor.matrix_world.copy()
    before=[mesh.matrix_world @ vertex.co for vertex in mesh.data.vertices]
    anchor.rotation_euler=(math.radians(12),math.radians(-8),math.radians(35))
    bpy.context.view_layer.update()
    delta=anchor.matrix_world @ original.inverted()
    errors=[((mesh.matrix_world @ vertex.co)-(delta @ point)).length for vertex,point in zip(mesh.data.vertices,before)]
    max_error=max(errors)
    assert max_error < 1e-6, max_error
    results.append({'variant':variant,'vertex_count':len(before),'head_turn_max_error_m':max_error,'mesh_local_matrix':[[float(v) for v in row] for row in mesh.matrix_local]})
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(folder/f'{variant}-rigid.glb'))
    imported=[o for o in bpy.context.scene.objects if o.type=='MESH']
    assert imported and all(not any(m.type=='ARMATURE' for m in o.modifiers) for o in imported)
    assert all('Body' not in o.name for o in imported)
    assert any(o.name=='HeadGearAnchor' for o in bpy.context.scene.objects)
    results[-1]['glb_reimport_meshes']=len(imported)
(folder/'mount-verification.json').write_text(json.dumps(results,indent=2)+'\n')
print('HEADSET_MOUNT_VERIFIED',json.dumps(results))
