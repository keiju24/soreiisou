# 新キャラ「オケゾウ」（仮の名前）：もらったキャラクター設定画（models/src/okezou_sheet.png）から作る 3D モデル（タンク）
#   使い方：python tools/blender/okezou_build.py models/okezou.glb   （pip の bpy でも、Blender の Python でもよい）
# ・クリーム色の 下すぼまりの おけ（たる）が 体。顔は 設定画の 正面図から 切りぬいて はる
# ・こん色の ふた（ふちは 竹のような 区切り）、下に こん地に 白い ひし形の 帯
# ・こん色の 半ズボン、はだ色の 細い 手足、ぞうり。両手は 手のひらを 前に 向けて 上げている
# ・骨：coil（腰・根っこ） body head（ふた） arm.L arm.R fist.L fist.R leg.L leg.R tail1.L tail2.L（しっぽの骨は 形なし）
# ・前は Blender の −Y（ゲームの +Z）。背の高さ 約 1.9
import bpy, bmesh, sys, os, math, random
import numpy as np
from mathutils import Vector, Matrix
from PIL import Image, ImageDraw, ImageFilter
D = math.radians
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
out = sys.argv[-1] if sys.argv[-1].endswith('.glb') else os.path.join(ROOT, 'models', 'okezou.glb')
bpy.ops.wm.read_factory_settings(use_empty=True)
random.seed(5)
def P(x, y, z): return Vector((x, -z, y))          # ゲームの座標（x 右・y 上・z 前）→ Blender
def to_image(name, pil):
    pil = pil.convert('RGBA'); w, h = pil.size
    a = np.asarray(pil, dtype=np.float32)[::-1] / 255.0
    img = bpy.data.images.new(name, w, h, alpha=True); img.pixels.foreach_set(a.ravel()); img.file_format = 'PNG'; img.pack(); return img
# ---------------- 設定画（正面）の はかり ----------------
SHEET = Image.open(os.path.join(ROOT, 'models', 'src', 'okezou_sheet.png')).convert('RGB')
S = 1.9 / 236                  # 設定画の 1px → ゲームの長さ（全身 236px → 約 1.9）
GROUND, CXP = 268, 160         # 設定画の 地面の y・体の まん中の x
def Y(py): return (GROUND - py) * S
FX0, FY0, FW, FH = 62, 73, 196, 117          # 顔の絵を 切りぬく はんい（おけの 前の 面）
def face_img(): return SHEET.crop((FX0, FY0, FX0 + FW, FY0 + FH)).resize((FW * 5, FH * 5), Image.LANCZOS)
def band_img():   # こん地に 白い ひし形（1くりかえし分。まわりに 12 回 ならべる）
    W, H = 256, 160; im = Image.new('RGB', (W, H), (36, 44, 72)); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 14], fill=(240, 236, 224)); d.rectangle([0, H - 12, W, H], fill=(240, 236, 224))
    for x0 in (-W, 0, W):
        d.line([(x0, 14), (x0 + W / 2, H - 12), (x0 + W, 14)], fill=(240, 236, 224), width=18)
        d.line([(x0, H - 12), (x0 + W / 2, 14), (x0 + W, H - 12)], fill=(240, 236, 224), width=18)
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
M_CREAM = mat('cream', '#efe8d6', rough=.5)
M_FACE = mat('face', img=to_image('face', face_img()), rough=.5)
M_BAND = mat('band', img=to_image('band', band_img()), rough=.7)
M_LID = mat('lid', '#3d4f7c', rough=.55); M_LID2 = mat('lid2', '#2f3e66', rough=.55)
M_PANTS = mat('pants', '#23283a', rough=.75)
M_TAN = mat('tan', '#e3b878', rough=.65)
M_SOLE = mat('sole', '#7a5530', rough=.8); M_STRAP = mat('strap', '#2a3150', rough=.7)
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



