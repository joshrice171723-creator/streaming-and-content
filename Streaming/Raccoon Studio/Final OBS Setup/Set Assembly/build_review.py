"""Assemble only verified wide-scene layers. The original assets remain untouched."""
import bpy
from pathlib import Path
import subprocess

root = Path.cwd()
output = root / "wide-set-integration"
scene = bpy.context.scene
scene.name = "Wide Set | Stand-In Integration Review"
scene.render.resolution_x, scene.render.resolution_y = 1672, 941
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGBA'
scene.render.filepath = '//Wide Set Review_'
scene.view_settings.view_transform = 'Standard'
bpy.context.preferences.filepaths.save_version = 0
for obj in list(scene.objects):
    if obj.type != 'CAMERA':
        bpy.data.objects.remove(obj, do_unlink=True)

scene.use_nodes = True
tree = scene.node_tree
tree.nodes.clear()

def node(kind, title, x, y):
    value = tree.nodes.new(kind)
    value.name = value.label = title
    value.location = (x, y)
    return value

def image(path, title, x, y):
    value = node('CompositorNodeImage', title, x, y)
    value.image = bpy.data.images.load(str(root / path))
    value.image.pack()
    return value.outputs['Image']

def registered(path, filename, xywh):
    x, y, w, h = xywh
    dest = output / filename
    subprocess.run([
        'magick', '-size', '1672x941', 'xc:none',
        '(', str(root / path), '-resize', f'{w}x{h}!', ')',
        '-geometry', f'+{x}+{y}', '-compose', 'over', '-composite', str(dest),
    ], check=True)
    return dest

def move(signal, title, x, y):
    value = node('CompositorNodeTransform', title, x, y)
    tree.links.new(signal, value.inputs[0])
    return value.outputs[0]

def over(layer_below, layer_above, title, x, y):
    value = node('CompositorNodeAlphaOver', title, x, y)
    tree.links.new(layer_below, value.inputs[1])
    tree.links.new(layer_above, value.inputs[2])
    return value.outputs[0]

room = image(
    'standin-fit/mouse-pass/Room Plate - Old Mouse Removed.png',
    'ROOM: confirmed mat repair; chair still baked', 0, 675)
game = image('reference-match/Review - Gameplay Sample.png', 'MONITOR: replace sample input', 0, 385)
scale = node('CompositorNodeScale', 'Scale sample to wide canvas', 220, 385)
scale.space = 'RENDER_SIZE'
scale.frame_method = 'STRETCH'
tree.links.new(game, scale.inputs[0])
pin = node('CompositorNodeCornerPin', 'Monitor: editable corners', 430, 385)
tree.links.new(scale.outputs[0], pin.inputs['Image'])
for name, (x, y) in zip(
    ('Upper Left', 'Upper Right', 'Lower Right', 'Lower Left'),
    ((734,128),(1637,37),(1641,591),(735,568)),
):
    pin.inputs[name].default_value = (x / 1672, (941 - y) / 941, 0)
shot = over(room, pin.outputs['Image'], 'Room and monitor', 670, 675)
torso = image('standin-fit/mouse-pass/Old Stand-In Behind Desk Alpha.png',
              'HOST: old rig composite behind desk', 430, 100)
shot = over(shot, torso, 'Add replaceable stand-in', 885, 675)
desk = image('production-qa/desk-holdout/Desk Front - Exact Plate Holdout.png',
             'DESK: exact-color foreground holdout', 670, 100)
shot = over(shot, desk, 'Desk over torso', 1100, 675)
mouse_path = registered('standin-fit/mouse-pass/Wide Studio - Movable Mouse.png',
                        'Mouse - Registered Alpha.png', (226,808,112,57))
mouse = image(mouse_path, 'MOUSE: independent prop', 885, 100)
mouse = move(mouse, 'Move mouse separately', 1100, 100)
shot = over(shot, mouse, 'Place mouse on desk', 1325, 675)
paw = image('standin-fit/mouse-pass/Old Stand-In Forearm Alpha.png',
            'HOST: old reaching forearm and paw', 1325, 100)
shot = over(shot, paw, 'Reaching paw above mouse', 1550, 675)
for idx, (name, filename) in enumerate((
    ('Byte: independent idle halo', 'Byte - Halo - Idle.png'),
    ('Byte: reference CRT and arms', 'Byte - CRT and Arms - Clean Glass.png'),
    ('Byte: interchangeable idle expression', 'Byte - Face - Idle.png'),
)):
    sprite = registered('byte-art/deliverables/' + filename, filename, (452,243,354,354))
    layer = image(sprite, name, 1550 + 435*idx, 100)
    layer = move(layer, 'Offset ' + name, 1770 + 435*idx, 100)
    shot = over(shot, layer, 'Composite ' + name, 1770 + 435*idx, 675)

final = node('CompositorNodeComposite', 'Wide reference review output', 2870, 675)
tree.links.new(shot, final.inputs['Image'])
scene['Scope'] = 'Private still assembly. Old rig is a stand-in. Not live.'
scene['Pending'] = 'Independent production chair, boom and plant/figurine foreground. Do not mistake baked base chair for movable asset.'
scene['Replace host'] = 'Swap torso and paw inputs. Preserve desk gate and monitor corners, rerun clearance with the latest rig.'
bpy.ops.wm.save_as_mainfile(filepath=str(output / 'Wide Set - Modular Assembly Review.blend'))
