# 新キャラ「双刃丸」（仮の名前）：もらったキャラクター設定画（models/src/soujin_sheet.png）から作る 3D モデル
#   使い方：python tools/blender/soujin_build.py models/soujin.glb   （pip の bpy でも、Blender の Python でもよい）
# ・青い しずく形の お面が 顔と胴。お面の絵は 設定画から そのまま 切りぬいて はる（形も 設定画の りんかくに 合わせる）
# ・まわりと せなかに 大きな 毛皮（ベージュ）、頭に 茶色の 角2本
# ・緑の着物のそで、えんじ色の よろいの 草ずり（黒い帯）、緑の はかま、えんじの すねあて、ぞうり
# ・両手に 刀（二刀流）
# ・骨：coil（腰・根っこ） body head arm.L arm.R fist.L fist.R leg.L leg.R tail1.L tail2.L（しっぽの骨は 形なし・ゲームの決まり用）
# ・前は Blender の −Y（ゲームの +Z）。背の高さ 約 2.0
import bpy, bmesh, sys, os, math, random
import numpy as np
from mathutils import Vector, Matrix
from PIL import Image, ImageDraw, ImageFilter
D = math.radians
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
out = sys.argv[-1] if sys.argv[-1].endswith('.glb') else os.path.join(ROOT, 'models', 'soujin.glb')
bpy.ops.wm.read_factory_settings(use_empty=True)
random.seed(7)
def P(x, y, z): return Vector((x, -z, y))          # ゲームの座標（x 右・y 上・z 前）→ Blender
def to_image(name, pil):
    pil = pil.convert('RGBA'); w, h = pil.size
    a = np.asarray(pil, dtype=np.float32)[::-1] / 255.0
    img = bpy.data.images.new(name, w, h, alpha=True); img.pixels.foreach_set(a.ravel()); img.file_format = 'PNG'; img.pack(); return img

# ---------------- 設定画（正面）の はかり ----------------
SHEET = Image.open(os.path.join(ROOT, 'models', 'src', 'soujin_sheet.png')).convert('RGB')
S = .0048                      # 設定画の 1px → ゲームの長さ（全身 420px → 約 2.0）
GROUND, CXP = 472, 224.5       # 設定画の 地面の y・体の まん中の x
def Y(py): return (GROUND - py) * S
# お面の りんかく（設定画の 正面図から はかった 半分のはば px）
MASK = [(130, 0), (140, 10), (160, 28), (180, 46), (200, 60), (224, 71), (240, 78), (264, 82.5), (280, 80.5), (296, 73.5), (308, 64.5), (316, 55), (324, 40), (330, 22), (333, 0)]
def mask_hw(py):
    for (y0, a), (y1, b) in zip(MASK, MASK[1:]):
        if py <= y1: t = (py - y0) / (y1 - y0); return a + (b - a) * t
    return 0
MX0, MY0, MW, MH = CXP - 86, 127, 172, 209       # お面の絵を 切りぬく はんい
def mask_img():
    return SHEET.crop((int(MX0), MY0, int(MX0 + MW), MY0 + MH)).resize((MW * 4, MH * 4), Image.LANCZOS)
def icon_img():   # ゲームの 顔アイコン（表情集の「通常」）：白い はいけいを すける
    im = SHEET.crop((14, 528, 252, 818)).convert('RGBA'); a = np.asarray(im).copy()
    wh = (a[..., 0] > 236) & (a[..., 1] > 236) & (a[..., 2] > 236); a[wh, 3] = 0
    return Image.fromarray(a)

# ---------------- 材質 ----------------
MATS = {}
def mat(name, col=None, rough=.7, metal=0., img=None, emit=0.):
    if name in MATS: return MATS[name]
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Roughness'].default_value = rough; b.inputs['Metallic'].default_value = metal
    if col: b.inputs['Base Color'].default_value = (*[(int(col[i:i + 2], 16) / 255) ** 2.2 for i in (1, 3, 5)], 1)   # 色を 見たとおりに（リニアに なおす）
    if img:
        t = m.node_tree.nodes.new('ShaderNodeTexImage'); t.image = img
        m.node_tree.links.new(t.outputs['Color'], b.inputs['Base Color'])
    if emit: b.inputs['Emission Color'].default_value = b.inputs['Base Color'].default_value; b.inputs['Emission Strength'].default_value = emit
    MATS[name] = m; return m
