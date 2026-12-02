# 島犬隊の 初期キャラ「シマさん」：もらった動かないモデル（models/src/shima_static.glb：色なし・30万頂点のひとかたまり）に骨を入れて、
# 戦闘（debug-battle.html）で使う アニメ 26 こ（インポニャン・アオビと 同じ 名前）をつけた glb を書き出す。
#   使い方：python tools/blender/shima_build.py models/shima.glb   （pip の bpy でも、Blender の Python でもよい）
# ・形はもらったモデルのまま。ブラウザで軽く動くように、頂点を 約2割 に減らす（見た目はほぼ同じ）
# ・大きさは インポニャンとそろえて 1.05 倍（背の高さ 約 1.8）。前は −Y
# ・手は胸の前で風呂敷の結び目をにぎった形で体とつながっているので、腕の骨はなし（腕は体といっしょに動く）
# ・ひとかたまりのメッシュなので、場所で骨をきめる（さかいめは なめらかにまぜる）
#     頭：z .82 → .92 で 体 → 頭　　足：z .26 → .16 で 体 → 足（左右は x、またの真ん中は 体 のまま）
#     しっぽ：背中がわ（y > .14）の低いところ（z .24 → .19 で 体 → しっぽ）
import bpy, sys, os, math
from mathutils import Vector, Matrix
D = math.radians
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..', '..')
out = sys.argv[-1] if sys.argv[-1].endswith('.glb') else os.path.join(ROOT, 'models', 'shima.glb')
S = 1.05
DECIMATE = .2

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=os.path.join(ROOT, 'models', 'src', 'shima_static.glb'))
mesh = [o for o in bpy.data.objects if o.type == 'MESH'][0]
for o in list(bpy.data.objects):
    if o is not mesh: bpy.data.objects.remove(o)
mesh.data.transform(mesh.matrix_world); mesh.matrix_world.identity(); mesh.data.transform(Matrix.Scale(S, 4))
mesh.name = 'shima'
# 頂点をへらす
bpy.context.view_layer.objects.active = mesh; mesh.select_set(True)
dm = mesh.modifiers.new('dec', 'DECIMATE'); dm.ratio = DECIMATE
bpy.ops.object.modifier_apply(modifier='dec')
for p in mesh.data.polygons: p.use_smooth = True
# 色：もらったモデルは色なし（灰色）なので、場所で ぬりわける（顔の絵 FACES.SHIMA に あわせる）
#   かみ：紺・はだ：うすだいだい・からだ（手足）：白・風呂敷（かた〜背中の つつみ）：緑
def colmat(name, hexs, rough=.75, emit=0.):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']; c = tuple(int(hexs[i:i + 2], 16) / 255 for i in (1, 3, 5))
    c = tuple(x ** 2.2 for x in c) + (1,)
    b.inputs['Base Color'].default_value = c; b.inputs['Roughness'].default_value = rough; b.inputs['Metallic'].default_value = 0
    if emit: b.inputs['Emission Color'].default_value = c; b.inputs['Emission Strength'].default_value = emit
    return m
MATS = [colmat('shima_body', '#f2ece0'), colmat('shima_skin', '#f0b48a'), colmat('shima_hair', '#1c2130', .55), colmat('shima_cloth', '#587a28')]
mesh.data.materials.clear()
for m in MATS: mesh.data.materials.append(m)
for pl in mesh.data.polygons:
    x, y, z = (c / S for c in pl.center)
    if z > .9 or (z > .8 and y < -.16 and abs(x) < .2):      # 頭（あごは 少し 下まで）
        hair = z > 1.47 or y > .04 or (z > 1.32 and y > -.22) or (abs(x) > .27 and z > 1.2 and y > -.3)
        pl.material_index = 2 if hair else 1
    elif z > .7:    # かたの 風呂敷（前で 結んだ ところを 手で にぎっている）
        hand = y < -.24 and z < .74 and abs(x) < .22
        pl.material_index = 0 if hand else 3
    else:
        pack = y > .17 and z > .22      # 背中の つつみ
        hand = y < -.24 and z > .55 and abs(x) < .22
        pl.material_index = 3 if pack and not hand else 0
