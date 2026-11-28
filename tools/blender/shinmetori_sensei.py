import bpy, math
from mathutils import Vector
from math import sin, cos, pi
# Blender 4.x. Creates a separate collection; does not delete existing objects.
C=bpy.data.collections.new('Shinmetori Sensei'); bpy.context.scene.collection.children.link(C)
def move(o):
    for c in list(o.users_collection): c.objects.unlink(o)
    C.objects.link(o); return o
root=bpy.data.objects.new('Boss_Root',None); C.objects.link(root)
def mat(n,c,rough=.65):
    m=bpy.data.materials.new(n); m.diffuse_color=(*c,1); m.use_nodes=True
    t=m.node_tree; t.nodes.clear(); p=t.nodes.new('ShaderNodeBsdfPrincipled'); q=t.nodes.new('ShaderNodeOutputMaterial'); t.links.new(p.outputs['BSDF'],q.inputs['Surface']); p.inputs['Base Color'].default_value=(*c,1); p.inputs['Roughness'].default_value=rough; return m
skin=mat('Skin',(.88,.56,.32),.48); white=mat('Jacket',(.88,.81,.85)); shade=mat('Collar',(.98,.92,.94)); dark=mat('Trim',(.055,.035,.075)); cap=mat('Cap',(.085,.035,.15)); hair=mat('Hair',(.035,.025,.04)); purple=mat('Spirit',(.35,.09,.65)); glow=mat('Flame',(.65,.22,.88)); eye=mat('Eye',(.95,.9,.82)); iris=mat('Iris',(.19,.12,.09)); black=mat('Pupil',(.025,.018,.025))
def finish(o,n,m):
    move(o); o.name=n; o.parent=root; o.data.materials.append(m)
    if o.type=='MESH':
        for p in o.data.polygons:p.use_smooth=True
    return o
def ball(n,loc,scale,m,rot=(0,0,0)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=40,ring_count=24,location=loc); o=bpy.context.object; o.scale=scale; o.rotation_euler=rot; return finish(o,n,m)
def line(n,pts,r,m,closed=False):
    d=bpy.data.curves.new(n,'CURVE'); d.dimensions='3D'; d.resolution_u=20; d.bevel_depth=r; d.bevel_resolution=4
    s=d.splines.new('BEZIER'); s.bezier_points.add(len(pts)-1)
    for b,p in zip(s.bezier_points,pts):b.co=p; b.handle_left_type='AUTO'; b.handle_right_type='AUTO'
    s.use_cyclic_u=closed; o=bpy.data.objects.new(n,d); C.objects.link(o); o.parent=root; d.materials.append(m); return o
def tube(n,points,radii,m):
    # Swept circular mesh with tapered ends.
    vs=[]; fs=[]; N=32
    for i,(p,r) in enumerate(zip(points,radii)):
        p=Vector(p); t=Vector(points[min(i+1,len(points)-1)])-Vector(points[max(i-1,0)]); t.normalize(); a=t.cross(Vector((0,1,0))).normalized(); b=t.cross(a).normalized()
        for j in range(N):vs.append(tuple(p+r*(a*cos(2*pi*j/N)+b*sin(2*pi*j/N))))
    for i in range(len(points)-1):
        for j in range(N):k=i*N+j; l=i*N+(j+1)%N; fs.append((k,l,l+N,k+N))
    fs.extend([tuple(reversed(range(N))),tuple(range((len(points)-1)*N,len(points)*N))]); d=bpy.data.meshes.new(n); d.from_pydata(vs,[],fs); d.update(); o=bpy.data.objects.new(n,d); C.objects.link(o); o.parent=root; d.materials.append(m)
    for p in d.polygons:p.use_smooth=True
    sub=o.modifiers.new('Smooth','SUBSURF'); sub.levels=2; return o
# Sculpted continuous surfaces with subtle symmetric fabric folds.
def sculpt(n,loc,scale,m,kind):
    o=ball(n,loc,scale,m)
    for v in o.data.vertices:
        x,y,z=v.co
        if kind=='cloth':
            a=math.atan2(y,x)
            fold=.025*sin(18*z+3*cos(2*a))+.013*sin(31*z-5*cos(2*a))
            weight=(1-z*z)*(.45+.55*abs(x))
            v.co.x*=1+fold*weight; v.co.y*=1+fold*weight
        elif kind=='face':
            v.co.x*=1+.13*math.exp(-((z+.30)/.38)**2)
            v.co.y*=1+.08*math.exp(-((z+.28)/.42)**2)
    return o