M_BLUE = mat('blue', '#2f5fc8', rough=.55)
M_MASK = mat('mask', img=to_image('mask', mask_img()), rough=.55)
M_FUR = mat('fur', '#e9cd9c', rough=.95); M_FUR2 = mat('fur2', '#d8b47c', rough=.95); M_FUR3 = mat('fur3', '#f3dcb2', rough=.95)
M_HORN = mat('horn', '#8a5a2e', rough=.6); M_HORN2 = mat('horn2', '#5e3a1c', rough=.6)
M_KIMONO = mat('kimono', '#7f9348', rough=.85); M_KIMONO2 = mat('kimono2', '#6a7c3a', rough=.85)
M_ARMOR = mat('armor', '#6e3a4c', rough=.6); M_ARMOR2 = mat('armor2', '#55283a', rough=.6)
M_BELT = mat('belt', '#2c2a2e', rough=.6)
M_SKIN = mat('skin', '#f2c8a6', rough=.7)
M_SOLE = mat('sole', '#8c6a46', rough=.8); M_STRAP = mat('strap', '#2a2628', rough=.7)
M_STEEL = mat('steel', '#c4cad4', rough=.2, metal=.9); M_STEEL2 = mat('steel2', '#7c8088', rough=.25, metal=1.0)
M_TSUBA = mat('tsuba', '#9a6a36', rough=.4, metal=.5)
M_WRAP = mat('wrap', '#f0e8d8', rough=.8); M_WRAP2 = mat('wrap2', '#262224', rough=.7)
# ---------------- 形を作る道具（部品ごとに 骨の名前をつけておき、あとで 1 つにまとめる）----------------
PARTS = []
def add(obj, m, bone):
    if obj.type == 'CURVE':
        bpy.context.view_layer.objects.active = obj; obj.select_set(True); bpy.ops.object.convert(target='MESH'); obj = bpy.context.active_object
    obj.data.materials.clear(); obj.data.materials.append(m)
    for p in obj.data.polygons: p.use_smooth = True
    vg = obj.vertex_groups.new(name=bone); vg.add(list(range(len(obj.data.vertices))), 1.0, 'REPLACE')
    PARTS.append(obj); return obj
def link(o): bpy.context.scene.collection.objects.link(o); return o
def sphere(m, bone, c, s, rot=(0, 0, 0), seg=24):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=.5)
    me = bpy.data.meshes.new('s'); bm.to_mesh(me); bm.free(); o = link(bpy.data.objects.new('s', me))
    o.location = P(*c); o.scale = (s[0], s[2], s[1]); o.rotation_euler = (D(rot[0]), D(rot[2]), D(rot[1]))
    bpy.context.view_layer.objects.active = o; o.select_set(True); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True); o.select_set(False)
    return add(o, m, bone)
def cylinder(m, bone, a, b, r, r2=None, seg=20):
    a, b = P(*a), P(*b); L = (b - a).length
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r if r2 is None else r2, depth=L)
    me = bpy.data.meshes.new('c'); bm.to_mesh(me); bm.free(); o = link(bpy.data.objects.new('c', me))
    o.location = (a + b) / 2; o.rotation_euler = (b - a).to_track_quat('Z', 'Y').to_euler()
    bpy.context.view_layer.objects.active = o; o.select_set(True); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True); o.select_set(False)
    return add(o, m, bone)
