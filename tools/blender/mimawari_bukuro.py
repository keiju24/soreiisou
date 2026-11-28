import bpy, math
from mathutils import Vector
from math import sin, cos, pi

# FIX v3 - explicit material node creation.
# Blender 4.x. Run in the Scripting workspace.
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)

def mat(name, color, rough=.5):
    m = bpy.data.materials.new(name)
    rgba = tuple(color) + (1.0,)
    m.diffuse_color = rgba
    m.use_nodes = True
    tree = m.node_tree
    if tree is not None:
        tree.nodes.clear()
        shader = tree.nodes.new(type='ShaderNodeBsdfPrincipled')
        output = tree.nodes.new(type='ShaderNodeOutputMaterial')
        shader.inputs['Base Color'].default_value = rgba
        shader.inputs['Roughness'].default_value = rough
        tree.links.new(shader.outputs['BSDF'], output.inputs['Surface'])
    return m
white=mat('Bag ivory',(.88,.89,.85),.38)
fold=mat('Fold shadow',(.67,.70,.66))
rim=mat('Eye rim',(.19,.12,.25))
yellow=mat('Eye yellow',(1,.82,.16))
green=mat('Iris',(.08,.65,.40),.3)
black=mat('Pupil',(.015,.025,.025))
shine=mat('Highlight',(1,1,1),.2)
root=bpy.data.objects.new('Mimawari_Bukuro',None); bpy.context.collection.objects.link(root)

def finish(o,name,m,parent=root):
    o.name=name; o.data.materials.append(m); o.parent=parent
    if o.type=='MESH':
        for p in o.data.polygons:p.use_smooth=True
    return o

def ball(name,loc,scale,m,parent=root):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32,ring_count=20,location=loc)
    o=bpy.context.object; o.scale=scale; return finish(o,name,m,parent)

def tube(name,pts,r,m,parent=root):
    c=bpy.data.curves.new(name,'CURVE'); c.dimensions='3D'; c.resolution_u=16; c.bevel_depth=r; c.bevel_resolution=3
    s=c.splines.new('BEZIER'); s.bezier_points.add(len(pts)-1)
    for b,p in zip(s.bezier_points,pts): b.co=p; b.handle_left_type='AUTO'; b.handle_right_type='AUTO'
    o=bpy.data.objects.new(name,c); bpy.context.collection.objects.link(o); return finish(o,name,m,parent)

# Front faces negative Y. Broad flat-bottomed bag, gathered at the neck.
profile=[(.25,.08),(.30,.72),(.43,.96),(.68,1.04),(.95,.99),(1.22,.82),(1.48,.60),(1.72,.36),(1.89,.13),(1.96,.09)]
N=96; verts=[]; faces=[]
for j,(z,r) in enumerate(profile):
    for i in range(N):
        a=2*pi*i/N
        wrinkle=(.055*sin(11*a+z*2)+.025*sin(19*a-z*4)+.035*cos(5*a+z))*sin(pi*j/(len(profile)-1))
        rr=r*(1+wrinkle)
        verts.append((rr*cos(a),rr*.72*sin(a),z+.025*sin(5*a)*sin(pi*j/(len(profile)-1))))
for j in range(len(profile)-1):
    for i in range(N):
        k=j*N+i; n=j*N+(i+1)%N; faces.append((k,n,n+N,k+N))
faces.extend([tuple(reversed(range(N))),tuple(range((len(profile)-1)*N,len(profile)*N))])
mesh=bpy.data.meshes.new('Bag surface'); mesh.from_pydata(verts,[],faces); mesh.update()
body=bpy.data.objects.new('Bag body',mesh); bpy.context.collection.objects.link(body); finish(body,'Bag body',white)
sub=body.modifiers.new('Soft folds','SUBSURF'); sub.levels=2; sub.render_levels=2
ball('Knot',(0,0,1.96),(.19,.16,.14),white)
handle=bpy.data.objects.new('Handle pivot',None); bpy.context.collection.objects.link(handle); handle.parent=root; handle.location=(0,0,1.96)
# Flattened ribbon loop, with an actual opening.
pts=[(0,0,0),(-.24,.02,.32),(-.32,.05,.73),(-.17,.07,.98),(.08,.06,.94),(.23,.03,.62),(.17,0,.26),(0,0,0)]
v=[]; f=[]
for i,p in enumerate(pts):
    for side in [-1,1]:v.append((p[0]+side*.075,p[1]+side*.025,p[2]))
for i in range(len(pts)-1): f.append((2*i,2*i+1,2*i+3,2*i+2))
me=bpy.data.meshes.new('Ribbon'); me.from_pydata(v,[],f); me.update(); o=bpy.data.objects.new('Bag handle',me); bpy.context.collection.objects.link(o); finish(o,'Bag handle',white,handle)
s=o.modifiers.new('Smooth ribbon','SUBSURF'); s.levels=2; s.render_levels=2
s=o.modifiers.new('Plastic thickness','SOLIDIFY'); s.thickness=.025
# Layered eye, facing forward.
ball('Dark eyelid',(0,-.64,1.06),(.70,.22,.61),rim)
ball('Yellow sclera',(0,-.78,1.07),(.62,.19,.53),yellow)
ball('Green iris',(0,-.94,1.08),(.33,.105,.40),green)
ball('Vertical pupil',(0,-1.035,1.08),(.085,.035,.29),black)
ball('Eye glint',(-.10,-1.04,1.27),(.065,.025,.075),shine)
# Thin ghost arms, animated around shoulder pivots.
arms=[]
for side in [-1,1]:
    p=bpy.data.objects.new('Arm pivot '+str(side),None); bpy.context.collection.objects.link(p); p.parent=root; p.location=(side*.88,0,1.03); arms.append(p)
    tube('Arm '+str(side),[(0,0,0),(side*.13,0,-.17),(side*.20,-.03,-.39),(side*.16,-.08,-.58)],.065,white,p)
    for k in range(3):tube('Finger',[(side*.16,-.08,-.55),(side*(.10+k*.06),-.10,-.70)],.025,white,p)
# Seam on the underside.
tube('Bottom seam',[(-.66,-.28,.33),(-.35,-.51,.30),(0,-.56,.30),(.35,-.51,.30),(.66,-.28,.33)],.018,fold)
# Idle loop, 48 frames at 24 fps.
scene=bpy.context.scene; scene.render.fps=24; scene.frame_start=1; scene.frame_end=48
for frame in [1,13,25,37,49]:
    a=2*pi*(frame-1)/48
    root.location.z=.20+.12*sin(a); root.keyframe_insert(data_path='location',frame=frame)
    handle.rotation_euler.y=.12*sin(a+.5); handle.keyframe_insert(data_path='rotation_euler',frame=frame)
    for i,p in enumerate(arms):
        p.rotation_euler.y=.14*sin(a+i*pi); p.keyframe_insert(data_path='rotation_euler',frame=frame)
scene.frame_set(1)
# Convert curves for game export; retain separate parts and hierarchy.
for o in list(bpy.context.scene.objects):
    if o.type=='CURVE':
        bpy.ops.object.select_all(action='DESELECT'); o.select_set(True); bpy.context.view_layer.objects.active=o; bpy.ops.object.convert(target='MESH')
bpy.ops.object.select_all(action='DESELECT'); root.select_set(True); bpy.context.view_layer.objects.active=root
print('Mimawari Bukuro created. Front: -Y. Idle: frames 1-48.')
