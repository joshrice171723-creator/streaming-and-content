"""Versioned Max-derived headgear, refinement 2. Importing this module creates no assets.

The approved face is supplied by the caller. No template file is opened.
Keep all three slots separate. Preserve per-component vertex groups.
"""
RECIPE_SHA256 = 'f2169d0bab9cd643e2767811c2908634574736d790348adcf0b6548aa1f64b86'


def build_headgear(face_body, fit_margin=.0015):
    import bpy
    import bmesh
    import json
    import math
    import hashlib
    from pathlib import Path
    from mathutils import Vector, Matrix
    
    TAU=math.tau
    
    def material(name, color, rough=.55, metal=0):
        srgb=[int(color[i:i+2],16)/255 for i in (0,2,4)]
        rgb=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in srgb]
        mat=bpy.data.materials.new(name)
        mat.use_nodes=True
        mat.diffuse_color=(*rgb,1)
        bs=mat.node_tree.nodes['Principled BSDF']
        bs.inputs['Base Color'].default_value=(*rgb,1)
        bs.inputs['Roughness'].default_value=rough
        bs.inputs['Metallic'].default_value=metal
        return mat
    
    graphite=material('Satin charcoal polymer','252C27',.62,.03)
    olive=material('Satin olive mounts','3F4938',.64,.03)
    cloth=material('Dark woven goggle strap','1D2420',.9)
    cushion=material('Matte black cushion','111715',.95)
    teal=material('Muted teal outer panel','32695E',.60,.03)
    burgundy=material('Alternate burgundy outer panel','542831',.60,.03)
    glass=material('Deep green recessed optics','FFFFFF',.28,0)
    bs=glass.node_tree.nodes['Principled BSDF']
    bs.inputs['Coat Weight'].default_value=.015
    bs.inputs['Coat Roughness'].default_value=.20
    bs.inputs['Specular IOR Level'].default_value=.035
    attribute=glass.node_tree.nodes.new('ShaderNodeVertexColor')
    attribute.layer_name='OpticGradient'
    glass.node_tree.links.new(attribute.outputs['Color'],bs.inputs['Base Color'])
    highlight=material('Small green optical highlight','A8DEA4',.3)
    highlight.node_tree.nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value=0
    lime=material('Small lime cup emblem','88BD43',.62)
    for mat in (graphite,olive,teal,burgundy):
        mat.node_tree.nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value=.22
    groups={'Goggles':[],'Headset_Teal':[],'Headset_B':[]}
    components={}
    
    def register(obj, group, mat):
        obj.data.materials.append(mat)
        groups[group].append(obj)
        label=obj.name
        obj.vertex_groups.new(name=label).add(list(range(len(obj.data.vertices))),1,'REPLACE')
        components[label]={'group':group,'material':mat.name}
        return obj
    
    def mesh(name, vertices, faces, group, mat, smooth=True, closed=True):
        data=bpy.data.meshes.new(name)
        data.from_pydata(vertices,[],faces)
        data.update()
        if closed:
            bm=bmesh.new();bm.from_mesh(data)
            bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
            bm.to_mesh(data);bm.free();data.update()
        obj=bpy.data.objects.new(name,data)
        bpy.context.scene.collection.objects.link(obj)
        for face in data.polygons:face.use_smooth=smooth
        return register(obj,group,mat)
    
    def box(name, center, dimensions, bevel, group, mat, rotation=None):
        bpy.ops.mesh.primitive_cube_add(size=1,location=center)
        obj=bpy.context.object
        obj.name=name
        obj.dimensions=dimensions
        if rotation is not None:obj.rotation_euler=rotation
        bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
        mod=obj.modifiers.new('Rounded manufactured edges','BEVEL')
        mod.width=bevel
        mod.segments=2
        bpy.ops.object.modifier_apply(modifier=mod.name)
        for p in obj.data.polygons:p.use_smooth=True
        normal=obj.modifiers.new('Stable broad surface normals','WEIGHTED_NORMAL')
        normal.keep_sharp=True
        bpy.ops.object.modifier_apply(modifier=normal.name)
        return register(obj,group,mat)
    
    def ellipsoid(name, center, radii, group, mat):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24,ring_count=12,location=center)
        obj=bpy.context.object
        obj.name=name
        obj.scale=radii
        bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
        return register(obj,group,mat)
    
    def tube(name, points, radius, group, mat):
        data=bpy.data.curves.new(name,'CURVE')
        data.dimensions='3D'
        data.resolution_u=8
        data.bevel_depth=radius
        data.bevel_resolution=2
        data.use_fill_caps=True
        spline=data.splines.new('BEZIER')
        spline.bezier_points.add(len(points)-1)
        for p,co in zip(spline.bezier_points,points):
            p.co=co
            p.handle_left_type='AUTO'
            p.handle_right_type='AUTO'
        obj=bpy.data.objects.new(name,data)
        bpy.context.scene.collection.objects.link(obj)
        bpy.context.view_layer.objects.active=obj
        obj.select_set(True)
        bpy.ops.object.convert(target='MESH')
        obj=bpy.context.object
        obj.select_set(False)
        return register(obj,group,mat)
    
    def optic_ring(name, x,z,y, outer,inner,depth,group,mat):
        vertices=[]
        for yy,r in ((y-depth/2,outer),(y+depth/2,outer),(y-depth/2,inner),(y+depth/2,inner)):
            for k in range(64):
                a=k*TAU/64
                vertices.append((x+r*math.cos(a),yy,z+r*math.sin(a)))
        faces=[]
        for k in range(64):
            n=(k+1)%64
            faces.extend([(k,n,64+n,64+k),(128+n,128+k,192+k,192+n),(n,k,128+k,128+n),(64+k,64+n,192+n,192+k)])
        return mesh(name,vertices,faces,group,mat)
    
    def lens_disc(x,z,index):
        vertices=[(x,-.205,z)]
        radius=.0225
        for ring in range(1,9):
            r=radius*ring/8
            yy=-.208+.003*math.sqrt(max(0,1-(r/radius)**2))
            for k in range(64):
                a=k*TAU/64
                vertices.append((x+r*math.cos(a),yy,z+r*math.sin(a)))
        faces=[]
        for k in range(64):faces.append((0,1+(k+1)%64,1+k))
        for ring in range(7):
            first=1+64*ring
            for k in range(64):
                n=(k+1)%64
                faces.append((first+k,first+n,first+64+n,first+64+k))
        obj=mesh('Recessed optic '+str(index),vertices,[tuple(reversed(face)) for face in faces],'Goggles',glass,closed=False)
        colors=obj.data.color_attributes.new(name='OpticGradient',type='FLOAT_COLOR',domain='CORNER')
        for polygon in obj.data.polygons:
            for loop_index in polygon.loop_indices:
                co=obj.data.vertices[obj.data.loops[loop_index].vertex_index].co
                r=math.hypot(co.x-x,co.z-z)/radius
                core=max(0,1-r*r)**.65
                glow=.8+.2*((co.z-z)/radius)
                colors.data[loop_index].color=(.0015+.004*(1-core)*glow,.004+.026*(1-.65*core)*glow,.002+.012*(1-.65*core)*glow,1)
        ellipsoid('Small optic glint '+str(index),(x-.006,-.2063,z+.010),(.0016,.00035,.0012),'Goggles',highlight)
    
    def focus_shell(x,z,index):
        # A turned profile makes clean circular lips and three regular grooves.
        profile=[(-.165,.030),(-.197,.030),(-.199,.032),(-.202,.032),
                 (-.203,.0308),(-.2045,.0308),(-.2055,.032),(-.208,.032),
                 (-.209,.0308),(-.2105,.0308),(-.2115,.032),(-.216,.032),
                 (-.218,.0305),(-.218,.026),(-.215,.025),(-.165,.025)]
        vertices=[]
        for yy,r in profile:
            for k in range(64):
                a=k*TAU/64
                vertices.append((x+r*math.cos(a),yy,z+r*math.sin(a)))
        faces=[]
        for row in range(len(profile)):
            next_row=(row+1)%len(profile)
            for k in range(64):
                n=(k+1)%64
                faces.append((row*64+k,row*64+n,next_row*64+n,next_row*64+k))
        obj=mesh('Grooved focus barrel '+str(index),vertices,faces,'Goggles',graphite)
        obj.data.materials.append(olive)
        for p in obj.data.polygons:
            if p.index//64 in (2,5,8,11):p.material_index=1
        for k in range(16):
            a=k*TAU/16
            rr=.0318
            # Small slots stop behind the front lip instead of swelling its edge.
            box('Focus grip '+str(index),(x+rr*math.cos(a),-.207,z+rr*math.sin(a)),(.0014,.011,.0014),.00035,'Goggles',graphite,rotation=(0,-a,0))
    
    for side in (-1,1):
        first=len(groups['Goggles'])
        center_x=.076*side
        # Leave the centre gap open. Each pair has its own back plate and rail.
        box('Independent paired optical frame '+str(side),(center_x,-.160,1.004),(.138,.018,.069),.018,'Goggles',graphite)
        box('Paired olive mounting rail '+str(side),(center_x,-.153,1.043),(.132,.014,.009),.004,'Goggles',olive)
        for local_x in (-.0345,.0345):
            x=center_x+local_x
            index=len([o for o in groups['Goggles'] if o.name.startswith('Recessed optic')])+1
            focus_shell(x,1.003,index)
            optic_ring('Black optical recess '+str(index),x,1.003,-.212,.0255,.0225,.010,'Goggles',cushion)
            lens_disc(x,1.003,index)
        pivot=Vector((center_x,-.16,1.004))
        rotation=Matrix.Rotation(side*.10,4,'Z')
        for obj in groups['Goggles'][first:]:
            transform=Matrix.Translation(pivot)@rotation@Matrix.Translation(-pivot)
            obj.matrix_world=transform@obj.matrix_world
            bpy.context.view_layer.update()
            bpy.context.view_layer.objects.active=obj
            obj.select_set(True)
            bpy.ops.object.transform_apply(location=True,rotation=True,scale=True)
            obj.select_set(False)
    optic_ring('Visible central hinge',0,1.018,-.175,.009,.004,.010,'Goggles',olive)
    box('Small central mount',(0,-.141,1.054),(.026,.014,.016),.003,'Goggles',olive)
    box('Central mount inset',(0,-.150,1.054),(.015,.003,.009),.002,'Goggles',graphite)
    
    strap_vertices=[]
    strap_faces=[]
    start=.73
    for i in range(97):
        a=start+(TAU-2*start)*i/96
        center=Vector((.174*math.sin(a),-.012-.151*math.cos(a),1.004-.044*(1-math.cos(a))/2))
        radial=Vector((math.sin(a),-math.cos(a),0))
        for thickness,height in ((-.0018,-.010),(.0018,-.010),(.0018,.010),(-.0018,.010)):
            strap_vertices.append(center+radial*thickness+Vector((0,0,height)))
        if i:
            for q in range(4):strap_faces.append((4*(i-1)+q,4*(i-1)+(q+1)%4,4*i+(q+1)%4,4*i+q))
    strap_faces.extend([(3,2,1,0),(384,385,386,387)])
    mesh('Snug angled temple strap',strap_vertices,strap_faces,'Goggles',cloth)
    for side in (-1,1):
        a=1.02*side
        center=Vector((.174*math.sin(a),-.012-.151*math.cos(a),1.004-.044*(1-math.cos(a))/2))
        tangent=Vector((math.cos(a),math.sin(a),0))
        radial=Vector((math.sin(a),-math.cos(a),0))
        center+=radial*.002
        rotation=(0,0,a)
        for delta,dimensions in ((Vector((0,0,.0115)),(.023,.003,.003)),(Vector((0,0,-.0115)),(.023,.003,.003)),(tangent*.010,(.003,.003,.023)),(-tangent*.010,(.003,.003,.023))):
            box('Close narrow temple buckle',center+delta,dimensions,.0015,'Goggles',olive,rotation)
    
    def oval_cup(name,side,x,y,z,ry,rz,depth,group,mat):
        vertices=[]
        levels=[(-depth/2,.82),(-depth*.38,1),(depth*.25,1),(depth/2,.88)]
        for xx,scale in levels:
            for k in range(64):
                a=k*TAU/64
                vertices.append((side*(x+xx),y+ry*scale*math.cos(a),z+rz*scale*math.sin(a)))
        faces=[]
        for row in range(3):
            for k in range(64):
                n=(k+1)%64
                face=(row*64+k,row*64+n,(row+1)*64+n,(row+1)*64+k)
                faces.append(face if side>0 else tuple(reversed(face)))
        faces.extend([tuple(reversed(range(64))),tuple(range(192,256))] if side>0 else [tuple(range(64)),tuple(reversed(range(192,256)))])
        return mesh(name,vertices,faces,group,mat)
    
    def cushion_ring(side,group):
        vertices=[]
        faces=[]
        for k in range(64):
            a=k*TAU/64
            for q in range(12):
                b=q*TAU/12
                vertices.append((side*(.189+.010*math.cos(b)),.057+(.037+.008*math.sin(b))*math.cos(a),.910+(.065+.008*math.sin(b))*math.sin(a)))
        for k in range(64):
            for q in range(12):
                face=(k*12+q,k*12+(q+1)%12,((k+1)%64)*12+(q+1)%12,((k+1)%64)*12+q)
                faces.append(face if side>0 else tuple(reversed(face)))
        mesh('Readable oval cushion',vertices,faces,group,cushion)
    
    def arch_band(name,group,inset,mat):
        vertices=[]
        faces=[]
        for k in range(65):
            a=.28+(math.pi-.56)*k/64
            normal=Vector((math.cos(a)/.211,0,math.sin(a)/.213)).normalized()
            center=Vector((.211*math.cos(a),.070,.916+.213*math.sin(a)))-normal*inset
            for q in range(16):
                b=q*TAU/16
                vertices.append(center+normal*(.0058*math.cos(b))+Vector((0,.014*math.sin(b),0)))
            if k:
                for q in range(16):faces.append(((k-1)*16+q,(k-1)*16+(q+1)%16,k*16+(q+1)%16,k*16+q))
        faces.extend([tuple(reversed(range(16))),tuple(range(64*16,65*16))])
        return mesh(name,vertices,faces,group,mat)
    

    from mathutils.bvhtree import BVHTree
    _fit_tree=BVHTree.FromPolygons([v.co for v in face_body.data.vertices],[tuple(p.vertices) for p in face_body.data.polygons])
    def head_radius(y,z,side):
        origin=Vector((0,y,z));direction=Vector((side,0,0))
        travel=0.;radius=0.
        for _ in range(48):
            hit,normal,_,_=_fit_tree.ray_cast(origin+direction*travel,direction,.30-travel)
            if hit is None:break
            distance=(hit-origin).dot(direction)
            if normal.dot(direction)>.05:radius=max(radius,distance)
            travel=distance+.00001
            if travel>=.30:break
        return radius
    def microphone_layout(side):
        cap_y,cap_z=-.163,.811
        radius=max(head_radius(y,z,side) for y in (cap_y-.0145,cap_y,cap_y+.0145) for z in (cap_z-.010,cap_z,cap_z+.010))
        cap_x=max(.100,radius+.010)
        cup_delta=head_radius(.057,.910,side)+.003-.179
        points=[(side*(.212+cup_delta),.022,.869),
                (side*max(.175,head_radius(-.044,.833,side)+.008),-.044,.833),
                (side*max(.167,head_radius(-.105,.815,side)+.008),-.105,.815),
                (side*max(cap_x+.012,head_radius(-.142,.812,side)+.008),-.142,.812),
                (side*(cap_x+.004),cap_y+.009,cap_z)]
        return points,(side*cap_x,cap_y,cap_z)

    for group,accent,mic_side in [('Headset_Teal',teal,-1),('Headset_B',burgundy,1)]:
        for side in (-1,1):
            cushion_ring(side,group)
            oval_cup('Slim tall charcoal cup',side,.213,.057,.910,.044,.075,.026,group,graphite)
            oval_cup('Clean outer panel seam',side,.227,.057,.910,.038,.069,.003,group,olive)
            oval_cup('Restrained colored panel',side,.230,.057,.910,.035,.064,.004,group,accent)
            box('Clean upper yoke',(side*.209,.063,.977),(.014,.021,.026),.004,group,graphite)
            if group=='Headset_B':
                for i in range(7):
                    tube('Open-back vent line',[(side*.233,.032+i*.008,.875),(side*.233,.032+i*.008,.945)],.0012,group,cushion)
            else:
                for stroke in (-1,0,1):
                    yy=.056+stroke*.006
                    tube('Small lime claw stroke',[(side*.233,yy-.001,.925),(side*.233,yy+.001,.915),(side*.233,yy-.001,.900)],.001,group,lime)
        arch_band('Smooth rounded outer arch',group,0,graphite)
        arch_band('Distinct arch underside padding',group,.0095,cushion)
        boom,cap_center=microphone_layout(mic_side)
        tube('Curved cheek boom',boom,.003,group,graphite)
        box('Short flat matte microphone capsule',cap_center,(.029,.014,.020),.006,group,cushion,rotation=(0,0,math.pi/2))
    
    # Use a disposable cutter made from the supplied approved face.
    cutter=face_body.copy()
    cutter.data=face_body.data.copy()
    cutter.name='STAGE5_DISPOSABLE_FIT_CUTTER'
    bpy.context.scene.collection.objects.link(cutter)
    cutter.modifiers.clear()
    for group in list(cutter.vertex_groups):cutter.vertex_groups.remove(group)
    cutter.data.materials.clear()
    cutter.data.materials.append(graphite)
    for face in cutter.data.polygons:face.material_index=0
    for vertex in cutter.data.vertices:vertex.co+=vertex.normal*fit_margin
    from mathutils.bvhtree import BVHTree
    def overlap(a,b):
        def tree(o):return BVHTree.FromPolygons([o.matrix_world@v.co for v in o.data.vertices],[tuple(p.vertices) for p in o.data.polygons])
        return bool(tree(a).overlap(tree(b)))
    trimmed=[]
    for obj in groups['Goggles']:
        if not obj.name.startswith(('Independent paired optical frame','Grooved focus barrel')):continue
        if not overlap(obj,cutter):continue
        bpy.context.view_layer.objects.active=obj
        mod=obj.modifiers.new('Hidden forehead clearance','BOOLEAN');mod.operation='DIFFERENCE';mod.solver='EXACT';mod.object=cutter
        bpy.ops.object.modifier_apply(modifier=mod.name)
        trimmed.append(obj.name)
    cutter_mesh=cutter.data
    bpy.data.objects.remove(cutter,do_unlink=True)
    if cutter_mesh.users==0:bpy.data.meshes.remove(cutter_mesh)
    print('HIDDEN_HARDWARE_TRIMMED',trimmed)
    gear={}
    for group,objects in groups.items():
        bpy.ops.object.select_all(action='DESELECT')
        for obj in objects:obj.select_set(True)
        bpy.context.view_layer.objects.active=objects[0]
        bpy.ops.object.join()
        obj=bpy.context.object
        obj.name=group
        gear[group]=obj
        bpy.ops.object.transform_apply(location=True,rotation=True,scale=True)
        assert obj.matrix_world==Matrix.Identity(4)
        obj.data.update()
        for face in obj.data.polygons:face.use_smooth=True
        if group=='Headset_B':obj.hide_render=True;obj.hide_set(True)
    return {'objects':gear,'components':components,'trimmed_components':trimmed,
            'recipe_source_sha256':RECIPE_SHA256,'fit_margin_m':fit_margin,
            'quality':{'barrel_segments':64,'curve_resolution':8,'curve_bevel_resolution':2,
                       'focus_grips_per_barrel':16,'box_bevel_segments':2}}
    


