"""Build the shared rig on the verified Tencent paint export."""
import math
from pathlib import Path

import bpy
import bmesh
import numpy as np
from mathutils import Quaternion, Vector


ACTIVE = Path(__file__).resolve().parents[2]
BUILD = Path(__file__).resolve().parent
SOURCE = ACTIVE / "02 - Tencent Source" / "raccoon-slim-painted-tencent.fbx"

CENTRAL = [
    ("Root", None, (0, 0, 0), (0, 0, .11)),
    ("Hips", "Root", (0, .013, .337), (0, .012, .407)),
    ("Spine", "Hips", (0, .012, .407), (0, .012, .535)),
    ("Chest", "Spine", (0, .012, .535), (0, .014, .700)),
    ("Neck", "Chest", (0, .014, .700), (0, .001, .786)),
    ("Head", "Neck", (0, .001, .786), (0, .001, .981)),
    ("Tail_1", "Hips", (0, .066, .434), (0, .140, .348)),
    ("Tail_2", "Tail_1", (0, .140, .348), (0, .218, .219)),
    ("Tail_3", "Tail_2", (0, .218, .219), (0, .231, .064)),
]
LIMBS = [
    ("Collar", "Chest", (.026, .012, .694), (.116, .012, .693)),
    ("UpperArm", "Collar", (.116, .012, .693), (.186, .001, .584)),
    ("Forearm", "UpperArm", (.186, .001, .584), (.282, .002, .458)),
    ("Hand", "Forearm", (.282, .002, .458), (.308, .012, .354)),
    ("Thigh", "Hips", (.066, .011, .352), (.095, -.017, .209)),
    ("Shin", "Thigh", (.095, -.017, .209), (.124, .024, .074)),
    ("Paw", "Shin", (.124, .024, .074), (.139, -.088, .026)),
]