def cone(m, bone, base, tip, r, seg=12): return cylinder(m, bone, base, tip, r, 0.001, seg)
def tube(m, bone, pts, radii, res=4):
    cu = bpy.data.curves.new('t', 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = 1; cu.bevel_resolution = 6; cu.use_fill_caps = True
    sp = cu.splines.new('NURBS'); sp.points.add(len(pts) - 1); sp.order_u = 4; sp.use_endpoint_u = True
    for p, (x, y, z), r in zip(sp.points, pts, radii): v = P(x, y, z); p.co = (v.x, v.y, v.z, 1); p.radius = r
    cu.resolution_u = res * 3
    o = link(bpy.data.objects.new('t', cu)); return add(o, m, bone)

def box(m, bone, c, size, rot=(0, 0, 0)):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0); me = bpy.data.meshes.new('b'); bm.to_mesh(me); bm.free(); o = link(bpy.data.objects.new('b', me))
    o.location = P(*c); o.scale = (size[0], size[2], size[1]); o.rotation_euler = (D(rot[0]), D(rot[2]), D(rot[1]))
    bpy.context.view_layer.objects.active = o; o.select_set(True); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True); o.select_set(False)
    o = add(o, m, bone)
    for pl in o.data.polygons: pl.use_smooth = False
    return o

# ================= 体 =================
# お面＝顔と胴：設定画の りんかくで 回して作る（前は 少し平ら・うしろは まるい）
def mask_body():
    bm = bmesh.new(); uv = bm.loops.layers.uv.new('UVMap')
    pys = [130 + i * (333 - 130) / 40 for i in range(41)]; NS = 48
    rings = []
    for py in pys:
        hw = mask_hw(py) * S; y = Y(py)
        df = hw * .86 + (.05 if 0 < hw else 0); db = hw * 1.2           # おくゆき（前・うしろ）：平べったく 見えないように
        ring = []
        for k in range(NS):
            a = k / NS * math.pi * 2           # a=0 が 前
            x = math.sin(a) * hw; z = math.cos(a) * (df if math.cos(a) > 0 else db)
            ring.append(bm.verts.new(P(x, y, z - .02)))
        rings.append(ring)
    for i in range(len(rings) - 1):
        for k in range(NS):
            f = bm.faces.new((rings[i][k], rings[i][(k + 1) % NS], rings[i + 1][(k + 1) % NS], rings[i + 1][k]))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    for f in bm.faces:
        for l in f.loops:
            co = l.vert.co; x, y = co.x, co.z
            l[uv].uv = ((x / S + 86) / MW, 1 - ((GROUND - y / S) - MY0) / MH)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new('mask'); bm.to_mesh(me); bm.free(); o = link(bpy.data.objects.new('mask', me))
    o = add(o, M_MASK, 'body'); o.data.materials.append(M_BLUE)
    for pl in o.data.polygons:      # 前を むいた 面だけ お面の絵、ほかは 青
        if pl.normal.y > -.25: pl.material_index = 1
    return o
BODY_OBJ = mask_body()
MASK_FRONT = lambda py: mask_hw(py) * S * .86 + .03

# 毛皮：お面の まわり・肩・せなかを おおう ふさふさ（ベージュの とがった房を たくさん）
FURS = (M_FUR, M_FUR, M_FUR2)
def tuft(c, d, ln, r, bone='body'):
    d = Vector(d).normalized(); tip = (c[0] + d.x * ln, c[1] + d.y * ln, c[2] + d.z * ln)
    cone(random.choice(FURS), bone, c, tip, r, seg=7)
# (1) お面の ふちを かこむ えり毛（前から 見える ぎざぎざ）
for k in range(46):
    t = k / 45; py = 128 + t * 205
    for sd in (-1, 1):
        if sd > 0 and k in (0,): continue
        hw = mask_hw(py) * S + .03; y = Y(py)
        ang = .2 + .9 * t
        out_ = Vector((sd * math.cos(ang - .9) * 1.0, .35 + .25 * (1 - t), -.25)).normalized()
        tuft((sd * hw, y, -.06), out_, .16 + .12 * random.random() + .12 * math.sin(t * math.pi), .07 + .03 * random.random())
for k in range(9):                       # てっぺん（角の あいだ）
    a = (k - 4) / 4
    tuft((a * .12, Y(128) - .02, -.1), (a * .6, 1, -.3), .16 + .08 * random.random(), .06)
# (2) 肩と 上半身：大きな 毛のかたまり（ぼんやり 体積）＋ 外に とがる 房
for sd in (-1, 1):
    sphere(M_FUR, 'body', (sd * .42, 1.25, -.22), (.7, .66, .82))
