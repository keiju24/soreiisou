# 新キャラ「ヨフカシ」（仮の名前）：もらったキャラクター設定画（models/src/yofukashi_sheet.png）から作る 3D モデル（レンジャー）
#   使い方：python tools/blender/yofukashi_build.py models/yofukashi.glb   （pip の bpy でも、Blender の Python でもよい）
# ・こい むらさきの たまご形の体、内がわ ピンクの 大きな とがった耳、ねむそうな 目と ピンクの ぶた鼻
# ・黄色の 首まき、青に 黄色い「＃」もようの マント（すそは ぎざぎざ・前が あいている）、細い足
# ・マントの 左右は うでの骨で 動く（うでを ふると コウモリの つばさのように ひろがる）
# ・骨：coil（腰・根っこ） body head（耳） arm.L arm.R fist.L fist.R leg.L leg.R tail1.L tail2.L（しっぽの骨は 形なし）
# ・前は Blender の −Y（ゲームの +Z）。背の高さ（耳の先まで）約 1.9
import bpy, bmesh, sys, os, math, random
import numpy as np
from mathutils import Vector, Matrix
from PIL import Image, ImageDraw, ImageFilter
D = math.radians
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
out = sys.argv[-1] if sys.argv[-1].endswith('.glb') else os.path.join(ROOT, 'models', 'yofukashi.glb')
bpy.ops.wm.read_factory_settings(use_empty=True)
random.seed(9)
def P(x, y, z): return Vector((x, -z, y))          # ゲームの座標（x 右・y 上・z 前）→ Blender
def to_image(name, pil):
    pil = pil.convert('RGBA'); w, h = pil.size
    a = np.asarray(pil, dtype=np.float32)[::-1] / 255.0
    img = bpy.data.images.new(name, w, h, alpha=True); img.pixels.foreach_set(a.ravel()); img.file_format = 'PNG'; img.pack(); return img
S = 1.9 / 291                  # 設定画の 1px → ゲームの長さ（耳の先から 地面まで 291px → 約 1.9）
GROUND, CXP = 318, 140
def Y(py): return (GROUND - py) * S
BODYC = (70, 58, 80)           # 体の むらさき
FX0, FY0, FW, FH = 60, 60, 160, 140          # 顔の絵の はんい（設定画の 座標）
def face_img():
    K = 6; im = Image.new('RGB', (FW * K, FH * K), BODYC); d = ImageDraw.Draw(im)
    def Q(x, y): return ((x - FX0) * K, (y - FY0) * K)
    for cx in (100, 178):      # 目：アーモンド形・青緑の目・黒目・おもい まぶた（ねむそう）
        sd = -1 if cx < CXP else 1
        d.ellipse([*Q(cx - 17, 97), *Q(cx + 17, 110)], fill=(20, 18, 24))
        d.ellipse([*Q(cx - 14, 99), *Q(cx + 14, 109)], fill=(226, 236, 232))
        ix = cx - sd * 5
        d.ellipse([*Q(ix - 7, 99), *Q(ix + 7, 110)], fill=(80, 190, 180)); d.ellipse([*Q(ix - 3.5, 101), *Q(ix + 3.5, 109)], fill=(14, 12, 16))
        d.ellipse([*Q(ix - 5, 101), *Q(ix - 2.5, 103.5)], fill=(255, 255, 255))
        d.rectangle([*Q(cx - 19, 88), *Q(cx + 19, 102.5)], fill=BODYC)                 # 上まぶた（目の 上半分を かくす）
        d.line([Q(cx - 17, 103), Q(cx + 17, 102.5)], fill=(20, 18, 24), width=int(2.4 * K))
    return im.filter(ImageFilter.GaussianBlur(1.2))
def cloak_img():   # 青地に 黄色い「＃」（タイル）
    W = 256; im = Image.new('RGB', (W, W), (62, 118, 188)); d = ImageDraw.Draw(im); rnd = random.Random(4)
    for (x, y) in [(60, 60), (190, 120), (90, 190), (220, 230), (150, 20)]:
        a = rnd.uniform(-.5, .5); L = 26; w = 9
        for (ox, oy, hor) in [(-8, 0, False), (8, 0, False), (0, -8, True), (0, 8, True)]:
            for wx in (-W, 0, W):
                for wy in (-W, 0, W):
                    cx, cy = x + wx + ox * math.cos(a) - oy * math.sin(a), y + wy + ox * math.sin(a) + oy * math.cos(a)
                    dx, dy = (math.cos(a), math.sin(a)) if hor else (-math.sin(a), math.cos(a))
                    d.line([(cx - dx * L, cy - dy * L), (cx + dx * L, cy + dy * L)], fill=(240, 196, 60), width=w)
    return im.filter(ImageFilter.GaussianBlur(.8))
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
M_BODY = mat('body', '#463a50', rough=.6)
M_FACE = mat('face', img=to_image('face', face_img()), rough=.6)
M_PINK = mat('pink', '#e8949a', rough=.55); M_PINK2 = mat('pink2', '#a85a64', rough=.6)
M_SCARF = mat('scarf', '#f2c230', rough=.7)
M_CLOAK = mat('cloak', img=to_image('cloak', cloak_img()), rough=.7)
M_LEG = mat('leg', '#2e2636', rough=.6)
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