# Front is negative Y, vertical Z.
sculpt('Jacket body',(0,0,2.35),(1.48,1.04,1.28),white,'cloth')
ball('Lower spirit',(0,.04,1.3),(1.02,.73,.48),purple)
tube('Spirit tail',[(0,.05,1.35),(0,.1,1.05),(.32,.12,.77),(.45,.1,.5),(.1,.04,.28),(-.22,0,.16),(-.3,0,.05)],[.72,.58,.43,.27,.15,.07,.008],purple)
sculpt('Head',(0,-.04,3.82),(.98,.72,.83),skin,'face')
ball('Hair back',(0,.18,4.13),(1.0,.72,.61),hair)
for s in (-1,1):
    ball('Ear',(s*.96,-.02,3.84),(.22,.19,.32),skin)
    ball('Ear inner',(s*1.02,-.16,3.84),(.10,.055,.18),mat('Ear tone',(.55,.25,.12)))
    ball('Eye',(s*.34,-.665,3.99),(.27,.12,.16),eye)
    ball('Iris',(s*.34,-.77,3.99),(.105,.04,.115),iris)
    ball('Pupil',(s*.34,-.80,3.99),(.055,.023,.08),black)
    ball('Eye shine',(s*.34-.025,-.82,4.035),(.023,.012,.025),eye)
    line('Eyebrow',[(s*.12,-.68,4.19),(s*.34,-.72,4.25),(s*.58,-.64,4.21)],.045,hair)
    x=s*.34; line('Glasses frame',[(x-.29,-.79,3.84),(x-.29,-.79,4.14),(x+.29,-.79,4.14),(x+.29,-.79,3.84)],.025,dark,True)
    line('Glasses arm',[(s*.63,-.79,4.06),(s*.9,-.4,4.07),(s*1.0,-.02,4.03)],.025,dark)
    ball('Raised collar',(s*.57,-.18,3.28),(.48,.72,.28),shade,(0,s*.42,0))
    tube('Crossed sleeve',[(s*1.02,-.12,3.10),(s*1.28,-.48,2.96),(s*1.12,-.84,2.73),(s*.77,-1.04,2.69),(s*.39,-1.12,2.79)],[.34,.40,.39,.33,.26],white)
    ball('Hand',(s*.23,-1.02,2.65),(.36,.19,.18),skin,(0,s*.22,0))
    line('Shoulder trim',[(s*.40,-.58,3.30),(s*.85,-.53,3.35),(s*1.25,-.35,3.13)],.035,dark)
    line('Pocket seam',[(s*.32,-.85,1.75),(s*.75,-.79,2.13),(s*1.02,-.62,1.79)],.018,dark)
    for j in range(3):ball('Collar button',(s*(.22+j*.14),-.79,3.32-j*.10),(.065,.035,.065),dark)
line('Glasses bridge',[(-.08,-.82,4.02),(0,-.85,4.06),(.08,-.82,4.02)],.025,dark)
ball('Nose',(0,-.77,3.83),(.19,.17,.13),skin)
line('Smile',[(-.32,-.71,3.57),(0,-.78,3.54),(.32,-.71,3.57)],.025,dark)
ball('Cap crown',(0,.03,4.39),(1.02,.76,.54),cap)
ball('Cap visor',(0,-.64,4.32),(.88,.56,.085),cap,(.10,0,0))
for x,z in [(-.18,4.54),(0,4.65),(.18,4.54)]:
    line('Cap emblem',[(x+.085*cos(i*pi/4),-.69,z+.085*sin(i*pi/4)) for i in range(8)],.022,white,True)
for z in (1.65,1.98,2.30):ball('Jacket button',(0,-1.045,z),(.075,.045,.075),dark)
line('Jacket seam',[(0,-.81,1.38),(0,-1.01,1.95),(0,-1.06,2.45)],.018,dark)
# Fine garment details and upper eyelid contours.
for side in (-1,1):
    line('Upper eyelid',[(side*.12,-.75,4.03),(side*.34,-.79,4.13),(side*.56,-.73,4.04)],.022,hair)
    line('Jacket hem',[(side*.08,-.72,1.46),(side*.56,-.79,1.44),(side*1.02,-.58,1.53),(side*1.19,-.27,1.66)],.024,shade)
    line('Cap panel seam',[(side*.55,-.49,4.67),(side*.55,-.12,4.88),(side*.38,.38,4.82)],.009,cap)