sphere(M_FUR, 'body', (0, 1.4, -.36), (1.1, .6, .78))
sphere(M_FUR, 'body', (0, 1.0, -.36), (1.25, .9, .8))
for k in range(95):
    a = random.uniform(-math.pi * .95, math.pi * .95)          # 0 が うしろ
    h = random.uniform(0, 1)
    y = 1.62 - h * 1.05; rx = .55 + .2 * math.sin(h * math.pi) + .1 * h; rz = .42 + .12 * h
    x = math.sin(a) * rx; z = -.22 - math.cos(a) * rz * 1.2
    if z > -.02 and abs(x) < .45: continue                      # お面の 前には 出さない
    d = Vector((math.sin(a) * .9, .2 - h * .9, -math.cos(a) * .9))
    tuft((x, y, z), d, .1 + .09 * random.random(), .09 + .04 * random.random())
# (3) せなかの マント状の 毛皮：肩から ふくらはぎまで、すそは ぎざぎざ
for k in range(9):
    sphere(random.choice(FURS), 'body', ((k - 4) * .13, .9, -.52 - .04 * (1 - abs(k - 4) / 4)), (.34, 1.3, .34))
for k in range(26):
    a = (k / 25 - .5) * 2.6
    x = math.sin(a) * .62; z = -.3 - math.cos(a) * .3
    tuft((x, .3 + random.random() * .12, z), (math.sin(a) * .25, -1, -math.cos(a) * .3), .18 + .1 * random.random(), .08)
for k in range(34):
    a = random.uniform(-1.4, 1.4); y = random.uniform(.35, 1.45)
    x = math.sin(a) * .6; z = -.38 - math.cos(a) * .25
    tuft((x, y, z), (math.sin(a) * .5, -.75, -.6), .1 + .07 * random.random(), .08 + .03 * random.random())
# 角：毛皮の 上から 外へ のびて 内へ まがる
for sd in (-1, 1):
    pts = [(sd * .26, 1.5, -.12), (sd * .36, 1.66, -.12), (sd * .4, 1.82, -.1), (sd * .35, 1.95, -.07), (sd * .25, 2.04, -.04)]
    tube(M_HORN, 'head', pts, [.085, .075, .06, .04, .008], res=3)
    for i in range(3): tube(M_HORN2, 'head', [pts[1 + i], (pts[1 + i][0] * 1.0, pts[1 + i][1] + .015, pts[1 + i][2])], [.075 - i * .015 + .004, .075 - i * .015 + .004], res=1)

# 着物のそで（緑）と 手
SH = {}
for sd, side in ((-1, 'R'), (1, 'L')):
    b = 'arm.' + side
    sh = (sd * .5, 1.24, .0); hand = (sd * .76, .86, .26)
    sphere(M_KIMONO, b, (sd * .5, 1.18, .0), (.28, .28, .28))
    cylinder(M_KIMONO, b, sh, (sd * .72, .97, .22), .17, .21)              # たっぷりした そで
    cylinder(M_KIMONO2, b, (sd * .715, .99, .21), (sd * .735, .93, .235), .215, .215)
    sphere(M_SKIN, b, hand, (.22, .22, .22))                                # にぎった 手
    for i in range(4): sphere(M_SKIN, b, (sd * (.76 - .015 * i), .89 - i * .045, .35), (.07, .06, .07))
    SH[side] = hand
# よろいの 草ずり（えんじの 板を 3だん）と 黒い帯
tube(M_BELT, 'coil', [(math.sin(a) * .5, .69, math.cos(a) * .48 - .02) for a in [i / 32 * math.pi * 2 for i in range(33)]], [.035] * 33, res=1)   # 黒い帯（輪）
for row in range(3):
    y = .64 - row * .085; rr = .5 + row * .025
    for k in range(18):
        a = k / 18 * math.pi * 2
        x, z = math.sin(a) * rr, math.cos(a) * rr * .95 - .02
        box(M_ARMOR if (k + row) % 2 else M_ARMOR2, 'coil', (x, y, z), (.18, .1, .03), rot=(-12, math.degrees(a), 0))
