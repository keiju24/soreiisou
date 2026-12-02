# 朕玉（ちんぎょく）：ゲームの お金。もらった 設計図（models/src/chingyoku_sheet.png）の「C：まるまき型」
#   オレンジの 玉・金の うずまき模様（前・左右・うしろ）・左右の 金の まるまき つの（C）・前の 金の かざりと 赤い 宝石
#   使い方：python3 tools/blender/chingyoku_build.py models/chingyoku.glb [img/chingyoku.png]
#     2つめを わたすと、アイコン用の 絵（すきとおった 背景）も 書き出す
#   Blender の 向き：前 ＝ −Y、上 ＝ +Z。玉の 半径 0.5、下の はし が z=0
import bpy, bmesh, sys, os, math
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
OUT = argv[0] if argv else 'models/chingyoku.glb'
ICON = argv[1] if len(argv) > 1 else None
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
R, CZ = .5, .5   # 玉の 半径・中心の 高さ

def hexc(h, a=1):
    c = tuple(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)); return tuple(x ** 2.2 for x in c) + (a,)
def mat(name, col, rough=.45, metal=0., emit=None, es=0.):
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = hexc(col); b.inputs['Roughness'].default_value = rough; b.inputs['Metallic'].default_value = metal
    if emit: b.inputs['Emission Color'].default_value = hexc(emit); b.inputs['Emission Strength'].default_value = es
    return m
# 玉：上が 明るく 下が こい オレンジ（たての グラデーションの 絵を UV の たてに はる）
def body_mat():
    W, H = 4, 256; img = bpy.data.images.new('ching_grad', W, H); px = []
    top, mid, bot = (1.0, .62, .16), (1.0, .36, .03), (.80, .12, .01)
    for y in range(H):
        t = y / (H - 1)   # 0 ＝ 下、1 ＝ 上
        c = [bot[i] + (mid[i] - bot[i]) * (t / .55) if t < .55 else mid[i] + (top[i] - mid[i]) * ((t - .55) / .45) for i in range(3)]
        px += [c[0], c[1], c[2], 1] * W
    img.pixels = px; img.pack()
    m = bpy.data.materials.new('ching_body'); m.use_nodes = True; nt = m.node_tree; b = nt.nodes['Principled BSDF']
    tx = nt.nodes.new('ShaderNodeTexImage'); tx.image = img; tx.interpolation = 'Linear'
    uv = nt.nodes.new('ShaderNodeUVMap'); uv.uv_map = 'UVMap'; nt.links.new(uv.outputs['UV'], tx.inputs['Vector'])   # これが ないと glb の texCoord が −1 に なって 玉が 出ない
    nt.links.new(tx.outputs['Color'], b.inputs['Base Color']); nt.links.new(tx.outputs['Color'], b.inputs['Emission Color'])
    b.inputs['Emission Strength'].default_value = .12; b.inputs['Roughness'].default_value = .3
    return m
M_BODY = body_mat()
M_PAT = mat('ching_pattern', '#ffc24a', .35, 0, '#ffb030', .35)     # 玉の うずまき模様（明るい だいだい）
M_GOLD = mat('ching_gold', '#ffcf45', .28, .55, '#ffb52a', .25)     # つの・かざり（金）
M_GOLD2 = mat('ching_gold_dark', '#e8a21e', .32, .6)
M_GEM = mat('ching_gem', '#e81c2a', .15, 0, '#ff2a3a', .9)

objs = []
def link(o): sc.collection.objects.link(o); objs.append(o); return o
def mesh_from_bm(bm, name, m):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); me.materials.append(m)
    for p in me.polygons: p.use_smooth = True
    return link(bpy.data.objects.new(name, me))
def sphere(name, m, c, r, scl=(1, 1, 1), seg=40, ring=24):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=ring, radius=r, calc_uvs=True)
    for v in bm.verts: v.co = Vector((v.co.x * scl[0], v.co.y * scl[1], v.co.z * scl[2])) + Vector(c)
    return mesh_from_bm(bm, name, m)