def base_material(name, hex_color, roughness=.65, metallic=0):
    rgb = [int(hex_color[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    rgb = [channel / 12.92 if channel < .04045 else
           ((channel + .055) / 1.055) ** 2.4 for channel in rgb]
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    shader = material.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*rgb, 1)
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metallic
    material.diffuse_color = (*rgb, 1)
    return material


def mesh_object(name, vertices, faces):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    object = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(object)
    for face in mesh.polygons:
        face.use_smooth = True
    return object


def strength(lo, hi, amount):
    t = min(1., max(0., (amount - lo) / (hi - lo)))
    return t * t * (3. - 2. * t)


def blend_joint(table, name, strength):
    if strength < 1e-5:
        return table
    result = {bone: weight * (1. - strength) for bone, weight in table.items()}
    result[name] = result.get(name, 0) + strength
    return result


def make_rig():
    data = bpy.data.armatures.new("Raccoon Skeleton")
    armature = bpy.data.objects.new("RaccoonRig", data)
    bpy.context.collection.objects.link(armature)
    armature.show_in_front = True
    armature.data.display_type = "STICK"
    bpy.context.view_layer.objects.active = armature
    bpy.ops.object.mode_set(mode="EDIT")

    def add(name, parent, head, tail):
        bone = data.edit_bones.new(name)
        bone.head, bone.tail = head, tail
        if parent:
            bone.parent = data.edit_bones[parent]
        return bone

    for name, parent, head, tail in CENTRAL:
        add(name, parent, head, tail)
    for side, sign in (("L", 1), ("R", -1)):
        for name, parent, head, tail in LIMBS:
            parent = parent if parent in {"Chest", "Hips"} else parent + "_" + side
            add(name + "_" + side, parent,
                (head[0] * sign, *head[1:]), (tail[0] * sign, *tail[1:]))
        x, y, z = eye_center(sign)
        add("Eye_" + side, "Head", (x, y, z), (x, y, z + .03))
    bpy.ops.object.mode_set(mode="OBJECT")
    return armature


def weights_for(point):
    x, y, z = point
    side = "L" if x > 0 else "R"
    x = abs(x)
    if z > .79 or (z > .766 and y < -.097):
        return {"Head": 1.0}
    middle = {"Hips": 1.0}
    middle = blend_joint(middle, "Spine", strength(.355, .485, z))
    middle = blend_joint(middle, "Chest", strength(.485, .625, z))
    middle = blend_joint(middle, "Neck", strength(.684, .756, z))
    middle = blend_joint(middle, "Head", strength(.731, .787, z))

    arm_edge = .106 + max(0, .66 - z) * .21
    arm = strength(arm_edge - .022, arm_edge + .037, x) * strength(.27, .33, z)
    arm *= 1. - strength(.714, .773, z)
    if arm:
        upper = {"Collar_" + side: 1.}
        upper = blend_joint(upper, "UpperArm_" + side,
                            max(strength(.09, .147, x), 1. - strength(.622, .68, z)))
        upper = blend_joint(upper, "Forearm_" + side, 1. - strength(.539, .622, z))
        upper = blend_joint(upper, "Hand_" + side, 1. - strength(.421, .488, z))
        middle = {bone: weight * (1. - arm) for bone, weight in middle.items()}
        middle.update({bone: weight * arm for bone, weight in upper.items()})

    leg = (1. - strength(.275, .394, z)) * (1. - strength(.162, .213, x) * strength(.263, .303, z))
    if leg:
        levels = {"Thigh_" + side: 1.}
        levels = blend_joint(levels, "Shin_" + side, 1. - strength(.171, .254, z))
        levels = blend_joint(levels, "Paw_" + side, 1. - strength(.049, .101, z))
        middle = {bone: weight * (1. - leg) for bone, weight in middle.items()}
        middle.update({bone: weight * leg for bone, weight in levels.items()})

    # The tail emerges behind the pelvis. Blend its root into the body.
    tail_edge = .060 + max(0, .42 - z) * .23
    tail = strength(tail_edge - .013, tail_edge + .037, y)
    tail *= (1. - strength(.430, .497, z)) * (1. - strength(.085, .147, x))
    if tail:
        tail_levels = {"Tail_1": 1.}
        tail_levels = blend_joint(tail_levels, "Tail_2", 1. - strength(.283, .386, z))
        tail_levels = blend_joint(tail_levels, "Tail_3", 1. - strength(.176, .264, z))
        middle = {bone: weight * (1. - tail) for bone, weight in middle.items()}
        middle.update({bone: weight * tail for bone, weight in tail_levels.items()})
    return middle


def normalized(weights, max_weights=4):
    best = sorted(weights.items(), key=lambda pair: -pair[1])[:max_weights]
    valid = [(name, amount) for name, amount in best if amount > .0005]
    total = sum(amount for _, amount in valid)
    return {name: amount / total for name, amount in valid}


def skin(object, armature, weight_tables):
    groups = {}
    for vertex, weights in enumerate(weight_tables):
        for name, value in normalized(weights).items():
            if name not in groups:
                groups[name] = object.vertex_groups.new(name=name)
            groups[name].add([vertex], value, "REPLACE")
    object.parent = armature
    modifier = object.modifiers.new("Raccoon skin", "ARMATURE")
    modifier.object = armature
    modifier.use_deform_preserve_volume = True


def smooth_body_weights(body, weights):
    neighbors = [[] for _ in weights]
    for edge in body.data.edges:
        a, b = edge.vertices
        neighbors[a].append(b)
        neighbors[b].append(a)
    for _ in range(2):
        smoothed = []
        for i, own in enumerate(weights):
            if not neighbors[i] or len(own) == 1 and "Head" in own:
                smoothed.append(own)
                continue
            row = {name: weight * .62 for name, weight in own.items()}
            for other in neighbors[i]:
                for name, weight in weights[other].items():
                    row[name] = row.get(name, 0) + weight * .38 / len(neighbors[i])
            smoothed.append(row)
        weights = smoothed
    return weights


def fill_body_holes(body):
    bm = bmesh.new()
    bm.from_mesh(body.data)
    boundary = [edge for edge in bm.edges if edge.is_boundary
                and all(vertex.co.z < .758 for vertex in edge.verts)]
    result = bmesh.ops.holes_fill(bm, edges=boundary, sides=9)
    if result["faces"]:
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.to_mesh(body.data)
    bm.free()


def shape_face(body):
    mesh = body.data
    neighbors = [[] for _ in mesh.vertices]
    for edge in mesh.edges:
        a, b = edge.vertices
        neighbors[a].append(b)
        neighbors[b].append(a)
    # Preserve the source vertex order for the clothing masks. Hide the loose
    # Tencent whisker sheets and keep the connected body surface.
    connected = set()
    pending = [min(mesh.vertices, key=lambda vertex: vertex.co.z).index]
    while pending:
        index = pending.pop()
        if index in connected:
            continue
        connected.add(index)
        pending.extend(neighbors[index])
    bm = bmesh.new()
    bm.from_mesh(mesh)
    sheets = [face for face in bm.faces
              if not any(vertex.index in connected for vertex in face.verts)]
    bmesh.ops.delete(bm, geom=sheets, context="FACES_ONLY")
    bm.to_mesh(mesh)
    bm.free()

    start = [vertex.co.copy() for vertex in mesh.vertices]
    for vertex in mesh.vertices:
        index = vertex.index
        x, y, z = start[index]
        if index not in connected or z < .797 or not neighbors[index]:
            continue
        polar = ((abs(x - .0003) - .0561) / .0275) ** 2 + ((z - .9015) / .0243) ** 2
        pocket = (1 - strength(.19, 1.02, polar)) * (1 - strength(-.157, -.132, y))
        vertex.co.y += .019 * pocket
        if z > 1.058 or y < -.196:
            continue
        average = sum((start[other] for other in neighbors[index]), Vector()) / len(neighbors[index])
        movement = (average - start[index]) * .16
        if movement.length > .00075:
            movement.length = .00075
        vertex.co += movement * (1 - pocket)
    mesh.update()
    for edge in mesh.edges:
        edge.use_edge_sharp = False
    if mesh.has_custom_normals:
        bpy.context.view_layer.objects.active = body
        bpy.ops.mesh.customdata_custom_splitnormals_clear()


def paint_eye_sockets(body, material):
    """Paint over the old eye cap on the new working texture."""
    shader = material.node_tree.nodes.get("Principled BSDF")
    color_link = shader.inputs["Base Color"].links[0]
    color_node = color_link.from_node
    original = color_node.image
    width, height = original.size
    raw = np.empty(width * height * 4, dtype=np.float32)
    original.pixels.foreach_get(raw)
    pixels = raw.reshape(height, width, 4)
    mesh = body.data
    mesh.calc_loop_triangles()
    uv = mesh.uv_layers.active.data
    socket = np.array((.121, .107, .115), dtype=np.float32)
    area = 0
    for triangle in mesh.loop_triangles:
        points = np.array([mesh.vertices[i].co[:] for i in triangle.vertices])
        z_min, z_max = points[:, 2].min(), points[:, 2].max()
        if z_min > .928 or z_max < .876 or points[:, 1].min() > -.124:
            continue
        side = 1 if points[:, 0].mean() > 0 else -1
        x_mid = .0561 * side + .0003
        if points[:, 0].min() > x_mid + .03 or points[:, 0].max() < x_mid - .03:
            continue
        texels = np.array([uv[index].uv[:] for index in triangle.loops]) * (width, height)
        left, low = np.maximum(0, np.floor(texels.min(axis=0)).astype(int))
        right, high = np.minimum((width, height), np.ceil(texels.max(axis=0)).astype(int))
        if right <= left or high <= low:
            continue
        a, b, c = texels
        ab, ac = b - a, c - a
        cross = ab[0] * ac[1] - ab[1] * ac[0]
        if abs(cross) < .01:
            continue
        px, py = np.meshgrid(np.arange(left, right) + .5 - a[0], np.arange(low, high) + .5 - a[1])
        u = (px * ac[1] - py * ac[0]) / cross
        v = (ab[0] * py - ab[1] * px) / cross
        inside = (u >= -.001) & (v >= -.001) & (u + v <= 1.001)
        x, y, z = [points[0, axis] + (points[1, axis] - points[0, axis]) * u +
                   (points[2, axis] - points[0, axis]) * v for axis in range(3)]
        distance = ((x - x_mid) / .0267) ** 2 + ((z - .9022) / .0230) ** 2
        blend = np.clip((1.26 - distance) / .37, 0, 1)
        blend *= inside & (y < -.116)
        if not np.any(blend):
            continue
        area += np.count_nonzero(blend)
        view = pixels[low:high, left:right, :3]
        view[:] = view * (1 - blend[..., None]) + socket * blend[..., None]
    if area < 1000:
        raise RuntimeError("The UV eye socket paint did not cover both eye caps.")
    revised = bpy.data.images.new("Tencent paint with blended eye sockets",
                                  width=width, height=height, alpha=True, float_buffer=False)
    revised.colorspace_settings.name = original.colorspace_settings.name
    revised.pixels.foreach_set(raw)
    revised.pack()
    color_node.image = revised
    original.use_fake_user = True
    print("EYE SOCKET PAINT", area, "texels", flush=True)



def add_whiskers(armature):
    material = base_material("Whiskers", "978B82", .58)
    vertices, faces = [], []
    rings, sides = 13, 6
    for sign in (-1, 1):
        for n in range(3):
            start = len(vertices)
            for ring in range(rings):
                t = ring / (rings - 1)
                x = sign * (.039 + .004 * n + (.121 - .006 * n) * t)
                y = -.236 + .065 * t + .044 * t ** 2 + .003 * n
                z = .828 - .011 * n + (.028 - .014 * n) * t - .009 * t ** 2
                radius = .00089 * (1. - t) + .00010
                for side in range(sides):
                    angle = math.tau * side / sides
                    vertices.append((x, y + radius * math.cos(angle), z + radius * math.sin(angle)))
                if ring:
                    for side in range(sides):
                        a = start + (ring - 1) * sides + side
                        b = start + (ring - 1) * sides + (side + 1) % sides
                        face = (a, b, b + sides, a + sides)
                        faces.append(face if sign < 0 else face[::-1])
    whiskers = mesh_object("Whiskers", vertices, faces)
    whiskers.data.materials.append(material)
    skin(whiskers, armature, [{"Head": 1}] * len(vertices))



def add_shape(object, name, positions):
    if not object.data.shape_keys:
        object.shape_key_add(name="Basis")
    shape = object.shape_key_add(name=name)
    for entry, position in zip(shape.data, positions, strict=True):
        entry.co = position
    return shape


def eye_center(sign):
    return (.0561 * sign + .0003, -.145, .9015)


def eye_point(center, theta, altitude, extra=0):
    x, y, z = center
    r = math.cos(altitude)
    return (
        x + (.0236 + extra) * r * math.sin(theta),
        y - (.0187 + extra) * r * math.cos(theta),
        z + (.0204 + extra) * math.sin(altitude),
    )


def make_eye(side, sign, armature, lid_material):
    center = Vector(eye_center(sign))
    vertices = []
    triangles = []
    layers = [.001, .12, .29, .40, .45, .49, .57, .76, 1.0, 1.34, 1.70, 2.15, 2.65, 3.12]
    ring_steps = 40
    # Each ring is concentric around the forward direction.
    for angle in layers:
        for sector in range(ring_steps):
            phi = math.tau * sector / ring_steps
            vertices.append(center + Vector((
                .0236 * math.sin(angle) * math.cos(phi),
                -.0187 * math.cos(angle),
                .0204 * math.sin(angle) * math.sin(phi),
            )))
    for row in range(len(layers) - 1):
        for step in range(ring_steps):
            a = row * ring_steps + step
            b = row * ring_steps + (step + 1) % ring_steps
            triangles.append((a, b, b + ring_steps, a + ring_steps))
    triangles.append(tuple(reversed(range(ring_steps))))
    triangles.append(tuple(range(len(vertices) - ring_steps, len(vertices))))
    eyeball = mesh_object("Eyeball_" + side, vertices, triangles)
    colors = (
        ("Pupil", "0A0808", .19), ("Inner brown", "573426", .24),
        ("Amber iris", "8F5B33", .27), ("Iris rim", "2C201C", .30),
        ("Sclera", "DBD6D2", .25),
    )
    for label, color, roughness in colors:
        material = bpy.data.materials.get(label) or base_material(label, color, roughness)
        eyeball.data.materials.append(material)
    region = (0, 0, 1, 2, 3, 4, 4, 4, 4, 4, 4, 4, 4)
    for index, face in enumerate(eyeball.data.polygons):
        face.material_index = region[index // ring_steps] if index < len(region) * ring_steps else (
            0 if index == len(region) * ring_steps else 4)
    skin(eyeball, armature, [{"Eye_" + side: 1}] * len(vertices))

    for lid, direction, opening, closing in (
        ("Upper", 1, .91, -.19), ("Lower", -1, -.94, -.15)
    ):
        lid_vertices, closed, faces = [], [], []
        columns = 29
        rows = 9
        for row in range(rows):
            fraction = row / (rows - 1)
            for column in range(columns):
                theta = math.radians(-98 + 196 * column / (columns - 1))
                taper = (.13 + .87 * math.cos(abs(theta) * .90) ** 2)
                open_z = fraction * (direction * 1.558 - opening) + opening
                close_start = opening + (closing - opening) * taper
                close_z = fraction * (direction * 1.558 - close_start) + close_start
                lid_vertices.append(eye_point(center, theta, open_z, .0014))
                closed.append(eye_point(center, theta, close_z, .00155))
                if row and column:
                    corner = row * columns + column
                    faces.append((corner - columns - 1, corner - columns, corner, corner - 1))
        if direction < 0:
            faces = [tuple(reversed(face)) for face in faces]
        eyelid = mesh_object(lid + "Lid_" + side, lid_vertices, faces)
        eyelid.data.materials.append(lid_material)
        add_shape(eyelid, "Blink_" + side, closed)
        skin(eyelid, armature, [{"Head": 1}] * len(lid_vertices))


def smile_seam(x):
    return .7995 + .0170 * (abs(x) / .059) ** 1.63


def jaw_pose(point):
    x, y, z = point
    seam = smile_seam(x)
    drop = (1 - strength(.047, .073, abs(x))) * (1 - strength(seam - .0015, seam + .004, z))
    drop *= strength(.755, .775, z) * (1 - strength(-.18, -.119, y))
    hinge = Vector((0, -.111, .807))
    moved = hinge + Quaternion((1, 0, 0), .235 * drop) @ (point - hinge)
    return moved


def add_muzzle(body, armature):
    add_shape(body, "JawOpen", (jaw_pose(v.co) for v in body.data.vertices))
    smile = []
    for v in body.data.vertices:
        x, y, z = v.co
        amount = strength(.018, .042, abs(x)) * (1 - strength(.048, .078, abs(x)))
        amount *= 1 - strength(.002, .027, abs(z - smile_seam(x)))
        amount *= 1 - strength(-.170, -.11, y)
        smile.append(v.co + Vector((math.copysign(.002, x), -.0007, .008)) * amount)
    add_shape(body, "MouthSmile", smile)

    vertices, open_mouth, faces = [], [], []
    width, rows = 31, 7
    cavity = base_material("Mouth interior", "23181D", .85)
    for row in range(rows):
        blend = row / (rows - 1)
        for column in range(width):
            x = .054 * (2 * column / (width - 1) - 1)
            seam = smile_seam(x)
            hit, point, _, _ = body.ray_cast((x, -.55, seam - .0018), (0, 1, 0))
            if not hit:
                point = Vector((x, -.19, seam))
            arch = max(0., 1 - (abs(x) / .054) ** 2)
            cover = point.y - .0060
            static_z = seam - blend * .0018 * arch
            vertices.append((x, cover, static_z))
            open_mouth.append((x, cover + .005 * math.sin(math.pi * blend) * arch + .002 * blend,
                               static_z - .0235 * blend * arch))
            if row and column:
                index = row * width + column
                faces.append((index - width - 1, index - 1, index, index - width))
    mouth = mesh_object("MouthInterior", vertices, faces)
    mouth.data.materials.append(cavity)
    add_shape(mouth, "JawOpen", open_mouth)
    skin(mouth, armature, [{"Head": 1}] * len(vertices))


def build():
    if not SOURCE.is_file():
        raise FileNotFoundError(SOURCE)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(SOURCE), use_anim=False)
    body = next(item for item in bpy.context.scene.objects if item.type == "MESH")
    if len(body.data.vertices) != 8581 or not body.data.uv_layers:
        raise RuntimeError("The paint export does not match the verified slim body.")
    body.name = "RaccoonBody"
    bpy.ops.object.select_all(action="DESELECT")
    body.select_set(True)
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    fill_body_holes(body)
    shape_face(body)
    for face in body.data.polygons:
        face.use_smooth = True
    armature = make_rig()
    tables = [weights_for(vertex.co) for vertex in body.data.vertices]
    skin(body, armature, smooth_body_weights(body, tables))

    body_mat = body.data.materials[0]
    body_mat.name = "Tencent fur"
    paint_eye_sockets(body, body_mat)
    shader = body_mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Specular IOR Level"].default_value = .28
    metallic = shader.inputs["Metallic"]
    for link in list(metallic.links):
        body_mat.node_tree.links.remove(link)
    metallic.default_value = 0.
    for node in body_mat.node_tree.nodes:
        if node.type == "NORMAL_MAP":
            node.inputs["Strength"].default_value = .18
    roughness = shader.inputs["Roughness"]
    for link in list(roughness.links):
        body_mat.node_tree.links.remove(link)
    roughness.default_value = .71
    eyelid = base_material("Eyelid charcoal", "332D32", .72)
    for side, sign in (("L", 1), ("R", -1)):
        make_eye(side, sign, armature, eyelid)
    add_muzzle(body, armature)
    add_whiskers(armature)
    bpy.ops.file.pack_all()
    print("BASE", len(body.data.vertices), len(armature.data.bones),
          [(image.name, list(image.size), bool(image.packed_files)) for image in bpy.data.images
           if image.size[0] > 100], flush=True)
    bpy.context.scene.render.fps = 30
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(BUILD / "Raccoon - Base Rig.blend"))


if __name__ == "__main__":
    build()