sphere(M_ARMOR2, 'coil', (0, .56, -.02), (.9, .26, .88))
# はかま（緑・ふっくら）
for sd in (-1, 1): sphere(M_KIMONO, 'leg.' + ('R' if sd < 0 else 'L'), (sd * .22, .32, 0), (.44, .34, .5))
# すねあて（えんじ）と ぞうり
for sd, side in ((-1, 'R'), (1, 'L')):
    b = 'leg.' + side; x0 = sd * .26
    cylinder(M_ARMOR2, b, (x0, .24, 0), (x0, .07, .01), .085, .09)
    for i in range(3): cylinder(M_ARMOR, b, (x0, .21 - i * .05, .0), (x0, .19 - i * .05, .0), .092)
    box(M_SOLE, b, (x0, .02, .05), (.2, .035, .32))
    sphere(M_SKIN, b, (x0, .065, .1), (.17, .08, .22))
    for i in range(5): sphere(M_SKIN, b, (x0 + sd * (-.06 + i * .03) * -1, .06, .2), (.04, .04, .04))
    cylinder(M_STRAP, b, (x0 - .07, .07, .08), (x0 + .07, .07, .08), .015)
    cylinder(M_STRAP, b, (x0, .07, .2), (x0 - .06, .07, .08), .012); cylinder(M_STRAP, b, (x0, .07, .2), (x0 + .06, .07, .08), .012)