def bm_obj(bm, name, material, bone, smooth=True):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); o = link(bpy.data.objects.new(name, me))
    o = add(o, material, bone)
    for pl in o.data.polygons: pl.use_smooth = smooth
    return o
# ================= 体：たまご形（上の 顔の部分だけ 見える）=================
EC, EH, EW, ED = Y(186), 113 * S, .585, .52
def body():
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=56, v_segments=36, radius=1.0); uv = bm.loops.layers.uv.new('UVMap')
    for v in bm.verts:
        t = v.co.z; k = 1 - .1 * max(0, t) ** 2           # 上は 少し すぼまる
        v.co = Vector((v.co.x * EW * k, v.co.y * ED * k, v.co.z * EH)) + P(0, EC, 0)
    for f in bm.faces:
        for l in f.loops:
            x, y = l.vert.co.x, l.vert.co.z
            l[uv].uv = ((x / S + CXP - FX0) / FW, 1 - ((GROUND - y / S) - FY0) / FH)
    o = bm_obj(bm, 'body', M_FACE, 'body'); o.data.materials.append(M_BODY)
    for pl in o.data.polygons:
        if pl.normal.y > -.35 or pl.center.z < Y(125): pl.material_index = 1   # 前の 顔の あたりだけ 絵
    return o
BODY_OBJ = body()
def front_z(py):   # 体の 前の 面の z
    t = (Y(py) - EC) / EH; return ED * math.sqrt(max(0, 1 - t * t)) * (1 - .1 * max(0, t) ** 2)
# ぶた鼻
zN = front_z(105)
sphere(M_PINK, 'body', (0, Y(105.5), zN + .0), (34 * S, 12.5 * S, .12))
for sd in (-1, 1): sphere(M_PINK2, 'body', (sd * .032, Y(105.5), zN + .055), (.026, .03, .02))
# 耳：外は むらさき・内は ピンク（ひらたい 円すい）
def ear(base, tip, w, th, material, bone='head', fwd=.0):
    b, t = Vector(base), Vector(tip); dvec = (t - b); L = dvec.length; dvec.normalize()
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=20, radius1=w, radius2=.002, depth=L)
    for v in bm.verts:
        v.co.y *= th                                      # ひらたく
        v.co.z += L / 2
        if v.co.y > 0: v.co.y *= .4                       # 前が わ（内がわ）を くぼませる かわりに うすく
    zax = dvec; xax = zax.cross(Vector((0, 0, 1))).normalized(); yax = zax.cross(xax).normalized()
    if yax.z < 0: yax = -yax; xax = -xax
    M = Matrix((xax, yax, zax)).transposed()
    for v in bm.verts:
        g = b + M @ v.co + Vector((0, 0, fwd))
        v.co = P(*g)
    return bm_obj(bm, 'ear', material, bone)
for sd in (-1, 1):
    base = (sd * 42 * S, Y(92), -.05); tip = (sd * 88 * S, Y(27), -.05)
    ear(base, tip, 19 * S, .38, M_BODY)
    ear((base[0] * .97, base[1] + .03, base[2]), (tip[0] * .95, tip[1] - .05, tip[2]), 14 * S, .25, M_PINK, fwd=.035)
# 首まき（黄色）：首の まわりの 輪から 下に ひろがり、前は V字に たれる
def band(y_top, r_top, r_bot, y_bot_f, material, bone, ns=64, nr=6, depth=.9, thick=.04, split=None):
    bm = bmesh.new(); uv = bm.loops.layers.uv.new('UVMap'); rings = []
    for i in range(nr + 1):
        t = i / nr; row = []
        for k in range(ns):
            a = k / ns * 2 * math.pi
            yb = y_bot_f(a); y = y_top + (yb - y_top) * t; r = r_top + (r_bot(a) if callable(r_bot) else r_bot - r_top) * (t if callable(r_bot) else t) if False else r_top + ((r_bot(a) if callable(r_bot) else r_bot) - r_top) * t
            row.append(bm.verts.new(P(math.sin(a) * r, y, math.cos(a) * r * depth)))
        rings.append(row)
    for i in range(nr):
        for k in range(ns):
            k2 = (k + 1) % ns
            if split is not None and k2 == 0: continue
            f = bm.faces.new((rings[i][k], rings[i][k2], rings[i + 1][k2], rings[i + 1][k]))
            for l, (kk, ii) in zip(f.loops, [(k, i), (k + 1, i), (k + 1, i + 1), (k, i + 1)]): l[uv].uv = (kk / ns * 4, 1 - ii / nr)
    return bm
