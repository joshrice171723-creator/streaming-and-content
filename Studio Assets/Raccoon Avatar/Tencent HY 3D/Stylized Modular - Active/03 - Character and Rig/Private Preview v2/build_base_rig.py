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
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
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
    for iteration in range(4):
        start = [vertex.co.copy() for vertex in mesh.vertices]
        for vertex in mesh.vertices:
            index = vertex.index
            x, y, z = start[index]
            if index not in connected or z < .797 or z > 1.087 or not neighbors[index]:
                continue
            if y < -.205:
                continue
            average = sum((start[other] for other in neighbors[index]), Vector()) / len(neighbors[index])
            movement = (average - start[index]) * .23
            if movement.length > .0011:
                movement.length = .0011
            # Keep the pointed outer ends of the ear and cheek clumps.
            outer = strength(.147,.19,abs(x)) if z < .95 else strength(1.04,1.088,z)
            vertex.co += movement * (1 - outer*.8)
    for vertex in mesh.vertices:
        x,y,z=vertex.co
        if vertex.index not in connected or z < .775:
            continue
        polar=((abs(x-.0003)-.0561)/.0325)**2+((z-.902)/.029)**2
        pocket=(1-strength(.37,1.4,polar))*(1-strength(-.15,-.127,y))
        vertex.co.y += .031*pocket
        # Broaden the muzzle pads and draw the tip closer to the head.
        muzzle=(1-strength(.045,.076,abs(x)))*(1-strength(.848,.879,z))*strength(.779,.805,z)
        muzzle*=1-strength(-.178,-.134,y)
        vertex.co.x += x*.13*muzzle
        vertex.co.y += .005*muzzle
        # Reduce the heavy, repeated rear-cheek shelf depth.
        cheek=strength(.098,.143,abs(x))*(1-strength(.899,.95,z))*strength(.784,.82,z)
        vertex.co.y -= .004*cheek*strength(-.085,.03,y)
        if abs(x)<.069 and y<-.17 and .79<z<.82:
            vertex.co.z += .0045*strength(.014,.062,x)
    mesh.update()
    mesh.update()
    for edge in mesh.edges:
        edge.use_edge_sharp=False
    if mesh.has_custom_normals:
        bpy.context.view_layer.objects.active=body
        bpy.ops.mesh.customdata_custom_splitnormals_clear()


def paint_eye_sockets(body, material):
    shader=material.node_tree.nodes.get("Principled BSDF")
    color_node=shader.inputs["Base Color"].links[0].from_node
    original=color_node.image
    width,height=original.size
    raw=np.empty(width*height*4,dtype=np.float32)
    original.pixels.foreach_get(raw)
    pixels=raw.reshape(height,width,4)
    mesh=body.data
    mesh.calc_loop_triangles()
    uv=mesh.uv_layers.active.data
    def rgb(code):
        srgb=np.array([int(code[i:i+2],16)/255 for i in (0,2,4)],dtype=np.float32)
        return np.where(srgb<=.04045,srgb/12.92,((srgb+.055)/1.055)**2.4)
    base=rgb("51474B")
    dark=rgb("252329")
    cheek_color=rgb("AAA4A1")
    muzzle_color=rgb("C0C1BE")
    ear_color=rgb("26252A")
    for tri in mesh.loop_triangles:
        points=np.array([mesh.vertices[i].co[:] for i in tri.vertices])
        if points[:,2].max()<.781:
            continue
        texels=np.array([uv[i].uv[:] for i in tri.loops])*(width,height)
        left,low=np.maximum(0,np.floor(texels.min(axis=0)).astype(int))
        right,high=np.minimum((width,height),np.ceil(texels.max(axis=0)).astype(int))
        if right<=left or high<=low: continue
        a,b,c=texels
        ab,ac=b-a,c-a
        cross=ab[0]*ac[1]-ab[1]*ac[0]
        if abs(cross)<.01: continue
        px,py=np.meshgrid(np.arange(left,right)+.5-a[0],np.arange(low,high)+.5-a[1])
        u=(px*ac[1]-py*ac[0])/cross
        v=(ab[0]*py-ab[1]*px)/cross
        inside=(u>=-.001)&(v>=-.001)&(u+v<=1.001)
        x,y,z=[points[0,i]+(points[1,i]-points[0,i])*u+(points[2,i]-points[0,i])*v for i in range(3)]
        ax=np.abs(x-.0003)
        def smooth(lo,hi,value):
            t=np.clip((value-lo)/(hi-lo),0,1)
            return t*t*(3-2*t)
        face=smooth(.785,.808,z)*(1-smooth(-.035,.08,y))*inside
        view=pixels[low:high,left:right,:3]
        original_color=view.copy()
        luminance=(original_color*np.array((.2126,.7152,.0722))).sum(axis=2)
        # Reuse the approved Tencent fur-shaped islands and pale brow details.
        neutral=original_color*.93
        dark_island=(1-smooth(.085,.19,luminance))*face
        color=neutral*(1-dark_island[...,None])+dark*dark_island[...,None]
        # Two curved socket lobes add continuity around the moving eye geometry.
        lobe=((ax-.063)/.055)**2+((z-.883)/.048)**2
        socket=(1-smooth(.76,1.15,lobe))*face*(1-smooth(.925,.939,z))
        color=color*(1-socket[...,None])+dark*socket[...,None]
        # Keep the source muzzle, eyebrows, and pale cheek tips intact.
        nose=(1-smooth(.024,.034,ax))*smooth(.811,.82,z)*(1-smooth(.85,.86,z))
        nose*=1-smooth(-.237,-.216,y)
        color=color*(1-nose[...,None])+rgb("111315")*nose[...,None]
        alpha=face*.90
        view[:]=original_color*(1-alpha[...,None])+color*alpha[...,None]
    revised=bpy.data.images.new("Reference charcoal fur and clean face markings",width=width,height=height,alpha=True)
    revised.colorspace_settings.name=original.colorspace_settings.name
    revised.pixels.foreach_set(raw)
    revised.pack()
    color_node.image=revised
    original.use_fake_user=True