# ---- 設定画（models/src/shima_sheet.png）の かざり：体の 表面に レイを とばして はりつける ----
#   光る 目・額の 青い 火の もよう（角のような もよう）・ほおの 赤い うず・おなかの 水色の うず・こしの 赤い うず
#   マントの うすい 緑の うず・しっぽ（青い 火の 形）
import bmesh
from mathutils.bvhtree import BVHTree
dg = bpy.context.evaluated_depsgraph_get(); BVH = BVHTree.FromObject(mesh, dg)
EXTRA = []
def lnk(o): bpy.context.scene.collection.objects.link(o); EXTRA.append(o); return o
def hit(p, d):   # p から d の 向きに とばして 当たった ところ（なければ None）
    r = BVH.ray_cast(p, d.normalized(), 6)
    return (r[0], r[1]) if r[0] is not None else (None, None)
def frame(az):   # az：前（−Y）から 横への 角度（度）。とばす 向き d と、面の 横・上の 向き
    a = math.radians(az); d = Vector((-math.sin(a), math.cos(a), 0)); return d, Vector((math.cos(a), math.sin(a), 0)), Vector((0, 0, 1))
def on_surf(cx, cz, az, u, v, off=.006):   # (cx, cz) を 中心に (u, v) ずらした 点を 体の 表面へ（もとの 単位）
    d, tu, tv = frame(az); a = math.radians(az)
    c = Vector((math.sin(a) * cx if False else cx, 0, cz))
    p0 = Vector((cx * S, 0, cz * S)) + (tu * u + tv * v) * S - d * 3
    h, n = hit(p0, d)
    return (h + n * off * S) if h is not None else None
def tube(name, m, pts, r, taper=None):
    pts = [p for p in pts if p is not None]
    if len(pts) < 2: return
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = r * S; cu.bevel_resolution = 3; cu.use_fill_caps = True
    sp = cu.splines.new('POLY'); sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts): sp.points[i].co = (*p, 1); sp.points[i].radius = taper(i / (len(pts) - 1)) if taper else 1
    o = lnk(bpy.data.objects.new(name, cu)); cu.materials.append(m)
def spiral(turns, r1, n=48, start=0., cw=1, r0=.004):
    return [((r0 + (r1 - r0) * i / n) * math.cos(start + cw * turns * math.tau * i / n), (r0 + (r1 - r0) * i / n) * math.sin(start + cw * turns * math.tau * i / n)) for i in range(n + 1)]
def swirl(name, m, cx, cz, az, size, r=.009, turns=2.0, cw=1, tail=None):
    pts = spiral(turns, size, 50, 0, cw) + (tail or [])
    tube(name, m, [on_surf(cx, cz, az, u, v) for u, v in pts], r, taper=lambda t: .6 + .4 * math.sin(min(1, t * 1.3) * math.pi * .5))
def patch(name, m, cx, cz, az, rx, rz, off=.004, n=14):   # 体に そった まるい 板（おなかの 水色 など）
    bm = bmesh.new(); ring = []
    ctr = on_surf(cx, cz, az, 0, 0, off)
    for i in range(n * 2):
        a = i / (n * 2) * math.tau; ring.append(on_surf(cx, cz, az, math.cos(a) * rx, math.sin(a) * rz, off))
    if ctr is None or any(p is None for p in ring): bm.free(); return
    vc = bm.verts.new(ctr); vs = [bm.verts.new(p) for p in ring]
    # 中の 輪も 足して 曲面に そわせる
    inner = [on_surf(cx, cz, az, math.cos(i / (n * 2) * math.tau) * rx * .55, math.sin(i / (n * 2) * math.tau) * rz * .55, off) for i in range(n * 2)]
    vi = [bm.verts.new(p) for p in inner]
    for i in range(n * 2):
        j = (i + 1) % (n * 2)
        bm.faces.new((vc, vi[i], vi[j])); bm.faces.new((vi[i], vs[i], vs[j], vi[j]))
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); me.materials.append(m)
    for p in me.polygons: p.use_smooth = True
    lnk(bpy.data.objects.new(name, me))