bm = band(Y(119), .5, .66, lambda a: Y(160) - (Y(160) - Y(181)) * max(0, math.cos(a)) ** 4, M_SCARF, 'body', depth=.92, nr=10)
o = bm_obj(bm, 'scarf', M_SCARF, 'body'); o.modifiers.new('t', 'SOLIDIFY').thickness = .09
tube(M_SCARF, 'body', [(math.sin(a) * .64, Y(160) - (Y(160) - Y(181)) * max(0, math.cos(a)) ** 4, math.cos(a) * .64 * .92) for a in [j / 48 * 2 * math.pi for j in range(49)]], [.06] * 49, res=1)   # すその ふくらみ
tube(M_SCARF, 'body', [(math.sin(a) * .5, Y(119), math.cos(a) * .5 * .92) for a in [j / 40 * 2 * math.pi for j in range(41)]], [.04] * 41, res=1)
# マント：左右 2まい（左は arm.R・右は arm.L で 動く）。肩から 広がって、すそは ぎざぎざ。前は あいている
def cloak_half(sd):
    ns, nr = 40, 14; a0, a1 = (.07, math.pi + .03) if sd > 0 else (-math.pi - .03, -.07)
    bm = bmesh.new(); uv = bm.loops.layers.uv.new('UVMap'); rings = []
    for i in range(nr + 1):
        t = i / nr; row = []
        for k in range(ns + 1):
            a = a0 + (a1 - a0) * k / ns
            hem = Y(262) - (Y(262) - Y(305)) * abs(math.sin(a * 4.5)) ** .7     # ぎざぎざの すそ
            y = Y(150) + (hem - Y(150)) * t
            prof = math.sin(min(1, t * 1.25) * math.pi * .62) / math.sin(math.pi * .62)   # 肩 → まんなか で ひろがる
            r = .48 + .24 * prof - .03 * t * t + .018 * math.sin(a * 14) * t
            row.append(bm.verts.new(P(math.sin(a) * r, y, math.cos(a) * r * .92)))
        rings.append(row)
    for i in range(nr):
        for k in range(ns):
            f = bm.faces.new((rings[i][k], rings[i][k + 1], rings[i + 1][k + 1], rings[i + 1][k]))
            for l, (kk, ii) in zip(f.loops, [(k, i), (k + 1, i), (k + 1, i + 1), (k, i + 1)]): l[uv].uv = (kk / ns * 2.2, 1 - ii / nr * 1.6)
    o = bm_obj(bm, 'cloak', M_CLOAK, 'arm.' + ('L' if sd > 0 else 'R'))
    o.modifiers.new('t', 'SOLIDIFY').thickness = .03
    return o
for sd in (-1, 1): cloak_half(sd)
# 足（細い）
for sd, side in ((-1, 'R'), (1, 'L')):
    b = 'leg.' + side
    cylinder(M_LEG, b, (sd * .06, Y(280), 0), (sd * .07, Y(314), .02), .045, .035)
    sphere(M_LEG, b, (sd * .075, Y(315), .06), (.09, .05, .16))
# 手（マントの すその 内がわ。手を ひろげた ときに 見える）
for sd, side in ((-1, 'R'), (1, 'L')): sphere(M_LEG, 'arm.' + side, (sd * .66, Y(230), .1), (.1, .12, .1))
coil = [(0, .5, -.3)]
tail = [(0, .5, -.3), (0, .45, -.5), (0, .4, -.6), (0, .35, -.7)]
HIP = Y(280)

# ---------------- まとめて、骨を入れる ----------------
bpy.ops.object.select_all(action='DESELECT')
for o in PARTS: o.select_set(True)
bpy.context.view_layer.objects.active = BODY_OBJ; bpy.ops.object.join(); mesh = bpy.context.active_object; mesh.name = 'yofukashi'   # 頭を基準に（顔の写真の UV を のこす）
arm = bpy.data.armatures.new('yofukashi_rig'); rig = bpy.data.objects.new('rig', arm); bpy.context.scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode='EDIT')
def bone(n, h, t, parent=None):
    b = arm.edit_bones.new(n); b.head = P(*h); b.tail = P(*t); b.roll = 0
    if parent: b.parent = arm.edit_bones[parent]
bone('coil', (0, .22, 0), (0, .5, 0))   # 腰（根っこ）
bone('body', (0, .52, 0), (0, 1.5, 0), 'coil')
bone('head', (0, Y(95), 0), (0, Y(30), 0), 'body')   # 耳
for s, side in ((-1, 'R'), (1, 'L')):
    bone('arm.' + side, (s * .3, Y(125), 0), (s * .62, Y(260), .05), 'body')   # 肩から 下むき：マントの 左右を ひらひら
    bone('leg.' + side, (s * .06, HIP, 0), (s * .07, .0, .02), 'coil')
    bone('fist.' + side, (s * .66, Y(230), .1), (s * .66, Y(260), .1), 'arm.' + side)   # 手の位置（戦闘のエフェクト用）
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
rig.scale = (1.0, 1.0, 1.0)            # 高さ（耳の先まで）約1.9          # 高さ 約2.1（ほかの隊員 約1.8 より ひとまわり大きい）

n = len(mesh.data.vertices)
bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', export_animation_mode='ACTIONS', export_force_sampling=True,
                          export_apply=True, export_yup=True, export_skins=True, export_def_bones=False)
bpy.ops.wm.save_as_mainfile(filepath=out.replace('.glb', '.blend'))
print('wrote', out, n, 'verts')