# 刀（両手に 1本ずつ）：反った刃・茶色の つば・白黒の 柄まき
def katana(side, sd):
    b = 'arm.' + side; hx, hy, hz = SH[side]
    tsuba = (hx + sd * .07, hy + .14, hz + .02); butt = (hx - sd * .07, hy - .2, hz + .02)
    # 柄
    n = 7
    for i in range(n):
        t0, t1 = i / n, (i + 1) / n
        a = [tsuba[j] + (butt[j] - tsuba[j]) * t0 for j in range(3)]; c = [tsuba[j] + (butt[j] - tsuba[j]) * t1 for j in range(3)]
        cylinder(M_WRAP if i % 2 == 0 else M_WRAP2, b, a, c, .035, seg=10)
    sphere(M_TSUBA, b, butt, (.08, .08, .08))
    # つば（刃に 直角の 円板）
    d = Vector(tsuba) - Vector(butt); d.normalize()
    cylinder(M_TSUBA, b, tuple(Vector(tsuba) - d * .012), tuple(Vector(tsuba) + d * .012), .1, seg=24)
    cylinder(M_TSUBA, b, tuple(Vector(tsuba) + d * .012), tuple(Vector(tsuba) + d * .05), .04, seg=12)   # はばき
    # 刃：外がわへ 反る 平たい 帯
    L = .98; N = 16; base = Vector(tsuba) + d * .05
    side_v = Vector((sd, 0, 0)); fwd = Vector((0, 0, 1))
    bm = bmesh.new(); top = []; bot = []
    for i in range(N + 1):
        t = i / N; c = base + d * (L * t) + side_v * (.16 * math.sin(t * math.pi * .8))
        w = .13 * (1 - t ** 3) + .008
        e1 = c + side_v * (w * .5); e2 = c - side_v * (w * .5)
        top.append((bm.verts.new(P(*e1) + P(0, 0, .018) - P(0, 0, 0)), bm.verts.new(P(*e2) + P(0, 0, .018) - P(0, 0, 0))))
        bot.append((bm.verts.new(P(*e1) - P(0, 0, .018) + P(0, 0, 0)), bm.verts.new(P(*e2) - P(0, 0, .018) + P(0, 0, 0))))
    for i in range(N):
        bm.faces.new((top[i][0], top[i][1], top[i + 1][1], top[i + 1][0]))
        bm.faces.new((bot[i][0], bot[i + 1][0], bot[i + 1][1], bot[i][1]))
        bm.faces.new((top[i][0], top[i + 1][0], bot[i + 1][0], bot[i][0]))
        bm.faces.new((top[i][1], bot[i][1], bot[i + 1][1], top[i + 1][1]))
    bm.faces.new((top[0][0], bot[0][0], bot[0][1], top[0][1]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new('blade'); bm.to_mesh(me); bm.free(); o = link(bpy.data.objects.new('blade', me))
    o = add(o, M_STEEL, b)
    for pl in o.data.polygons: pl.use_smooth = False
for sd, side in ((-1, 'R'), (1, 'L')): katana(side, sd)

# ---------------- しっぽの骨の位置（形はない。ゲームの決まり用）----------------
coil = [(0, .5, -.3)]
tail = [(0, .5, -.3), (0, .45, -.5), (0, .4, -.6), (0, .35, -.7)]
HIP = .62

# ---------------- まとめて、骨を入れる ----------------
bpy.ops.object.select_all(action='DESELECT')
for o in PARTS: o.select_set(True)
bpy.context.view_layer.objects.active = BODY_OBJ; bpy.ops.object.join(); mesh = bpy.context.active_object; mesh.name = 'soujin'   # 頭を基準に（顔の写真の UV を のこす）
arm = bpy.data.armatures.new('soujin_rig'); rig = bpy.data.objects.new('rig', arm); bpy.context.scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode='EDIT')
def bone(n, h, t, parent=None):
    b = arm.edit_bones.new(n); b.head = P(*h); b.tail = P(*t); b.roll = 0
    if parent: b.parent = arm.edit_bones[parent]
bone('coil', (0, .4, 0), (0, .7, 0))   # 腰（根っこ）
bone('body', (0, .72, 0), (0, 1.45, 0), 'coil')
bone('head', (0, 1.47, 0), (0, 2.05, 0), 'body')
for s, side in ((-1, 'R'), (1, 'L')):
    bone('arm.' + side, (s * .5, 1.24, 0), (s * .76, .86, .26), 'body')
    bone('leg.' + side, (s * .24, HIP, 0), (s * .26, .06, .02), 'coil')
    bone('fist.' + side, (s * .76, .86, .26), (s * .76, .66, .26), 'arm.' + side)   # こぶしの位置（戦闘のエフェクト用）
bone('tail1.L', coil[0], tail[1], 'coil')
bone('tail2.L', tail[1], tail[3], 'tail1.L')
bpy.ops.object.mode_set(mode='OBJECT')
mesh.parent = rig; mesh.modifiers.new('rig', 'ARMATURE').object = rig
# ---------------- 動き ----------------
#  骨の向き（shima と同じ）：体・とぐろは X＋で前にかたむく・Y でひねる・Z で横にかたむく。うでは X−で前へ ふる
PB = rig.pose.bones
for p in PB: p.rotation_mode = 'XYZ'
def pose(frame, rot=None, loc=None):
    for p in PB: p.rotation_euler = (0, 0, 0); p.location = (0, 0, 0)
    for n, r in (rot or {}).items(): PB[n].rotation_euler = tuple(D(v) for v in r)
    for n, l in (loc or {}).items(): PB[n].location = l
    for p in PB: p.keyframe_insert('rotation_euler', frame=frame); p.keyframe_insert('location', frame=frame)
def action(name, keys):
    rig.animation_data_create(); act = bpy.data.actions.new(name); rig.animation_data.action = act
    for f, kw in keys: pose(f, **kw)
    act.use_fake_user = True
def cyc(n, f, k=4): return [(round(i * n / k), f(i % k)) for i in range(k + 1)]
SIN = [0, 1, 0, -1]; COS = [1, 0, -1, 0]
ARMS = lambda a: {'arm.R': (a, 0, 0), 'arm.L': (a, 0, 0)}
# 待機：ゆっくり息をする・しっぽの先がゆれる
action('idle', cyc(56, lambda i: dict(rot={'body': (2 * COS[i], 0, 0), 'head': (-2 * COS[i], 3 * SIN[i], 0), 'arm.R': (0, 0, 3 * COS[i]), 'arm.L': (0, 0, -3 * COS[i]),
                                           'tail1.L': (0, 0, 8 * SIN[i]), 'tail2.L': (0, 0, 14 * SIN[i])},
                                      loc={'body': (0, .025 * COS[i], 0)})))
# 歩き・走り：太い足で ずしずし。体を左右に ゆらす
def slither(i, a=18, lean=0, sway=5, bob=.03):
    s = SIN[i]
    return dict(rot={'coil': (lean * .3, 6 * s, sway * .4 * s), 'body': (lean, 8 * s, -sway * 1.2 * s), 'head': (-lean * .6, -6 * s, sway * s),
                     'leg.L': (-a * 1.5 * s, 0, 0), 'leg.R': (a * 1.5 * s, 0, 0),           # 足を ふって ずしずし歩く
                     'arm.R': (-a * s, 0, 0), 'arm.L': (a * s, 0, 0)},
                loc={'coil': (0, abs(COS[i]) * bob, 0)})
action('walk', cyc(28, lambda i: slither(i)))
action('run', cyc(18, lambda i: slither(i, 30, 14, 7, .06)))
action('dash', cyc(14, lambda i: slither(i, 10, 24, 6, .05)))
# 攻撃1：右の鉄のこてで まっすぐ ぶんなぐる
action('atk1', [(0, dict()), (4, dict(rot={'body': (-6, -18, 0), 'arm.R': (30, 0, 0)})),
                (8, dict(rot={'body': (14, 22, 0), 'arm.R': (-88, 0, 10), 'arm.L': (10, 0, 0)}, loc={'coil': (0, 0, .06)})),
                (18, dict())])
# 攻撃2：左の大盾で たたきつける
action('atk2', [(0, dict()), (4, dict(rot={'body': (-4, 20, 0), 'arm.L': (20, 0, -20)})),
                (9, dict(rot={'body': (12, -24, 0), 'arm.L': (-75, 0, 20)}, loc={'coil': (0, 0, .05)})),
                (19, dict())])
# 攻撃3：両うでを ふりかぶって 地面に どーん
action('atk3', [(0, dict()), (7, dict(rot={'body': (-16, 0, 0), 'head': (-8, 0, 0), **ARMS(-160)}, loc={'coil': (0, .12, 0)})),
                (11, dict(rot={'body': (26, 0, 0), 'head': (6, 0, 0), **ARMS(-55)}, loc={'coil': (0, -.06, 0)})),
                (14, dict(rot={'body': (24, 0, 0), **ARMS(-50)}, loc={'coil': (0, -.06, 0)})), (26, dict())])
action('attack', [(f, k) for f, k in [(0, dict()), (5, dict(rot={'body': (-10, 0, 0), **ARMS(-120)})), (10, dict(rot={'body': (18, 0, 0), **ARMS(-40)})), (20, dict())]])
# スキル2：とぐろで とびあがって ずしん
action('attack2', [(0, dict()), (4, dict(rot={'coil': (0, 0, 0), 'body': (10, 0, 0), **ARMS(10)}, loc={'coil': (0, -.12, 0)})),
                   (9, dict(rot={'body': (-12, 0, 0), **ARMS(-140), 'tail1.L': (0, 0, -20)}, loc={'coil': (0, .7, 0)})),
                   (13, dict(rot={'body': (20, 0, 0), **ARMS(-60)}, loc={'coil': (0, -.1, 0)})),
                   (16, dict(rot={'body': (16, 0, 0), **ARMS(-50)}, loc={'coil': (0, -.08, 0)})), (28, dict())])
action('charge_atk', [(0, dict(rot={'body': (24, 0, 0), 'arm.L': (-70, 0, 20), 'arm.R': (20, 0, 0)})), (10, dict(rot={'body': (24, 0, 0), 'arm.L': (-70, 0, 20)})), (16, dict())])
action('fire', [(0, dict()), (5, dict(rot={'arm.R': (-80, 0, 0)})), (12, dict())])
# 必殺：両うでを大きく広げて 力をためて、ずしん（まわりに結界）
action('special', [(0, dict()), (8, dict(rot={'body': (-14, 0, 0), 'head': (-14, 0, 0), 'arm.R': (-40, 0, -50), 'arm.L': (-40, 0, 50), 'tail1.L': (0, 0, 25), 'tail2.L': (0, 0, 30)}, loc={'coil': (0, .15, 0)})),
                   (16, dict(rot={'body': (-16, 0, 0), 'head': (-16, 0, 0), 'arm.R': (-45, 0, -55), 'arm.L': (-45, 0, 55)}, loc={'coil': (0, .2, 0)})),
                   (21, dict(rot={'body': (24, 0, 0), **ARMS(-60)}, loc={'coil': (0, -.08, 0)})),
                   (26, dict(rot={'body': (22, 0, 0), **ARMS(-55)}, loc={'coil': (0, -.08, 0)})), (36, dict())])
action('dodge_f', [(0, dict()), (4, dict(rot={'coil': (20, 0, 0), 'body': (20, 0, 0), **ARMS(25)}, loc={'coil': (0, -.05, .2)})), (12, dict())])
action('dodge_b', [(0, dict()), (4, dict(rot={'coil': (-14, 0, 0), 'body': (-10, 0, 0)}, loc={'coil': (0, 0, -.2)})), (12, dict())])
action('dmg_light', [(0, dict()), (3, dict(rot={'body': (-16, 6, 0), 'head': (-14, 0, 0), **ARMS(20)})), (10, dict())])
action('dmg_heavy', [(0, dict()), (4, dict(rot={'coil': (-10, 0, 0), 'body': (-26, 0, 0), 'head': (-18, 0, 0), **ARMS(35)})), (16, dict())])
DOWN = dict(rot={'coil': (0, 0, 0), 'body': (-70, 0, 0), 'head': (-20, 0, 0), 'arm.R': (40, 0, -40), 'arm.L': (40, 0, 40), 'tail2.L': (0, 0, -10)}, loc={'body': (0, -.15, -.1)})
action('down', [(0, dict()), (8, DOWN), (16, DOWN)])
action('dead', [(0, DOWN), (16, DOWN)])
action('getup', [(0, DOWN), (10, dict(rot={'body': (-20, 0, 0)})), (18, dict())])
action('jump', [(0, dict(loc={'coil': (0, -.1, 0)})), (6, dict(rot={**ARMS(-60)}, loc={'coil': (0, .5, 0)})), (14, dict())])
action('fall', [(0, dict(rot={**ARMS(-60)})), (10, dict(rot={**ARMS(-70)})), (20, dict(rot={**ARMS(-60)}))])
action('charge_start', [(0, dict()), (6, dict(rot={'body': (-8, -20, 0), 'arm.R': (40, 0, -10), 'arm.L': (-50, 0, 20)}, loc={'coil': (0, -.06, 0)}))])
CH = lambda k: dict(rot={'body': (-8, -20 + k, 0), 'arm.R': (40, 0, -10), 'arm.L': (-50, 0, 20), 'tail2.L': (0, 0, 10 * k)}, loc={'coil': (0, -.06 + .02 * k, 0)})
action('charge_loop', [(0, CH(0)), (5, CH(1)), (10, CH(0))])
action('fire_charge', [(0, dict(rot={**ARMS(-70)})), (6, dict(rot={**ARMS(-80), 'head': (-6, 0, 0)})), (12, dict(rot={**ARMS(-70)}))])
action('knockback', [(0, dict()), (4, dict(rot={'coil': (-20, 0, 0), 'body': (-30, 0, 0), 'head': (-20, 0, 0), **ARMS(40)}, loc={'coil': (0, .2, -.3)})), (14, dict(rot={'body': (-10, 0, 0)})), (20, dict())])
action('power', [(0, dict()), (6, dict(rot={'arm.R': (-120, 0, -20), 'arm.L': (-120, 0, 20), 'head': (-12, 0, 0)})), (20, dict())])
rig.animation_data.action = bpy.data.actions['idle']
rig.scale = (1.0, 1.0, 1.0)            # 高さ 約2.0          # 高さ 約2.1（ほかの隊員 約1.8 より ひとまわり大きい）

n = len(mesh.data.vertices)
bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', export_animation_mode='ACTIONS', export_force_sampling=True,
                          export_apply=True, export_yup=True, export_skins=True, export_def_bones=False)
bpy.ops.wm.save_as_mainfile(filepath=out.replace('.glb', '.blend'))
print('wrote', out, n, 'verts')