def tube(name, m, pts, rad, taper=None):
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = rad; cu.bevel_resolution = 4; cu.use_fill_caps = True
    sp = cu.splines.new('POLY'); sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        sp.points[i].co = (p[0], p[1], p[2], 1); sp.points[i].radius = taper(i / (len(pts) - 1)) if taper else 1
    o = bpy.data.objects.new(name, cu); sc.collection.objects.link(o); cu.materials.append(m)
    bpy.context.view_layer.objects.active = o; o.select_set(True); bpy.ops.object.convert(target='MESH'); o.select_set(False)
    o = bpy.context.view_layer.objects.active
    for p in o.data.polygons: p.use_smooth = True
    objs.append(o); return o
def on_ball(az, el, a=0., b=0., lift=.0):
    # 玉の 表面の 点（az：前から 横への 角度、el：上への 角度。a, b は その場所の 横・たての ずらし）
    az, el = math.radians(az), math.radians(el)
    d = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
    t1 = Vector((math.cos(az), math.sin(az), 0)); t2 = d.cross(t1).normalized() * -1
    p = (d + t1 * a + t2 * b).normalized()
    return Vector((0, 0, CZ)) + p * (R + lift)
def spiral(turns, r0, r1, n=60, start=0., cw=1):
    return [((r0 + (r1 - r0) * i / n) * math.cos(start + cw * turns * math.tau * i / n), (r0 + (r1 - r0) * i / n) * math.sin(start + cw * turns * math.tau * i / n)) for i in range(n + 1)]

# ---- 玉 ----
sphere('ching_body', M_BODY, (0, 0, CZ), R, seg=48, ring=32)

# ---- 玉の 模様（前の「の」の字の うずと 上への ほのお、左右の うず、うしろ）----
def motif(az, el, size, tail, name, mirror=1):
    sp = spiral(1.15, .02, size, 46, start=math.pi * .5, cw=-mirror)
    pts2 = [(x, y) for x, y in sp] + tail
    K = 1.75   # 玉の 表面での 大きさ（単位球の ずらし → 実際の 長さに）
    tube(name, M_PAT, [on_ball(az, el, x * K, -y * K, .008) for x, y in pts2], .03, taper=lambda t: .55 + .45 * math.sin(min(1, t * 1.4) * math.pi * .5))
ex, ey = spiral(1.15, .02, .2, 46, start=math.pi * .5, cw=-1)[-1]
motif(0, -8, .2, [(ex + .03, ey + .1), (ex + .0, ey + .22), (ex - .08, ey + .3)], 'pat_front')            # 前：うずから 上へ のびる ほのお
for s in (1, -1):
    sx, sy = spiral(1.1, .02, .13, 46, start=math.pi * .5, cw=-s)[-1]
    motif(s * 62, -12, .13, [(sx + s * .08, sy - .03), (sx + s * .19, sy - .05)], f'pat_side{s}', s)   # 左右：うずから 外へ のびる しっぽ
    motif(s * 128, -10, .13, [(sx + s * .09, sy)], f'pat_back{s}', s)

# ---- 左右の 金の つの（C：まるまき型。太い つのが 外へ ぐるぐると 大きく まく）----
for s_ in (1, -1):
    base = Vector((s_ * .27, .0, CZ + .40))              # 玉に ささる ところ
    cen = Vector((s_ * .47, -.03, CZ + .44))             # うずの まんなか
    d0 = base - cen; th0 = math.atan2(d0.z, d0.x); r0 = math.hypot(d0.x, d0.z)
    n, turns = 90, 1.55
    pts = []
    for i in range(n + 1):
        t = i / n; th = th0 - s_ * turns * math.tau * t; r = r0 * (1 - t) ** 1.15 + .015
        pts.append(Vector((cen.x + math.cos(th) * r, cen.y - .07 * t, cen.z + math.sin(th) * r)))
    pts.insert(0, base + (base - cen).normalized() * -.0 + Vector((0, 0, -.06)))   # 根もと（玉に うまる）
    tube(f'horn{s_}', M_GOLD, pts, .085, taper=lambda t: 1.0 - .68 * t)
    sphere(f'horn_tip{s_}', M_GOLD, pts[-1], .03)
    sphere(f'horn_root{s_}', M_GOLD2, base + Vector((0, 0, -.02)), .1, (1.1, 1, .55))