def blob(name, m, pts_r, seg=10):   # 点と 半径の 列で 作る ふくらんだ 形（火・しっぽ）
    bm = bmesh.new(); rings = []
    for (p, r) in pts_r:
        rings.append([bm.verts.new(p + Vector((math.cos(a) * r, math.sin(a) * r * .55, 0)) if False else p + Vector((math.cos(a) * r, 0, math.sin(a) * r))) for a in [i / seg * math.tau for i in range(seg)]])
    return bm, rings
M_EYE = colmat('shima_eye', '#d4f6ff', .3, 6.0)
M_FIRE = colmat('shima_fire', '#7fd0f4', .4, 1.4)
M_FIRE2 = colmat('shima_fire_line', '#2f8fd0', .4, .8)
M_RED = colmat('shima_red', '#d8342c', .55)
M_BELLY = colmat('shima_belly', '#8cc6ec', .6)
M_BELLY2 = colmat('shima_belly_line', '#3a86c8', .6)
M_CAPE2 = colmat('shima_cape_line', '#bcd48a', .7)
M_TAIL = colmat('shima_tail', '#2f7fc8', .5, .25)
# 光る 目（細い 横長。左右）
for sx in (1, -1):
    p = on_surf(sx * .118, 1.27, 0, 0, 0, .004)
    if p is None: continue
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=8, radius=1)
    for v in bm.verts: v.co = Vector((v.co.x * .062 * S, v.co.y * .02 * S, v.co.z * .016 * S)) + p
    me = bpy.data.meshes.new('eye'); bm.to_mesh(me); bm.free(); me.materials.append(M_EYE); lnk(bpy.data.objects.new('eye', me))
# 額の 青い 火（しずく形で 先が くるんと。中に こい 青の うず）
for sx in (1, -1):
    base = on_surf(sx * .105, 1.315, 0, 0, 0, .004)
    if base is None: continue
    n0 = Vector((0, -1, .15)).normalized()
    pr = []
    for i in range(9):
        t = i / 8; r = .062 * math.sin(math.pi * min(1, (t + .12) * .95)) ** .8 * (1 - t * .55)
        p = base + Vector((sx * -.04 * t * t, -.012 * math.sin(t * math.pi), .2 * t)) * S
        pr.append((p, r * S))
    bm = bmesh.new(); seg = 14; rings = []
    for p, r in pr:
        rings.append([bm.verts.new(p + Vector((math.cos(a) * r, -abs(math.sin(a)) * r * .35 - .002, math.sin(a) * r * .25))) for a in [i / seg * math.tau for i in range(seg)]])
    for a_, b_ in zip(rings, rings[1:]):
        for i in range(seg): bm.faces.new((a_[i], a_[(i + 1) % seg], b_[(i + 1) % seg], b_[i]))
    bm.faces.new(list(reversed(rings[0]))); tip = bm.verts.new(pr[-1][0] + Vector((sx * -.035, -.004, .04)) * S)
    for i in range(seg): bm.faces.new((rings[-1][i], rings[-1][(i + 1) % seg], tip))
    me = bpy.data.meshes.new('flame'); bm.to_mesh(me); bm.free(); me.materials.append(M_FIRE)
    for pl in me.polygons: pl.use_smooth = True
    lnk(bpy.data.objects.new('flame', me))
    c = base + Vector((0, -.03, .06)) * S
    tube('flame_line', M_FIRE2, [c + Vector((x, 0, z)) * S for x, z in spiral(1.5, .028, 34, 0, sx)], .006)