def add_whiskers(armature):
    material = base_material("Whiskers", "978B82", .58)
    vertices, faces = [], []
    rings, sides = 13, 6
    for sign in (-1, 1):
        for n in range(4):
            start = len(vertices)
            for ring in range(rings):
                t = ring / (rings - 1)
                x = sign * (.036 + .0047 * n + (.100 - .009 * n) * t)
                y = -.236 + .065 * t + .044 * t ** 2 + .003 * n
                z = .836 - .010 * n + (.029 - .017 * n) * t - .009 * t ** 2
                radius = .00058 * (1. - t) + .00007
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
    shape.value = 0.0
    return shape


def eye_center(sign):
    return (.0561 * sign + .0003, -.135, .902)


def eye_point(center, theta, altitude, extra=0):
    x, y, z = center
    r = math.cos(altitude)
    return (
        x + (.029 + extra) * r * math.sin(theta),
        y - (.020 + extra) * r * math.cos(theta),
        z + (.025 + extra) * math.sin(altitude),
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
                .029 * math.sin(angle) * math.cos(phi),
                -.020 * math.cos(angle),
                .025 * math.sin(angle) * math.sin(phi),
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
        ("Pupil", "0A0808", .19), ("Inner brown", "684030", .24),
        ("Amber iris", "A56E3D", .27), ("Iris rim", "2C201C", .30),
        ("Sclera", "DBD6D2", .25),
    )
    for label, color, roughness in colors:
        material = bpy.data.materials.get(label) or base_material(label, color, roughness)
        eyeball.data.materials.append(material)
    region = (0, 0, 1, 2, 2, 3, 4, 4, 4, 4, 4, 4, 4)
    for index, face in enumerate(eyeball.data.polygons):
        face.material_index = region[index // ring_steps] if index < len(region) * ring_steps else (
            0 if index == len(region) * ring_steps else 4)
    skin(eyeball, armature, [{"Eye_" + side: 1}] * len(vertices))

    for lid,direction,opening in (("Upper",1,.93),("Lower",-1,-.88)):
        lid_vertices,closed,faces=[],[],[]
        columns,rows=41,9
        for row in range(rows):
            fraction=row/(rows-1)
            for column in range(columns):
                theta=math.radians(-94+188*column/(columns-1))
                taper=max(0,math.cos(theta))**.45
                edge=opening*taper + .065*math.sin(theta)*sign
                edge_closed=-.06*taper+.065*math.sin(theta)*sign
                altitude=edge*(1-fraction)+direction*1.565*fraction
                close_altitude=edge_closed*(1-fraction)+direction*1.565*fraction
                lid_vertices.append(eye_point(center,theta,altitude,.0011))
                closed.append(eye_point(center,theta,close_altitude,.0012))
                if row and column:
                    a=row*columns+column
                    faces.append((a-columns-1,a-columns,a,a-1))
        eyelid=mesh_object(lid+"Lid_"+side,lid_vertices,faces)
        eyelid.data.materials.append(lid_material)
        add_shape(eyelid,"Blink_"+side,closed)
        skin(eyelid,armature,[{"Head":1}]*len(lid_vertices))