# ---- 前の 金の かざり（玉の 上を まわる 帯と とげ）と 赤い 宝石 ----
band = [on_ball(a, 52, 0, 0, .012) for a in range(-62, 63, 4)]
tube('crown_band', M_GOLD, band, .032)
for a, h in ((-44, .07), (-24, .09), (24, .09), (44, .07)):
    p = on_ball(a, 52, 0, 0, .03); n = (p - Vector((0, 0, CZ))).normalized()
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=.035, radius2=0, depth=h)
    o = mesh_from_bm(bm, 'crown_spike', M_GOLD); o.matrix_world = Matrix.Translation(p + n * h * .45) @ n.to_track_quat('Z', 'Y').to_matrix().to_4x4()
gp = on_ball(0, 50, 0, 0, .05); gn = (gp - Vector((0, 0, CZ))).normalized()
bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=4, radius1=.11, radius2=0, depth=.24)   # 宝石（ひし形 ＝ 上と 下の 四角すい）
bm2 = bmesh.new(); bmesh.ops.create_cone(bm2, cap_ends=True, segments=4, radius1=.11, radius2=0, depth=.12)
g1 = mesh_from_bm(bm, 'gem_top', M_GEM); g2 = mesh_from_bm(bm2, 'gem_bot', M_GEM)
rot = gn.to_track_quat('Z', 'Y').to_matrix().to_4x4()
g1.matrix_world = Matrix.Translation(gp + gn * .15) @ rot
g2.matrix_world = Matrix.Translation(gp + gn * .03) @ rot @ Matrix.Rotation(math.pi, 4, 'X')
for o in (g1, g2):
    for p in o.data.polygons: p.use_smooth = False
st = sphere('gem_setting', M_GOLD2, gp + gn * .0, .1, (1.5, .6, 1.0))
st.matrix_world = Matrix.Translation(gp) @ rot @ Matrix.Translation(-gp)

# ---- ひとつに まとめて 書き出す（形は 1つ。マテリアルは 本体・模様・金・宝石）----
bpy.ops.object.select_all(action='DESELECT')
for o in objs:
    o.select_set(True); bpy.context.view_layer.objects.active = o
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
bpy.context.view_layer.objects.active = objs[0]; bpy.ops.object.join()
ob = bpy.context.view_layer.objects.active; ob.name = 'chingyoku'
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=os.path.abspath(OUT), export_format='GLB', use_selection=True, export_apply=True, export_yup=True)
print('wrote', OUT, len(ob.data.polygons), 'faces')

if ICON:   # アイコン：前から 少し 見下ろして、背景 すきとおり
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam)
    cam.data.type = 'ORTHO'; cam.data.ortho_scale = 1.5
    cam.location = (0, -3, .64 + 3 * math.tan(math.radians(14))); cam.rotation_euler = (math.radians(90 - 14), 0, 0); sc.camera = cam
    for rot_, en in (((math.radians(50), 0, math.radians(-30)), 3.0), ((math.radians(70), 0, math.radians(150)), 1.2)):
        l = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN')); l.data.energy = en; l.rotation_euler = rot_; sc.collection.objects.link(l)
    sc.world = bpy.data.worlds.new('w'); sc.world.use_nodes = True; sc.world.node_tree.nodes['Background'].inputs['Color'].default_value = (.45, .4, .4, 1); sc.world.node_tree.nodes['Background'].inputs['Strength'].default_value = .9
    eng = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items]
    sc.render.engine = 'BLENDER_EEVEE_NEXT' if 'BLENDER_EEVEE_NEXT' in eng else 'BLENDER_EEVEE'
    sc.render.film_transparent = True; sc.render.resolution_x = sc.render.resolution_y = 512
    sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGBA'
    sc.view_settings.view_transform = 'Standard'
    sc.render.filepath = os.path.abspath(ICON); bpy.ops.render.render(write_still=True); print('icon', ICON)