# ほおの 赤い うず
for sx in (1, -1): swirl('cheek', M_RED, sx * .15, 1.15, sx * 12, .038, .0072, 2.0, sx)
# おなかの 水色の うず（板 ＋ こい 青の うず）
patch('belly', M_BELLY, 0, .43, 0, .14, .12)
swirl('belly_line', M_BELLY2, 0, .43, 0, .09, .008, 2.2, 1)
# こしの 赤い うず（左右）
for sx in (1, -1): swirl('hip', M_RED, sx * .23, .3, sx * 22, .055, .009, 2.0, sx)
# マントの うすい 緑の うず（せなかと かた）
for (cx, cz, az, sz) in [(0, .55, 180, .07), (-.16, .66, 180, .06), (.16, .66, 180, .06), (-.13, .42, 180, .065), (.14, .44, 180, .06), (0, .3, 180, .05), (.27, .55, 130, .05), (-.27, .55, -130, .05), (.24, .76, 60, .04), (-.24, .76, -60, .04)]:
    swirl('cape', M_CAPE2, cx, cz, az, sz, .007, 1.8, 1 if cx >= 0 else -1, tail=[(sz * 1.2, -sz * .3)])
# しっぽ：青い 火の 形（またの うしろから 下へ、先が 上に くるん）
pr = []
for i in range(11):
    t = i / 10; r = .055 * (math.sin(math.pi * min(1, t * 1.15)) ** .7) * (1 - t * .5) + .004
    pr.append((Vector((math.sin(t * 2.2) * .03, .17 + .1 * t, .2 - .14 * t + .1 * t * t * t)) * S, r * S))
bm = bmesh.new(); seg = 12; rings = []
for p, r in pr:
    rings.append([bm.verts.new(p + Vector((math.cos(a) * r, 0, math.sin(a) * r))) for a in [i / seg * math.tau for i in range(seg)]])
for a_, b_ in zip(rings, rings[1:]):
    for i in range(seg): bm.faces.new((a_[i], a_[(i + 1) % seg], b_[(i + 1) % seg], b_[i]))
bm.faces.new(list(reversed(rings[0]))); tip = bm.verts.new(pr[-1][0] + Vector((0, .02, .04)) * S)
for i in range(seg): bm.faces.new((rings[-1][i], rings[-1][(i + 1) % seg], tip))
me = bpy.data.meshes.new('tail'); bm.to_mesh(me); bm.free(); me.materials.append(M_TAIL)
for pl in me.polygons: pl.use_smooth = True
lnk(bpy.data.objects.new('tail', me))
# まとめる（曲線は メッシュに してから）
bpy.ops.object.select_all(action='DESELECT')
for o in EXTRA:
    if o.type == 'CURVE':
        bpy.context.view_layer.objects.active = o; o.select_set(True); bpy.ops.object.convert(target='MESH'); o.select_set(False)
EXTRA = [o for o in bpy.context.scene.objects if o.name.split('.')[0] in ('eye', 'flame', 'flame_line', 'cheek', 'belly', 'belly_line', 'hip', 'cape', 'tail')]
for o in EXTRA + [mesh]: o.select_set(True)
bpy.context.view_layer.objects.active = mesh; bpy.ops.object.join(); mesh = bpy.context.view_layer.objects.active; mesh.name = 'shima'

# ---- 骨 ----
P = lambda x, y, z: Vector((x * S, y * S, z * S))
arm = bpy.data.armatures.new('shima_rig'); rig = bpy.data.objects.new('rig', arm); bpy.context.scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode='EDIT')
def bone(n, h, t, parent=None):
    b = arm.edit_bones.new(n); b.head = h; b.tail = t; b.roll = 0
    if parent: b.parent = arm.edit_bones[parent]
bone('body', P(0, 0, .24), P(0, 0, .86))
bone('head', P(0, 0, .86), P(0, 0, 1.6), 'body')
for s, side in ((1, 'L'), (-1, 'R')):
    bone('leg.' + side, P(s * .2, 0, .25), P(s * .26, -.02, .02), 'body')
bone('tail', P(0, .16, .22), P(0, .36, .14), 'body')
# 手の位置（戦闘のエフェクト用。重みは なし）：胸の前で 風呂敷の結び目を にぎっている
for s, side in ((1, 'L'), (-1, 'R')):
    bone('fist.' + side, P(s * .08, -.2, .62), P(s * .08, -.2, .5), 'body')
bpy.ops.object.mode_set(mode='OBJECT')