def smile_seam(x):
    return .7995 + .0170 * (abs(x) / .059) ** 1.63


def jaw_pose(point, lower=False):
    x, y, z = point
    seam = smile_seam(x)
    drop = (1 - strength(.047, .073, abs(x))) * (1 - strength(seam - .0015, seam + .004, z))
    drop *= strength(.755, .775, z) * (1 - strength(-.18, -.119, y))
    if lower:
        drop=max(drop,(1-strength(.05,.068,abs(x)))*strength(.758,.780,z))
    hinge = Vector((0, -.111, .807))
    moved = hinge + Quaternion((1, 0, 0), .235 * drop) @ (point - hinge)
    return moved


def add_muzzle(body, armature):
    add_shape(body, "JawOpen", (jaw_pose(v.co, v.index in LOWER_MOUTH) for v in body.data.vertices))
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
            arch = max(0., 1 - (abs(x) / .054) ** 2)
            cover = -.228+.078*(abs(x)/.060)**1.7+.0025
            static_z = seam - blend * .0018 * arch
            vertices.append((x, cover, static_z))
            open_mouth.append((x, cover + .005 * math.sin(math.pi * blend) * arch + .002 * blend,
                               static_z - .0235 * blend * arch))
            if row and column:
                index = row * width + column
                faces.append((index - width - 1, index - 1, index, index - width))
    lip_material=base_material("Lip border","43383B",.67)
    for lower in (False,True):
        lip_vertices,lip_faces=[],[]
        for ring in range(49):
            x=-.060+ring*.12/48
            z=smile_seam(x)+(-.0007 if lower else .0007)
            y=-.228+.078*(abs(x)/.060)**1.7
            for n in range(8):
                a=math.tau*n/8
                lip_vertices.append((x,y-.0008+math.cos(a)*.0009,z+math.sin(a)*.0010))
            if ring:
                for n in range(8):
                    a=(ring-1)*8+n
                    b=(ring-1)*8+(n+1)%8
                    lip_faces.append((a,b,b+8,a+8))
        lip=mesh_object("LowerLip" if lower else "UpperLip",lip_vertices,lip_faces)
        lip.data.materials.append(lip_material)
        if lower:
            add_shape(lip,"JawOpen",[jaw_pose(Vector(p),True) for p in lip_vertices])
        skin(lip,armature,[{"Head":1}]*len(lip_vertices))
    mouth = mesh_object("MouthInterior", vertices, faces)
    mouth.data.materials.append(cavity)
    add_shape(mouth, "JawOpen", open_mouth)
    skin(mouth, armature, [{"Head": 1}] * len(vertices))



def make_sphere(name, center, scale, material, armature, jaw=False):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, location=center)
    object=bpy.context.object
    object.name=name
    object.scale=scale
    bpy.ops.object.transform_apply(location=True,rotation=True,scale=True)
    for face in object.data.polygons: face.use_smooth=True
    object.data.materials.append(material)
    if jaw:
        add_shape(object,"JawOpen",[jaw_pose(vertex.co) for vertex in object.data.vertices])
    skin(object,armature,[{"Head":1}]*len(object.data.vertices))
    return object