# ================= 体：おけ（下すぼまり）=================
R_TOP, R_BOT, DEP = 94 * S, 82 * S, .9         # 上・下の 半径、おくゆきの わりあい
Y_TOP, Y_BOT = Y(73), Y(187)
def tub(y0, y1, r0, r1, material, uvmode, bone='body', ns=64, nr=12, cap=False):
    bm = bmesh.new(); uv = bm.loops.layers.uv.new('UVMap'); rings = []
    for i in range(nr + 1):
        t = i / nr; y = y0 + (y1 - y0) * t; r = r0 + (r1 - r0) * t
        rings.append([bm.verts.new(P(math.sin(k / ns * 2 * math.pi) * r, y, math.cos(k / ns * 2 * math.pi) * r * DEP)) for k in range(ns)])
    faces = []
    for i in range(nr):
        for k in range(ns):
            k2 = (k + 1) % ns
            f = bm.faces.new((rings[i][k], rings[i][k2], rings[i + 1][k2], rings[i + 1][k])); faces.append((f, i, k))
    for f, i, k in faces:
        for l in f.loops:
            co = l.vert.co; x, y = co.x, co.z
            if uvmode == 'face':
                l[uv].uv = ((x / S + CXP - FX0) / FW, 1 - ((GROUND - y / S) - FY0) / FH)
            else:   # 帯：まわりに 12 回
                kk = k + (1 if l.vert in (f.verts[1], f.verts[2]) else 0)
                l[uv].uv = (kk / ns * 12, (y - y0) / (y1 - y0))
    if cap:
        bmesh.ops.contextual_create(bm, geom=rings[0])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new('tub'); bm.to_mesh(me); bm.free(); o = link(bpy.data.objects.new('tub', me))
    o = add(o, material, bone)
    return o
BODY_OBJ = tub(Y_BOT, Y_TOP, R_BOT, R_TOP, M_FACE, 'face')
BODY_OBJ.data.materials.append(M_CREAM)
for pl in BODY_OBJ.data.polygons:                # 前を むいた 面だけ 顔、ほかは クリーム色
    if pl.normal.y > -.3: pl.material_index = 1
for pl in BODY_OBJ.data.polygons: pl.use_smooth = True
# 帯（こん地に 白い ひし形）とその下の 底
tub(Y(215), Y(187), 78 * S, 82.5 * S, M_BAND, 'band', bone='body', cap=True)
cylinder(M_PANTS, 'coil', (0, Y(212), 0), (0, Y(226), 0), 74 * S, 62 * S)
# ================= ふた（こん色・ふちは 竹のような 区切り）=================
RL = 106 * S
for k in range(30):
    a = k / 30 * 2 * math.pi
    c = (math.sin(a) * RL * .97, (Y(77) + Y(50)) / 2, math.cos(a) * RL * .97 * DEP)
    box(M_LID if k % 2 else M_LID2, 'head', c, (2 * math.pi * RL / 30 * 1.02, Y(50) - Y(77), .1), rot=(0, math.degrees(a), 0))
for i, (y, r) in enumerate([(Y(78), RL * .99), (Y(51), RL * 1.0)]):     # 上下の ふち
    pts = [(math.sin(a) * r, y, math.cos(a) * r * DEP) for a in [j / 40 * 2 * math.pi for j in range(41)]]
    tube(M_LID2, 'head', pts, [.035] * 41, res=1)
sphere(M_LID, 'head', (0, Y(52), 0), (RL * 1.9, .2, RL * 1.9 * DEP))           # ふたの 上の ふくらみ
sphere(M_LID2, 'head', (0, Y(46), 0), (RL * 1.5, .1, RL * 1.5 * DEP))
# ================= 半ズボン と 足（ぞうり）=================
for sd, side in ((-1, 'R'), (1, 'L')):
    b = 'leg.' + side; x0 = sd * 36 * S
    cylinder(M_PANTS, b, (x0 * .9, Y(205), 0), (x0, Y(234), 0), .16, .15)
    cylinder(M_PANTS, b, (x0, Y(232), 0), (x0, Y(235), 0), .15)
    cylinder(M_TAN, b, (x0, Y(233), 0), (x0, Y(256), .01), .07, .065)
    sphere(M_TAN, b, (x0, Y(259), .05), (.16, .08, .22))
    for i in range(5): sphere(M_TAN, b, (x0 + (-.05 + i * .025) * -sd, Y(261), .15), (.035, .035, .035))
    box(M_SOLE, b, (x0, Y(265), .04), (.2, .035, .32))
    cylinder(M_STRAP, b, (x0 - .075, Y(259), .06), (x0 + .075, Y(259), .06), .018)
    cylinder(M_STRAP, b, (x0, Y(261), .15), (x0 - .06, Y(259), .06), .013); cylinder(M_STRAP, b, (x0, Y(261), .15), (x0 + .06, Y(259), .06), .013)