# ---- 場所で骨をきめる ----
sm = lambda t: (lambda c: c * c * (3 - 2 * c))(min(1, max(0, t)))
G = {n: mesh.vertex_groups.new(name=n) for n in ('body', 'head', 'leg.L', 'leg.R', 'tail')}
for v in mesh.data.vertices:
    x, y, z = (c / S for c in v.co)
    w = {}
    h = sm((z - .82) / .10)                                   # 頭
    leg = sm((.26 - z) / .10) * sm((abs(x) - .05) / .06)       # 足（またの真ん中は 体）
    tl = sm((.24 - z) / .05) * sm((y - .14) / .05) * (1 - sm((abs(x) - .1) / .04))   # しっぽ
    leg *= (1 - tl)
    w['head'] = h; w['leg.L' if x >= 0 else 'leg.R'] = leg; w['tail'] = tl
    w['body'] = max(0, 1 - h - leg - tl)
    for n, k in w.items():
        if k > 1e-3: G[n].add([v.index], k, 'REPLACE')
mesh.parent = rig
mesh.modifiers.new('rig', 'ARMATURE').object = rig

# ---- アニメ ----
#  骨の向き：足は X＋で後ろ、X−で前。体（body）は X＋で前にかたむく、Y でひねる、Z で横にかたむく
PB = rig.pose.bones
for p in PB: p.rotation_mode = 'XYZ'
def pose(frame, rot=None, loc=None):
    for p in PB: p.rotation_euler = (0, 0, 0); p.location = (0, 0, 0)
    for n, r in (rot or {}).items(): PB[n].rotation_euler = tuple(D(v) for v in r)
    for n, l in (loc or {}).items(): PB[n].location = tuple(v * S for v in l)
    for p in PB: p.keyframe_insert('rotation_euler', frame=frame); p.keyframe_insert('location', frame=frame)
def action(name, keys):
    rig.animation_data_create(); act = bpy.data.actions.new(name); rig.animation_data.action = act
    for f, kw in keys: pose(f, **kw)
    act.use_fake_user = True
def cyc(n, f): return [(round(i * n / 4), f(i)) for i in range(5)]
action('idle', cyc(48, lambda i: dict(rot={'head': (0, [0, 4, 0, -4, 0][i], [0, 2, 0, -2, 0][i]), 'tail': (0, 0, [0, 12, 0, -12, 0][i])},
                                      loc={'body': (0, [0, -.012, 0, -.012, 0][i], 0)})))
def walk(i, a=26, bob=.025, lean=0, sway=4):
    s = [1, 0, -1, 0, 1][i]
    return dict(rot={'leg.L': (a * s, 0, 0), 'leg.R': (-a * s, 0, 0), 'body': (lean, 6 * s, -sway * s), 'head': (-lean * .6, -4 * s, sway * .6 * s),
                     'tail': (0, 0, 15 * s)},
                loc={'body': (0, [0, 1, 0, 1, 0][i] * bob, 0)})
action('walk', cyc(24, lambda i: walk(i)))                       # ちょこちょこ、左右にゆれて歩く
action('run', cyc(16, lambda i: walk(i, 40, .05, 12, 6)))
action('jump', [
    (0, dict(rot={'leg.L': (-28, 0, 0), 'leg.R': (-28, 0, 0), 'body': (14, 0, 0), 'head': (-8, 0, 0)}, loc={'body': (0, -.05, 0)})),
    (4, dict(rot={'leg.L': (14, 0, 0), 'leg.R': (14, 0, 0), 'body': (-8, 0, 0), 'head': (-6, 0, 0), 'tail': (-20, 0, 0)})),
    (12, dict(rot={'leg.L': (-40, 0, 0), 'leg.R': (-40, 0, 0), 'body': (6, 0, 0)})),
])
action('fall', [(0, dict(rot={'leg.L': (18, 0, 0), 'leg.R': (-10, 0, 0), 'head': (-10, 0, 0), 'tail': (-25, 0, 10)})),
                (8, dict(rot={'leg.L': (-10, 0, 0), 'leg.R': (18, 0, 0), 'head': (-10, 0, 0), 'tail': (-25, 0, -10)})),
                (16, dict(rot={'leg.L': (18, 0, 0), 'leg.R': (-10, 0, 0), 'head': (-10, 0, 0), 'tail': (-25, 0, 10)}))])