def add_face_details(body, armature):
    nose=base_material("Smooth black nose","111315",.24)
    nostril=base_material("Nostril interior","050607",.95)
    nostril.node_tree.nodes.get("Principled BSDF").inputs["Specular IOR Level"].default_value=0
    # Follow the connected muzzle and cover the malformed generated nose cap.
    nose_object=make_sphere("Nose",(.0003,-.263,.836),(.0295,.019,.0185),nose,armature)
    for vertex in nose_object.data.vertices:
        taper=strength(.818,.847,vertex.co.z)
        vertex.co.x *= .72+.28*taper
    for sign in (-1,1):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=20,ring_count=12,
            location=(.0003+sign*.0155,-.280,.8315))
        cutter=bpy.context.object
        cutter.scale=(.0063,.006,.0045)
        bpy.ops.object.transform_apply(location=True,rotation=True,scale=True)
        bpy.context.view_layer.objects.active=nose_object
        boolean=nose_object.modifiers.new("Recessed nostril","BOOLEAN")
        boolean.operation="DIFFERENCE"
        boolean.object=cutter
        bpy.ops.object.modifier_apply(modifier=boolean.name)
        bpy.data.objects.remove(cutter,do_unlink=True)
    for face in nose_object.data.polygons:
        face.use_smooth=True
    tooth=base_material("Ivory teeth","CEC7B5",.36)
    # Small upper teeth stay with the head while the lower muzzle opens.
    for n in range(8):
        x=-.036+n*.0103
        seam=smile_seam(x)
        y=-.228+.078*(abs(x)/.060)**1.7
        make_sphere("UpperTooth_"+str(n),(x,y+.002,seam-.0014),
                    (.0038,.0019,.0012),tooth,armature)
    tongue=base_material("Tongue","7E454D",.72)
    make_sphere("Tongue",(.0003,-.194,.791),(.018,.006,.004),tongue,armature,True)



LOWER_MOUTH=set()


def split_mouth(body):
    bm=bmesh.new()
    bm.from_mesh(body.data)
    # Flatten the desired smile curve temporarily to cut a stable seam.
    for vertex in bm.verts:
        vertex.co.z-=smile_seam(vertex.co.x)
    faces=[face for face in bm.faces if abs(face.calc_center_median().x)<.070
           and face.calc_center_median().y<-.13 and abs(face.calc_center_median().z)<.028]
    edges=set(edge for face in faces for edge in face.edges)
    verts=set(vertex for face in faces for vertex in face.verts)
    result=bmesh.ops.bisect_plane(bm,geom=list(faces)+list(edges)+list(verts),
        dist=.000001,plane_co=(0,0,0),plane_no=(0,0,1),clear_inner=False,clear_outer=False)
    seam=[edge for edge in result["geom_cut"] if isinstance(edge,bmesh.types.BMEdge)
          and all(abs(vertex.co.z)<.000002 for vertex in edge.verts)
          and abs(sum(vertex.co.x for vertex in edge.verts)/2)<.063]
    bmesh.ops.split_edges(bm,edges=seam)
    bm.verts.ensure_lookup_table()
    bm.verts.index_update()
    lower={vertex.index for vertex in bm.verts if abs(vertex.co.z)<.000003
           and any(face.calc_center_median().z<-.000001 for face in vertex.link_faces)}
    for vertex in bm.verts:
        vertex.co.z+=smile_seam(vertex.co.x)
    bm.to_mesh(body.data)
    bm.free()
    LOWER_MOUTH.update(lower)
    print("MOUTH SEAM",len(seam),"edges",len(lower),"lower vertices",len(body.data.vertices),flush=True)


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
    split_mouth(body)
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
            node.inputs["Strength"].default_value = .055
    roughness = shader.inputs["Roughness"]
    for link in list(roughness.links):
        body_mat.node_tree.links.remove(link)
    roughness.default_value = .71
    eyelid = base_material("Eyelid charcoal", "252329", .72)
    for side, sign in (("L", 1), ("R", -1)):
        make_eye(side, sign, armature, eyelid)
    add_muzzle(body, armature)
    add_whiskers(armature)
    add_face_details(body, armature)
    for obj in bpy.context.scene.objects:
        if obj.type == "MESH" and obj.data.shape_keys:
            for shape in list(obj.data.shape_keys.key_blocks)[1:]:
                shape.value = 0.0
    bpy.ops.file.pack_all()
    print("BASE", len(body.data.vertices), len(armature.data.bones),
          [(image.name, list(image.size), bool(image.packed_files)) for image in bpy.data.images
           if image.size[0] > 100], flush=True)
    bpy.context.scene.render.fps = 30
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(BUILD / "Raccoon - Base Rig.blend"))


if __name__ == "__main__":
    build()