# ================= うで と 手（手のひらを 前に 上げる）=================
for sd, side in ((-1, 'R'), (1, 'L')):
    b = 'arm.' + side
    sh = (sd * .7, Y(172), 0); cuff = (sd * .8, Y(172), .02); palm = (sd * .97, Y(143), .03)
    cylinder(M_TAN, b, sh, cuff, .06)
    cylinder(M_PANTS, b, (sd * .75, Y(172), .01), (sd * .82, Y(172), .02), .075)          # こん色の そで口
    cylinder(M_TAN, b, cuff, (sd * .9, Y(158), .03), .06, .065)                           # 手首
    sphere(M_TAN, b, palm, (.26, .3, .09))                                                # 手のひら（前むき）
    for i in range(4):                                                                    # 指（上むき）
        fx = palm[0] + (-.075 + i * .05) * sd * -1
        cylinder(M_TAN, b, (fx, palm[1] + .1, palm[2]), (fx + sd * (i - 1.5) * .012, palm[1] + .25 - abs(i - 1.5) * .03, palm[2]), .03, .025, seg=10)
    cylinder(M_TAN, b, (palm[0] - sd * .1, palm[1] - .02, palm[2]), (palm[0] - sd * .2, palm[1] + .06, palm[2] + .02), .032, .026, seg=10)   # おやゆび（内がわ）
coil = [(0, .5, -.3)]
tail = [(0, .5, -.3), (0, .45, -.5), (0, .4, -.6), (0, .35, -.7)]
HIP = Y(212)

# ---------------- まとめて、骨を入れる ----------------
bpy.ops.object.select_all(action='DESELECT')
for o in PARTS: o.select_set(True)
bpy.context.view_layer.objects.active = BODY_OBJ; bpy.ops.object.join(); mesh = bpy.context.active_object; mesh.name = 'okezou'   # 頭を基準に（顔の写真の UV を のこす）
arm = bpy.data.armatures.new('okezou_rig'); rig = bpy.data.objects.new('rig', arm); bpy.context.scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode='EDIT')
def bone(n, h, t, parent=None):
    b = arm.edit_bones.new(n); b.head = P(*h); b.tail = P(*t); b.roll = 0
    if parent: b.parent = arm.edit_bones[parent]
bone('coil', (0, .3, 0), (0, .48, 0))   # 腰（根っこ）
bone('body', (0, .5, 0), (0, 1.5, 0), 'coil')
bone('head', (0, 1.52, 0), (0, 1.95, 0), 'body')   # ふた
for s, side in ((-1, 'R'), (1, 'L')):
    bone('arm.' + side, (s * .7, Y(160), 0), (s * .74, Y(200), .02), 'body')   # 下むき（ふる動きの 軸を ほかの 隊員と そろえる）
    bone('leg.' + side, (s * 36 * S, HIP, 0), (s * 36 * S, .05, .02), 'coil')
    bone('fist.' + side, (s * .97, Y(143), .03), (s * .97, Y(120), .03), 'arm.' + side)   # 手の位置（戦闘のエフェクト用）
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
rig.scale = (1.0, 1.0, 1.0)            # 高さ 約1.9          # 高さ 約2.1（ほかの隊員 約1.8 より ひとまわり大きい）

n = len(mesh.data.vertices)
bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', export_animation_mode='ACTIONS', export_force_sampling=True,
                          export_apply=True, export_yup=True, export_skins=True, export_def_bones=False)
bpy.ops.wm.save_as_mainfile(filepath=out.replace('.glb', '.blend'))
print('wrote', out, n, 'verts')