# 攻撃1：手がふさがっているので、ずつき（のけぞってためて、前にどーん）
action('attack', [
    (0, dict(rot={})),
    (5, dict(rot={'body': (-14, 0, 0), 'head': (-12, 0, 0), 'leg.L': (-8, 0, 0), 'tail': (0, 0, -15)}, loc={'body': (0, 0, .03)})),
    (9, dict(rot={'body': (26, 0, 0), 'head': (16, 0, 0), 'leg.L': (-24, 0, 0), 'leg.R': (16, 0, 0), 'tail': (-15, 0, 15)}, loc={'body': (0, 0, -.06)})),
    (14, dict(rot={'body': (14, 0, 0), 'head': (8, 0, 0)})),
    (20, dict(rot={})),
])
# 攻撃2：風呂敷ごと くるっと1回転
action('attack2', [
    (0, dict(rot={})),
    (3, dict(rot={'body': (8, 0, 0)}, loc={'body': (0, -.03, 0)})),
    (8, dict(rot={'body': (0, 180, 0), 'tail': (-20, 0, 20)}, loc={'body': (0, .05, 0)})),
    (13, dict(rot={'body': (0, 360, 0), 'tail': (-20, 0, 20)})),
    (20, dict(rot={})),
])

# ---- 戦闘用の 動き（インポニャンと 同じ 名前の 26 こ）。手は 結び目を にぎったままなので、体・頭・足・しっぽで 動く ----
def W(i, a, bob, lean, sway): return walk(i, a, bob, lean, sway)
action('dash', cyc(12, lambda i: walk(i, 22, .04, 24, 6)))
# 通常攻撃 3 だん：ずつき → 風呂敷で 横なぐり → とびあがって ずしん
action('atk1', [(0, dict()), (4, dict(rot={'body': (-12, -10, 0), 'head': (-10, 0, 0)})),
                (8, dict(rot={'body': (24, 12, 0), 'head': (14, 0, 0), 'leg.L': (-22, 0, 0), 'leg.R': (14, 0, 0)}, loc={'body': (0, 0, .06)})),
                (18, dict())])
action('atk2', [(0, dict()), (4, dict(rot={'body': (-4, 40, 0), 'tail': (0, 0, -20)})),
                (9, dict(rot={'body': (10, -50, 0), 'head': (0, -10, 0), 'tail': (0, 0, 25)}, loc={'body': (0, 0, .05)})),
                (19, dict())])
action('atk3', [(0, dict()), (6, dict(rot={'body': (-14, 0, 0), 'head': (-10, 0, 0), 'leg.L': (-30, 0, 0), 'leg.R': (-30, 0, 0)}, loc={'body': (0, .35, 0)})),
                (11, dict(rot={'body': (26, 0, 0), 'head': (10, 0, 0), 'leg.L': (-20, 0, 0), 'leg.R': (-20, 0, 0)}, loc={'body': (0, -.06, .04)})),
                (14, dict(rot={'body': (22, 0, 0)}, loc={'body': (0, -.05, .04)})), (26, dict())])
action('charge_start', [(0, dict()), (6, dict(rot={'body': (-10, -25, 0), 'head': (-6, 10, 0), 'leg.L': (-14, 0, 0), 'leg.R': (12, 0, 0)}, loc={'body': (0, -.05, 0)}))])
CHG = lambda k: dict(rot={'body': (-10, -25 + 4 * k, 0), 'head': (-6, 10, 0), 'leg.L': (-14, 0, 0), 'leg.R': (12, 0, 0), 'tail': (0, 0, 18 * k)}, loc={'body': (0, -.05 + .015 * k, 0)})
action('charge_loop', [(0, CHG(0)), (5, CHG(1)), (10, CHG(0))])
action('charge_atk', [(0, dict(rot={'body': (28, 20, 0), 'head': (16, 0, 0), 'leg.L': (-26, 0, 0), 'leg.R': (18, 0, 0)}, loc={'body': (0, 0, .1)})),
                      (10, dict(rot={'body': (26, 20, 0), 'head': (14, 0, 0)}, loc={'body': (0, 0, .08)})), (16, dict())])
