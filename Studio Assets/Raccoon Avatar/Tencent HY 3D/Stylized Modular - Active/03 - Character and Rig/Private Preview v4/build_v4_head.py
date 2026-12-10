"""Build a local head correction from the unchanged V1 master.

Keep all original body indices. Append the eye and mouth loops.
Use the same mouth rim for skin, lips, cavity, and jaw motion.
"""
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import bmesh
import bpy
from mathutils import Quaternion, Vector, geometry
from mathutils.bvhtree import BVHTree

BUILD = Path(__file__).absolute().parent
ACTIVE = BUILD.parents[1]
SOURCE = ACTIVE / '03 - Character and Rig' / 'Private Preview v1' / 'Raccoon - Dressed Master.blend'
MASK_SOURCE = ACTIVE / '04 - Wardrobe and Props' / 'Wardrobe - Final Fit' / 'garment-body-coverage.json'
GEAR = ('Hoodie', 'Crewneck', 'Vest', 'CargoPants', 'Gloves', 'Goggles', 'Headset_Teal', 'Headset_B')


def smooth(low, high, value):
    t = min(1.0, max(0.0, (value - low) / (high - low)))
    return t * t * (3.0 - 2.0 * t)


def linear_rgb(code):
    values = [int(code[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in values)


def material(name, color, roughness=.65):
    result = bpy.data.materials.new(name)
    result.use_nodes = True
    shader = result.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (*linear_rgb(color), 1)
    shader.inputs['Roughness'].default_value = roughness
    result.diffuse_color = (*linear_rgb(color), 1)
    return result


def mesh_object(name, vertices, faces):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    for face in mesh.polygons:
        face.use_smooth = True
    return obj


def skin_head(obj, rig, bone='Head'):
    group = obj.vertex_groups.new(name=bone)
    group.add(list(range(len(obj.data.vertices))), 1.0, 'REPLACE')
    obj.parent = rig
    modifier = obj.modifiers.new('Raccoon skin', 'ARMATURE')
    modifier.object = rig
    modifier.use_deform_preserve_volume = True


def add_shape(obj, name, delta):
    if not obj.data.shape_keys:
        obj.shape_key_add(name='Basis')
    key = obj.shape_key_add(name=name)
    for i, point in enumerate(key.data):
        point.co = obj.data.vertices[i].co + delta.get(i, Vector())
    key.value = 0.0
    return key


def seam(x):
    return .8005 + .0148 * (abs(x) / .060) ** 1.65 + .0012 * (x / .060)


class HeadPatch:
    def __init__(self, body, protected):
        self.body = body
        self.original_mesh = body.data
        self.vertices = [v.co.copy() for v in body.data.vertices]
        self.original = [p.copy() for p in self.vertices]
        self.original_count = len(self.vertices)
        self.protected = protected
        self.faces = [list(p.vertices) for p in body.data.polygons]
        self.uvs = [[body.data.uv_layers.active.data[i].uv.copy() for i in p.loop_indices] for p in body.data.polygons]
        self.materials = [p.material_index for p in body.data.polygons]
        self.removed = set()
        self.deltas = {name: {} for name in ('Blink_L', 'Blink_R', 'BlinkArc_L', 'BlinkArc_R', 'JawOpen', 'MouthSmile')}
        self.patch_labels = {}
        self.rim = {}
        self.original_mesh.calc_loop_triangles()
        self.triangles = list(self.original_mesh.loop_triangles)
        self.tree = BVHTree.FromPolygons(self.original, [tuple(t.vertices) for t in self.triangles], all_triangles=True)

    def sample_uv(self, point):
        closest, _, index, _ = self.tree.find_nearest(point)
        tri = self.triangles[index]
        positions = [self.original[i] for i in tri.vertices]
        values = [Vector((*self.original_mesh.uv_layers.active.data[i].uv, 0)) for i in tri.loops]
        uv = geometry.barycentric_transform(closest, *positions, *values)
        return Vector((uv.x, uv.y))

    def append_vertex(self, position, label, delta=None):
        index = len(self.vertices)
        self.vertices.append(Vector(position))
        self.patch_labels[index] = label
        if delta:
            for name, value in delta.items():
                self.deltas[name][index] = Vector(value)
        return index

    def append_face(self, face, material_index=0):
        self.faces.append(list(face))
        self.uvs.append([self.sample_uv(self.vertices[i]) for i in face])
        self.materials.append(material_index)

    def cut(self, predicate):
        selected = {p.index for p in self.original_mesh.polygons if predicate(p.center)}
        kept_edges = Counter(tuple(sorted(e)) for p in self.original_mesh.polygons if p.index not in selected for e in p.edge_keys)
        selected_edges = Counter(tuple(sorted(e)) for p in self.original_mesh.polygons if p.index in selected for e in p.edge_keys)
        boundary_edges = [e for e in selected_edges if kept_edges[e] > 0]
        neighbors = defaultdict(list)
        for a, b in boundary_edges:
            neighbors[a].append(b)
            neighbors[b].append(a)
        if not neighbors or any(len(row) != 2 for row in neighbors.values()):
            raise RuntimeError(f'Patch boundary is not one clean loop: {Counter(map(len, neighbors.values()))}')
        start = min(neighbors)
        loop, previous, current = [], None, start
        while not loop or current != start:
            loop.append(current)
            choices = [v for v in neighbors[current] if v != previous]
            following = choices[0]
            previous, current = current, following
            if len(loop) > len(neighbors):
                raise RuntimeError('Patch boundary did not close.')
        if len(loop) != len(neighbors):
            raise RuntimeError('Patch has multiple outside boundaries.')
        area = sum(self.vertices[a].x * self.vertices[b].z - self.vertices[b].x * self.vertices[a].z for a, b in zip(loop, loop[1:] + loop[:1]))
        if area < 0:
            loop.reverse()
        self.removed.update(selected)
        return loop

    def prepare_boundary(self, loop, angle):
        raw = [angle(self.vertices[i]) % math.tau for i in loop]
        start = min(range(len(loop)), key=lambda i: raw[i])
        loop = loop[start:] + loop[:start]
        raw = raw[start:] + raw[:start]
        if any(b <= a for a, b in zip(raw, raw[1:])):
            # This source boundary is coarse. Use a monotonic arc parameter.
            lengths = [(self.vertices[b] - self.vertices[a]).length for a, b in zip(loop, loop[1:] + loop[:1])]
            total, travel = sum(lengths), 0.0
            raw = []
            for length in lengths:
                raw.append((travel / total) * math.tau)
                travel += length
        return loop, raw

    def boundary_point(self, loop, angles, theta):
        theta %= math.tau
        if theta < angles[0]:
            theta += math.tau
        extended = angles + [angles[0] + math.tau]
        for i in range(len(loop)):
            if extended[i] <= theta <= extended[i + 1]:
                amount = (theta - extended[i]) / (extended[i + 1] - extended[i])
                return self.vertices[loop[i]].lerp(self.vertices[loop[(i + 1) % len(loop)]], amount)
        raise RuntimeError('Boundary interpolation missed its segment.')

    def join_unequal(self, outer, outer_angles, inner):
        # Triangulate only the transition from the coarse Tencent edge loop.
        n, m = len(outer), len(inner)
        ia = ib = 0
        first_theta = outer_angles[0]
        inner_angles = [math.tau * i / m for i in range(m)]
        offset = next((i for i, t in enumerate(inner_angles) if t >= first_theta), 0)
        inner = inner[offset:] + inner[:offset]
        inner_angles = inner_angles[offset:] + [t + math.tau for t in inner_angles[:offset]]
        oa = outer_angles + [outer_angles[0] + math.tau]
        ibase = inner_angles[0]
        # Shift the seam to the same location on both loops.
        oa = [t if t >= ibase - .15 else t + math.tau for t in oa]
        if oa[-1] < oa[0]:
            oa[-1] += math.tau
        while ia < n or ib < m:
            next_a = oa[ia + 1] if ia < n else float('inf')
            next_b = inner_angles[ib + 1] if ib + 1 < m else inner_angles[0] + math.tau if ib < m else float('inf')
            a, b = outer[ia % n], inner[ib % m]
            if abs(next_a - next_b) < 1e-6:
                self.append_face((a, outer[(ia + 1) % n], inner[(ib + 1) % m], b))
                ia += 1
                ib += 1
            elif next_a < next_b:
                self.append_face((a, outer[(ia + 1) % n], b))
                ia += 1
            else:
                self.append_face((a, inner[(ib + 1) % m], b))
                ib += 1

    def join(self, outer, inner, material_index=0):
        for i in range(len(outer)):
            j = (i + 1) % len(outer)
            self.append_face((outer[i], outer[j], inner[j], inner[i]), material_index)

    def eye(self, side, sign):
        cx, cy, cz = .0003 + sign * .0561, -.145, .9015
        loop = self.cut(lambda p: p.y < -.114 and ((p.x - cx) / .036) ** 2 + ((p.z - .902) / .032) ** 2 < 1)
        angle = lambda p: math.atan2((p.z - cz) / .032, (p.x - cx) / .036)
        loop, angles = self.prepare_boundary(loop, angle)
        count = 64
        previous = None
        def eye_surface(point):
            radial = 1 - ((point.x - cx) / .0236) ** 2 - ((point.z - cz) / .0236) ** 2
            return cy - .017464 * math.sqrt(max(0.0, radial)) if radial > 0 else None
        def tangent_patch(outer, inner, amount):
            travel = inner - outer
            _, normal, _, _ = self.tree.find_nearest(outer)
            start_tangent = travel - normal * travel.dot(normal)
            inner_normal = Vector(((inner.x - cx) / .0236 ** 2,
                                   (inner.y - cy) / .017464 ** 2,
                                   (inner.z - cz) / .0236 ** 2)).normalized()
            end_tangent = travel - inner_normal * travel.dot(inner_normal)
            t2, t3 = amount * amount, amount * amount * amount
            return outer * (2*t3-3*t2+1) + start_tangent * (t3-2*t2+amount) + inner * (-2*t3+3*t2) + end_tangent * (t3-t2)
        for row in range(1, 7):
            t = row / 6
            current = []
            for column in range(count):
                theta = math.tau * column / count
                dx = .0220 * math.cos(theta)
                dz = (.0156 if math.sin(theta) >= 0 else .0136) * math.sin(theta) + sign * .0014 * math.cos(theta)
                depth = math.sqrt(max(.000012, .0236 ** 2 - dx * dx - dz * dz))
                inner = Vector((cx + dx, cy - depth * .74 - .00065, cz + dz))
                outer = self.boundary_point(loop, angles, theta)
                point = tangent_patch(outer, inner, t)
                surface = eye_surface(point)
                if surface is not None:
                    point.y = min(point.y, surface - .00065)
                closed = Vector((cx + dx, cy - .0197 + .0026 * (dx / .0220) ** 2,
                                 cz - .0008 + sign * .0014 * math.cos(theta) + .0010 * (1 - (dx / .0220) ** 2)))
                target = outer.lerp(closed, t)
                surface = eye_surface(target)
                if surface is not None:
                    flat_y = cy - .0197 + .0026 * ((target.x - cx) / .0220) ** 2
                    target.y = min(target.y, surface - .0010, flat_y)
                delta = target - point
                # Add the minimum intermediate bow. Full closure remains flat.
                arc_amount = 0.0
                for blink in (.25, .5, .75):
                    check = point.lerp(target, blink)
                    surface = eye_surface(check)
                    if surface is not None:
                        arc_amount = max(arc_amount, (check.y - surface + .0008) / (4 * blink * (1 - blink)))
                arc = Vector((0, -max(0.0, arc_amount), 0))
                current.append(self.append_vertex(point, 'eye_' + side, {'Blink_' + side: delta, 'BlinkArc_' + side: arc}))
            if previous is None:
                self.join_unequal(loop, angles, current)
            else:
                self.join(previous, current)
            previous = current
        self.rim['eye_' + side] = previous
        print('EYE PATCH', side, len(loop), 'outer vertices', flush=True)

    def jaw_delta(self, point):
        x, y, z = point
        if y > -.115 or abs(x) > .085 or z < .755:
            return Vector()
        weight = (1 - smooth(.061, .086, abs(x))) * (1 - smooth(seam(x) - .010, seam(x) + .0007, z))
        weight *= smooth(.755, .778, z) * (1 - smooth(-.15, -.108, y))
        hinge = Vector((0, -.109, .805))
        return (hinge + Quaternion((1, 0, 0), .225 * weight) @ (point - hinge)) - point

    def mouth(self, lip_index, cavity_index):
        loop = self.cut(lambda p: p.y < -.14 and (p.x / .071) ** 2 + ((p.z - (.800 + .017 * (abs(p.x) / .059) ** 1.63)) / .018) ** 2 < 1)
        angle = lambda p: math.atan2((p.z - seam(p.x)) / .018, p.x / .071)
        loop, angles = self.prepare_boundary(loop, angle)
        for i, point in enumerate(self.vertices[:self.original_count]):
            if i not in self.protected:
                self.deltas['JawOpen'][i] = self.jaw_delta(point)
        count = 80
        previous = None
        inner_deltas = []
        row_amounts = (.16, .33, .50, .67, .82, .94, 1.0)
        for row, t in enumerate(row_amounts, 1):
            current = []
            for column in range(count):
                theta = math.tau * column / count
                x = .0600 * math.cos(theta)
                arch = abs(math.sin(theta))
                z = seam(x) + (.0014 if math.sin(theta) >= 0 else -.0008) * arch
                y = -.244 + .071 * (abs(x) / .063) ** 1.58
                inner = Vector((x, y, z))
                outer = self.boundary_point(loop, angles, theta)
                point = outer.lerp(inner, t)
                point.y -= .0018 * math.sin(math.pi * t)
                # One rim owns the mouth opening. Upper lip stays fixed.
                hinge = Vector((x, -.109, .805))
                lower = max(0.0, -math.sin(theta)) ** .65
                jaw_inner = (hinge + Quaternion((1, 0, 0), .225 * lower) @ (inner - hinge)) - inner
                jaw = self.jaw_delta(outer).lerp(jaw_inner, t)
                corner = smooth(.020, .052, abs(x)) * (1 - smooth(.056, .063, abs(x)))
                smile = Vector((math.copysign(.0015, x), -.0005, .0036)) * corner * t
                current.append(self.append_vertex(point, 'mouth_skin', {'JawOpen': jaw, 'MouthSmile': smile}))
                if row == len(row_amounts):
                    inner_deltas.append((jaw, smile))
            if previous is None:
                self.join_unequal(loop, angles, current)
            else:
                self.join(previous, current, lip_index if row == len(row_amounts) else 0)
            previous = current
        self.rim['mouth'] = previous
        # A continuous bowl extends behind the exact lip boundary.
        for depth, scale, motion in ((.004, .997, .98), (.015, .94, .88), (.031, .76, .58), (.047, .46, .22)):
            current = []
            for column, rim_index in enumerate(self.rim['mouth']):
                p = self.vertices[rim_index]
                center = Vector((0, p.y, seam(p.x)))
                point = center + (p - center) * scale + Vector((0, depth, 0))
                point.x = p.x * scale
                jaw, smile = inner_deltas[column]
                current.append(self.append_vertex(point, 'mouth_cavity', {'JawOpen': jaw * motion, 'MouthSmile': smile * motion}))
            self.join(previous, current, cavity_index)
            previous = current
        back = self.append_vertex((0, -.193, .802), 'mouth_cavity')
        for i in range(count):
            self.append_face((previous[i], previous[(i + 1) % count], back), cavity_index)
        print('MOUTH PATCH', len(loop), 'outer vertices; shared cavity rim', flush=True)

    def smooth_head(self):
        neighbors = defaultdict(set)
        for face in self.faces[:len(self.original_mesh.polygons)]:
            for i in face:
                neighbors[i].update(j for j in face if j != i)
        # Smooth the broad clump surfaces. Keep tip coordinates and wardrobe points.
        for iteration in range(9):
            start = [p.copy() for p in self.vertices]
            for i, p in enumerate(start[:self.original_count]):
                x, y, z = p
                if i in self.protected or z < .792 or z > 1.086 or not neighbors[i]:
                    continue
                cheek = smooth(.089, .125, abs(x)) * (1 - smooth(.173, .203, abs(x)))
                cheek *= smooth(.794, .820, z) * (1 - smooth(.941, .978, z))
                forehead = (1 - smooth(.09, .13, abs(x))) * smooth(.945, .977, z) * (1 - smooth(1.025, 1.052, z))
                amount = max(cheek, forehead) * .24
                if y < -.207:
                    amount = 0.0
                average = sum((start[j] for j in neighbors[i]), Vector()) / len(neighbors[i])
                shift = (average - p) * amount
                if shift.length > .00065:
                    shift.length = .00065
                self.vertices[i] += shift
        # Round the muzzle pads and tuck the original chipped cap behind the new nose.
        for i, p in enumerate(self.vertices[:self.original_count]):
            x, y, z = p
            if i in self.protected:
                continue
            muzzle = (1 - smooth(.048, .082, abs(x))) * smooth(.805, .819, z) * (1 - smooth(.85, .875, z))
            muzzle *= 1 - smooth(-.173, -.135, y)
            self.vertices[i].x += x * .09 * muzzle
            self.vertices[i].y += .004 * muzzle
            if abs(x) < .031 and .817 < z < .854 and y < -.249:
                self.vertices[i].y = max(self.vertices[i].y, -.253)

    def finish(self, lip_material, cavity_material):
        old = self.original_mesh
        groups = [{g.group: g.weight for g in v.groups} for v in old.vertices]
        group_names = [g.name for g in self.body.vertex_groups]
        slots = list(old.materials)
        faces, uvs, materials = [], [], []
        for i, face in enumerate(self.faces):
            if i not in self.removed:
                faces.append(face)
                uvs.append(self.uvs[i])
                materials.append(self.materials[i])
        mesh = bpy.data.meshes.new('V4 connected head and preserved body')
        mesh.from_pydata(self.vertices, [], faces)
        mesh.update()
        for m in slots + [lip_material, cavity_material]:
            mesh.materials.append(m)
        layer = mesh.uv_layers.new(name='UVMap')
        for face, row, mat in zip(mesh.polygons, uvs, materials):
            face.material_index = mat
            face.use_smooth = True
            for i, uv in zip(face.loop_indices, row):
                layer.data[i].uv = uv
        self.body.data = mesh
        for group in list(self.body.vertex_groups):
            self.body.vertex_groups.remove(group)
        for name in group_names:
            self.body.vertex_groups.new(name=name)
        for i, row in enumerate(groups):
            for group, weight in row.items():
                self.body.vertex_groups[group].add([i], weight, 'REPLACE')
        head_group = self.body.vertex_groups.get('Head') or self.body.vertex_groups.new(name='Head')
        head_group.add(list(range(self.original_count, len(mesh.vertices))), 1.0, 'REPLACE')
        for name, delta in self.deltas.items():
            add_shape(self.body, name, delta)
        for side in ('L', 'R'):
            key = mesh.shape_keys.key_blocks['BlinkArc_' + side]
            driver = key.driver_add('value').driver
            driver.expression = '4*b*(1-b)'
            variable = driver.variables.new()
            variable.name = 'b'
            variable.targets[0].id_type = 'KEY'
            variable.targets[0].id = mesh.shape_keys
            variable.targets[0].data_path = f'key_blocks["Blink_{side}"].value'
        return mesh


def face_tones(body, patch):
    """Keep Tencent maps. Add only a rough local face tint for this study."""
    mesh = body.data
    attribute = mesh.color_attributes.new(name='V4 local face tint', type='FLOAT_COLOR', domain='CORNER')
    dark, pale, nose = linear_rgb('202227'), linear_rgb('B5B3AE'), linear_rgb('111416')
    for face in mesh.polygons:
        for loop_index in face.loop_indices:
            vertex = mesh.vertices[mesh.loops[loop_index].vertex_index]
            x, y, z = vertex.co
            ax = abs(x - .0003)
            color, alpha = dark, 0.0
            if z > .79 and y < -.07:
                front = 1 - smooth(-.075, -.015, y)
                lobe = ((ax - .067) / .066) ** 2 + ((z - .889 + .055 * max(0, ax - .08)) / .049) ** 2
                mask = (1 - smooth(.86, 1.15, lobe)) * (1 - smooth(.923, .936, z))
                mask *= smooth(.021, .039, ax) * front
                alpha = .86 * mask
                muzzle = (1 - smooth(.053, .082, ax)) * smooth(.796, .814, z) * (1 - smooth(.846, .862, z))
                muzzle *= 1 - smooth(-.168, -.12, y)
                if muzzle > alpha:
                    color, alpha = pale, muzzle * .65
                if patch.patch_labels.get(vertex.index, '').startswith('eye_'):
                    brow = smooth(.920, .934, z)
                    color = tuple(d * (1 - brow) + p * brow for d, p in zip(dark, pale))
                    alpha = 1.0
                if patch.patch_labels.get(vertex.index) == 'mouth_skin':
                    color, alpha = pale, 1.0
                old_mouth = (1 - smooth(.060, .084, ax)) * smooth(.774, .786, z) * (1 - smooth(.806, .820, z))
                old_mouth *= 1 - smooth(-.17, -.12, y)
                if old_mouth > .15:
                    color, alpha = pale, max(alpha, old_mouth)
            if .989 < z < 1.10 and .082 < ax < .16 and y < .008:
                inside = smooth(.993, 1.018, z) * (1 - smooth(1.075, 1.104, z))
                inside *= smooth(.083, .102, ax) * (1 - smooth(.137, .161, ax))
                if inside > alpha:
                    color, alpha = dark, inside * .9
            attribute.data[loop_index].color = (*color, alpha)
    for mat in body.data.materials:
        if mat is None or mat.name.startswith('V4 lip') or mat.name.startswith('V4 mouth'):
            continue
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        shader = nodes.get('Principled BSDF')
        source = shader.inputs['Base Color'].links[0].from_socket
        tint = nodes.new('ShaderNodeVertexColor')
        tint.layer_name = attribute.name
        tint.label = 'Rough V4 face tint. Tencent map remains below.'
        mix = nodes.new('ShaderNodeMixRGB')
        mix.blend_type = 'MIX'
        links.new(source, mix.inputs[1])
        links.new(tint.outputs['Color'], mix.inputs[2])
        links.new(tint.outputs['Alpha'], mix.inputs[0])
        links.new(mix.outputs[0], shader.inputs['Base Color'])
        for node in nodes:
            if node.type == 'NORMAL_MAP':
                node.inputs['Strength'].default_value = .035


def make_eye(side, sign, rig):
    center = Vector((.0003 + sign * .0561, -.145, .9015))
    vertices, faces = [], []
    radius = .0236
    layers = [.001, .12, .235, .29, .35, .40, .43, .455, .51, .66, .85, 1.09, 1.4, 1.7, 2.1, 2.5, 2.9, 3.14]
    count = 64
    for angle in layers:
        for n in range(count):
            phi = math.tau * n / count
            p = Vector((radius * math.sin(angle) * math.cos(phi), -.74 * radius * math.cos(angle), radius * math.sin(angle) * math.sin(phi)))
            vertices.append(center + p)
    for row in range(len(layers) - 1):
        for n in range(count):
            a, b = row * count + n, row * count + (n + 1) % count
            faces.append((a, b, b + count, a + count))
    faces += [tuple(reversed(range(count))), tuple(range(len(vertices) - count, len(vertices)))]
    eye = mesh_object('Eyeball_' + side, vertices, faces)
    colors = [('V4 pupil', '090A0B', .14), ('V4 inner iris', '49342B', .23), ('V4 amber iris', '826148', .26), ('V4 iris rim', '272423', .24), ('V4 sclera', 'D1CECA', .20)]
    for name, code, roughness in colors:
        mat = bpy.data.materials.get(name) or material(name, code, roughness)
        shader = mat.node_tree.nodes.get('Principled BSDF')
        shader.inputs['Coat Weight'].default_value = .38
        shader.inputs['Coat Roughness'].default_value = .12
        eye.data.materials.append(mat)
    region = [0, 0, 1, 2, 2, 3, 3] + [4] * 10
    for i, face in enumerate(eye.data.polygons):
        face.material_index = region[i // count] if i < len(region) * count else (0 if i == len(region) * count else 4)
    skin_head(eye, rig, 'Eye_' + side)
    return eye


def make_nose(rig):
    mat = material('V4 smooth black nose', '111518', .24)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32, location=(.0003, -.256, .837))
    nose = bpy.context.object
    nose.name = 'Nose'
    nose.scale = (.028, .0205, .018)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for v in nose.data.vertices:
        t = smooth(.819, .850, v.co.z)
        v.co.x = .0003 + (v.co.x - .0003) * (.76 + .24 * t)
    nose.data.materials.append(mat)
    for sign in (-1, 1):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=20, location=(.0003 + sign * .0143, -.273, .832))
        cutter = bpy.context.object
        cutter.scale = (.006, .006, .0044)
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        bpy.context.view_layer.objects.active = nose
        modifier = nose.modifiers.new('Nostril recess', 'BOOLEAN')
        modifier.operation = 'DIFFERENCE'
        modifier.object = cutter
        bpy.ops.object.modifier_apply(modifier=modifier.name)
        bpy.data.objects.remove(cutter, do_unlink=True)
    for face in nose.data.polygons:
        face.use_smooth = True
    skin_head(nose, rig)


def add_whiskers(rig):
    mat = material('V4 whiskers', 'A29C92', .59)
    vertices, faces = [], []
    for sign in (-1, 1):
        for n, (root_z, end_z, length) in enumerate(((.839, .858, .119), (.831, .831, .132), (.822, .805, .119), (.817, .782, .095))):
            start = len(vertices)
            for ring in range(17):
                t = ring / 16
                x = sign * (.039 + n * .0025 + length * t)
                y = -.236 + .055 * t + .040 * t * t + .0022 * n
                z = root_z * (1 - t) + end_z * t + .004 * math.sin(math.pi * t)
                radius = .00043 * (1 - t) + .00004
                for sector in range(6):
                    angle = math.tau * sector / 6
                    vertices.append((x, y + radius * math.cos(angle), z + radius * math.sin(angle)))
                if ring:
                    for sector in range(6):
                        a, b = start + (ring - 1) * 6 + sector, start + (ring - 1) * 6 + (sector + 1) % 6
                        faces.append((a, b, b + 6, a + 6))
    whiskers = mesh_object('Whiskers', vertices, faces)
    whiskers.data.materials.append(mat)
    skin_head(whiskers, rig)


def build():
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE))
    body, rig = bpy.data.objects['RaccoonBody'], bpy.data.objects['RaccoonRig']
    mask = json.loads(MASK_SOURCE.read_text(encoding='utf-8-sig'))
    protected = set().union(*mask['garments'].values())
    original_body = [v.co.copy() for v in body.data.vertices]
    for obj in bpy.context.scene.objects:
        obj.animation_data_clear()
        if obj.type == 'MESH' and obj.data.shape_keys:
            obj.data.shape_keys.animation_data_clear()
            for key in obj.data.shape_keys.key_blocks:
                key.value = 0.0
    body.shape_key_clear()
    for bone in rig.pose.bones:
        bone.rotation_mode = 'QUATERNION'
        bone.rotation_quaternion = Quaternion()
        bone.location = (0, 0, 0)
        bone.scale = (1, 1, 1)
    for label in ('Top', 'Headset', 'Vest', 'Goggles', 'CargoPants', 'Gloves'):
        rig[label] = 0
    for name in GEAR:
        obj = bpy.data.objects.get(name)
        if obj:
            obj.hide_viewport = obj.hide_render = True
            obj.hide_set(True)
    for modifier in list(body.modifiers):
        if modifier.type == 'MASK':
            body.modifiers.remove(modifier)
    for name in ('Eyeball_L', 'Eyeball_R', 'UpperLid_L', 'UpperLid_R', 'LowerLid_L', 'LowerLid_R', 'MouthInterior', 'Whiskers'):
        if name in bpy.data.objects:
            bpy.data.objects.remove(bpy.data.objects[name], do_unlink=True)
    patch = HeadPatch(body, protected)
    lip = material('V4 lip border', '454043', .70)
    cavity = material('V4 mouth cavity', '160E15', .95)
    cavity.node_tree.nodes.get('Principled BSDF').inputs['Specular IOR Level'].default_value = .1
    lip_index, cavity_index = len(body.data.materials), len(body.data.materials) + 1
    patch.smooth_head()
    patch.eye('L', 1)
    patch.eye('R', -1)
    patch.mouth(lip_index, cavity_index)
    mesh = patch.finish(lip, cavity)
    face_tones(body, patch)
    for side, sign in (('L', 1), ('R', -1)):
        make_eye(side, sign, rig)
    make_nose(rig)
    add_whiskers(rig)
    bpy.context.view_layer.update()
    error = max((mesh.vertices[i].co - Vector(mask['coordinates'][str(i)])).length for i in protected)
    prefix_error = max((mesh.vertices[i].co - original_body[i]).length for i in range(8581) if original_body[i].z < .775)
    if error > .000004 or prefix_error > .000001:
        raise RuntimeError(f'Wardrobe or body prefix changed: {error}, {prefix_error}')
    if len(rig.data.bones) != 25:
        raise RuntimeError('The shared rig changed.')
    report = {'source': str(SOURCE), 'body_vertices': len(mesh.vertices), 'original_body_indices': 8581,
              'protected_points': len(protected), 'wardrobe_error_m': error, 'body_prefix_error_m': prefix_error,
              'bones': len(rig.data.bones), 'removed_source_faces': len(patch.removed),
              'shared_eye_rims': {side: patch.rim['eye_' + side] for side in ('L', 'R')},
              'shared_mouth_rim': patch.rim['mouth'],
              'control_contract': 'Eye_L/Eye_R local Y gaze; body Blink_L/Blink_R; body JawOpen; body MouthSmile. All values zero at rest.'}
    body['V4 source'] = str(SOURCE)
    body['V4 original vertex prefix'] = 8581
    body['V4 mouth rim'] = patch.rim['mouth']
    body['V4 eye rim L'] = patch.rim['eye_L']
    body['V4 eye rim R'] = patch.rim['eye_R']
    body['V4 stage'] = 'Bare head study. Rough local tint. No final paint or gear changes.'
    for obj in bpy.context.scene.objects:
        if obj.type == 'MESH' and obj.data.shape_keys:
            for key in list(obj.data.shape_keys.key_blocks)[1:]:
                key.value = 0.0
    bpy.ops.object.select_all(action='DESELECT')
    body.select_set(True)
    bpy.context.view_layer.objects.active = body
    bpy.context.scene.render.fps = 30
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(BUILD / 'Raccoon - Head Study.blend'))
    (BUILD / 'head-build-report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print('V4 HEAD STUDY SAVED', json.dumps({k: v for k, v in report.items() if not k.startswith('shared_')}), flush=True)
    if '--face-proof' in sys.argv:
        body['V4 stage'] = 'Rough face proof. Independent gaze, blink, jaw, and smile. Stored neutral.'
        bpy.ops.wm.save_as_mainfile(filepath=str(BUILD / 'Raccoon - Face Proof.blend'))


if __name__ == '__main__':
    build()