# Mirrored independent spirit flames.
flames=[]
for s in (-1,1):
    for k,(x,z) in enumerate([(1.75,3.45),(1.94,2.15),(1.45,1.05)]):
        pts=[(s*(x-.13),.05,z-.36),(s*(x+.12),.05,z-.18),(s*(x+.17),.05,z+.13),(s*(x-.04),.05,z+.42),(s*(x+.12),.05,z+.68)]
        o=tube('Aura flame',pts,[.03,.24,.28,.13,.008],glow); flames.append((o,k))
# V4: sculpted continuous volumes, not visible overlapping primitives.
def fuse(name, names, material, voxel, smooth):
    parts=[o for o in C.objects if o.type=='MESH' and any(o.name==n or o.name.startswith(n+'.') for n in names)]
    if not parts: return
    bpy.ops.object.select_all(action='DESELECT')
    for o in parts:
        o.select_set(True); bpy.context.view_layer.objects.active=o
        for mod in list(o.modifiers): bpy.ops.object.modifier_apply(modifier=mod.name)
        bpy.ops.object.transform_apply(location=False,rotation=True,scale=True)
        o.select_set(False)
    for o in parts:o.select_set(True)
    bpy.context.view_layer.objects.active=parts[0]; bpy.ops.object.join()
    o=bpy.context.object; o.name=name
    mod=o.modifiers.new('Sculpt union','REMESH'); mod.mode='VOXEL'; mod.voxel_size=voxel
    bpy.ops.object.modifier_apply(modifier=mod.name)
    mod=o.modifiers.new('Relax sculpt','SMOOTH'); mod.factor=.65; mod.iterations=smooth
    bpy.ops.object.modifier_apply(modifier=mod.name)
    o.data.materials.clear(); o.data.materials.append(material)
    for poly in o.data.polygons:poly.use_smooth=True; poly.material_index=0
    mod=o.modifiers.new('Surface finish','SUBSURF'); mod.levels=1; mod.render_levels=1
    return o
# Bridge the neck and shoulder volumes before union.
ball('Neck bridge',(0,.02,3.32),(.68,.57,.48),skin)
face=fuse('Sculpted head and neck',['Head','Nose','Ear','Neck bridge'],skin,.022,5)
# One continuous coat with sleeves blended into the shoulders.
coat=fuse('Sculpted coat and crossed sleeves',['Jacket body','Crossed sleeve','Raised collar'],white,.027,4)
fuse('Continuous ghost tail',['Lower spirit','Spirit tail'],purple,.025,5)
fuse('Crossed hands',['Hand'],skin,.018,4)
# Add a subtle curved lip and nostril marks close to the sculpted surface.
for side in (-1,1):
    line('Nostril',[(side*.055,-.895,3.79),(side*.105,-.9,3.785),(side*.135,-.875,3.80)],.012,mat('Warm facial shadow',(.35,.15,.09)))
    line('Cuff seam',[(side*.43,-1.31,2.86),(side*.49,-1.37,2.72),(side*.53,-1.27,2.57)],.015,shade)

scene=bpy.context.scene; scene.render.fps=30; scene.frame_start=1; scene.frame_end=60
for f,z in [(1,0),(16,.12),(31,0),(46,-.12),(61,0)]:root.location.z=z; root.keyframe_insert(data_path='location',frame=f)
for o,k in flames:
    for f in (1,16,31,46,61):o.location.z=.09*sin((f-1)*2*pi/60+k); o.keyframe_insert(data_path='location',frame=f)
scene.frame_set(1)
# Select the boss root, leaving existing scene intact.
bpy.ops.object.select_all(action='DESELECT'); root.select_set(True); bpy.context.view_layer.objects.active=root
for a in bpy.context.screen.areas if bpy.context.screen else []:
    if a.type=='VIEW_3D':a.spaces.active.shading.color_type='MATERIAL'
print('Shinmetori Sensei generated')