action('fire', [(0, dict()), (4, dict(rot={'body': (-10, 0, 0), 'head': (-14, 0, 0)})), (7, dict(rot={'body': (12, 0, 0), 'head': (10, 0, 0)})), (14, dict())])
action('fire_charge', [(0, dict(rot={'body': (-8, 0, 0), 'head': (-12, 0, 0)})), (6, dict(rot={'body': (-10, 0, 0), 'head': (-16, 0, 0), 'tail': (0, 0, 15)})),
                       (12, dict(rot={'body': (-8, 0, 0), 'head': (-12, 0, 0)}))])
# 必殺：その場で 2回転して 高く とびあがり、うずまき大砲を どーん
action('special', [(0, dict()), (6, dict(rot={'body': (0, 360, 0), 'tail': (-20, 0, 20)}, loc={'body': (0, .1, 0)})),
                   (12, dict(rot={'body': (-14, 720, 0), 'head': (-14, 0, 0), 'leg.L': (-30, 0, 0), 'leg.R': (-30, 0, 0)}, loc={'body': (0, .5, 0)})),
                   (18, dict(rot={'body': (-16, 720, 0), 'head': (-16, 0, 0)}, loc={'body': (0, .55, 0)})),
                   (23, dict(rot={'body': (24, 720, 0), 'head': (10, 0, 0)}, loc={'body': (0, -.06, 0)})),
                   (27, dict(rot={'body': (22, 720, 0)}, loc={'body': (0, -.05, 0)})), (36, dict(rot={'body': (0, 720, 0)}))])
action('power', [(0, dict()), (6, dict(rot={'body': (-12, 0, 0), 'head': (-18, 0, 0), 'tail': (-30, 0, 0)}, loc={'body': (0, .05, 0)})), (20, dict())])
action('dodge_f', [(0, dict()), (4, dict(rot={'body': (30, 0, 0), 'head': (10, 0, 0), 'leg.L': (30, 0, 0), 'leg.R': (30, 0, 0)}, loc={'body': (0, -.06, .2)})), (12, dict())])
action('dodge_b', [(0, dict()), (4, dict(rot={'body': (-16, 0, 0), 'leg.L': (-20, 0, 0), 'leg.R': (-20, 0, 0)}, loc={'body': (0, .04, -.2)})), (12, dict())])
action('dmg_light', [(0, dict()), (3, dict(rot={'body': (-14, 8, 0), 'head': (-14, 0, 0), 'tail': (20, 0, 0)})), (10, dict())])
action('dmg_heavy', [(0, dict()), (4, dict(rot={'body': (-28, 0, 0), 'head': (-20, 0, 0), 'leg.L': (-14, 0, 0), 'leg.R': (-14, 0, 0), 'tail': (25, 0, 0)})), (16, dict())])
action('knockback', [(0, dict()), (4, dict(rot={'body': (-34, 0, 0), 'head': (-20, 0, 0), 'leg.L': (-30, 0, 0), 'leg.R': (-20, 0, 0)}, loc={'body': (0, .2, -.3)})),
                     (14, dict(rot={'body': (-10, 0, 0)})), (20, dict())])
DOWN = dict(rot={'body': (-80, 0, 0), 'head': (-12, 0, 0), 'leg.L': (-20, 0, 8), 'leg.R': (-20, 0, -8), 'tail': (30, 0, 0)}, loc={'body': (0, -.12, -.1)})
action('down', [(0, dict()), (8, DOWN), (16, DOWN)])
action('dead', [(0, DOWN), (16, DOWN)])
action('getup', [(0, DOWN), (10, dict(rot={'body': (-24, 0, 0), 'leg.L': (-10, 0, 0), 'leg.R': (-10, 0, 0)})), (18, dict())])
rig.animation_data.action = bpy.data.actions['idle']

bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', export_animation_mode='ACTIONS', export_force_sampling=True,
                          export_apply=True, export_yup=True, export_skins=True, export_def_bones=False)
bpy.ops.wm.save_as_mainfile(filepath=out.replace('.glb', '.blend'))
print('wrote', out)
