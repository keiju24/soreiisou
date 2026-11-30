# 新キャラ「ニコまる」（仮の名前）：もらったキャラクター設定画（models/src/nikomaru_sheet.png）から作る 3D モデル（ヒーラー）
#   使い方：python tools/blender/nikomaru_build.py models/nikomaru.glb   （pip の bpy でも、Blender の Python でもよい）
# ・じゃがいも色の つるんとした体に こまかい 茶色の つぶつぶ。大きな まるい頭、黒い目に 水色の輪、大きく あいた 口、ピンクの ほっぺ
# ・みじかい 手足、うしろは おしりの ふくらみ
# ・顔は 絵（設定画の 顔を まねて 描く）を 頭の 前に はる。体の つぶつぶは 絵（タイル）
# ・骨：coil（腰・根っこ） body head arm.L arm.R fist.L fist.R leg.L leg.R tail1.L tail2.L（しっぽの骨は 形なし・ゲームの決まり用）
# ・前は Blender の −Y（ゲームの +Z）。背の高さ 約 1.7
import bpy, bmesh, sys, os, math, random
import numpy as np
from mathutils import Vector, Matrix
from PIL import Image, ImageDraw, ImageFilter
D = math.radians
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
out = sys.argv[-1] if sys.argv[-1].endswith('.glb') else os.path.join(ROOT, 'models', 'nikomaru.glb')
bpy.ops.wm.read_factory_settings(use_empty=True)
random.seed(11)
def P(x, y, z): return Vector((x, -z, y))          # ゲームの座標（x 右・y 上・z 前）→ Blender
def to_image(name, pil):
    pil = pil.convert('RGBA'); w, h = pil.size
    a = np.asarray(pil, dtype=np.float32)[::-1] / 255.0
    img = bpy.data.images.new(name, w, h, alpha=True); img.pixels.foreach_set(a.ravel()); img.file_format = 'PNG'; img.pack(); return img
BASE = (214, 170, 78)            # じゃがいも色
def speckle(W=512, n=900, seed=3):
    rnd = random.Random(seed); im = Image.new('RGB', (W, W), BASE); d = ImageDraw.Draw(im)
    for _ in range(140):          # ほんのり まだら
        x, y, r = rnd.uniform(0, W), rnd.uniform(0, W), rnd.uniform(20, 60); c = tuple(int(v * rnd.uniform(.95, 1.04)) for v in BASE)
        for ox in (-W, 0, W):
            for oy in (-W, 0, W): d.ellipse([x + ox - r, y + oy - r, x + ox + r, y + oy + r], fill=c)
    im = im.filter(ImageFilter.GaussianBlur(14)); d = ImageDraw.Draw(im)
    for _ in range(n):            # 茶色の つぶつぶ
        x, y, r = rnd.uniform(0, W), rnd.uniform(0, W), rnd.uniform(.8, 2.2); c = (rnd.randint(120, 150), rnd.randint(84, 104), rnd.randint(40, 56))
        for ox in (-W, 0, W):
            for oy in (-W, 0, W): d.ellipse([x + ox - r, y + oy - r, x + ox + r, y + oy + r], fill=c)
    return im.filter(ImageFilter.GaussianBlur(.5))
def face_img():
    W = 1024; im = speckle(W, 1400, 5); d = ImageDraw.Draw(im)
    def P2(x, y): return (W / 2 + x * W / 2, W / 2 - y * W / 2)        # x・y は −1〜1（頭の はば・高さ）
    def ell(cx, cy, rx, ry, **k): a, b = P2(cx - rx, cy + ry), P2(cx + rx, cy - ry); d.ellipse([a[0], a[1], b[0], b[1]], **k)
    for s in (-1, 1):            # ほっぺ
        blush = Image.new('L', (W, W), 0); ImageDraw.Draw(blush).ellipse([*P2(s * .72 - .13, -.14), *P2(s * .72 + .13, -.3)][:2] + [*P2(s * .72 + .13, -.3)], fill=0)
        ell(s * .72, -.22, .12, .07, fill=(232, 160, 120))
    im = im.filter(ImageFilter.GaussianBlur(0)); d = ImageDraw.Draw(im)
    im2 = im.copy(); im = Image.blend(im, im2.filter(ImageFilter.GaussianBlur(10)), 0); d = ImageDraw.Draw(im)
    for s in (-1, 1):            # 目：黒い だ円 → 水色の輪 → 黒
        ell(s * .49, .14, .27, .3, fill=(14, 12, 12))
        ell(s * .49, .13, .165, .17, fill=(134, 206, 214)); ell(s * .49, .13, .12, .125, fill=(14, 12, 12))
        ell(s * .49 - .1, .26, .035, .03, fill=(250, 250, 250))
    # 口：上は まっすぐ・下は まるい。中は 赤茶、下に ピンクの 舌
    a, b = P2(-.44, -.1), P2(.44, -.66); d.chord([a[0], a[1] - (b[1] - a[1]) * .6, b[0], b[1]], 0, 180, fill=(120, 44, 40))
    m = Image.new('L', (W, W), 0); ImageDraw.Draw(m).chord([a[0], a[1] - (b[1] - a[1]) * .6, b[0], b[1]], 0, 180, fill=255)
    t = Image.new('L', (W, W), 0); ImageDraw.Draw(t).ellipse([*P2(-.34, -.38), *P2(.34, -.8)], fill=255)
    from PIL import ImageChops
    tm = ImageChops.multiply(m, t); im.paste((232, 120, 120), (0, 0), tm)
    d = ImageDraw.Draw(im); d.arc([a[0], a[1] - (b[1] - a[1]) * .6, b[0], b[1]], 0, 180, fill=(80, 30, 26), width=6); d.line([P2(-.44, -.27), P2(.44, -.27)], fill=(80, 30, 26), width=6)
    return im.filter(ImageFilter.GaussianBlur(.8))
MATS = {}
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
M_BODY = mat('body', img=to_image('speckle', speckle()), rough=.62)
M_FACE = mat('face', img=to_image('face', face_img()), rough=.6)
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


def sph_uv(o, tile=3.0):
    """つぶつぶの 絵を はる：物の まん中から 見た 方向で UV（つなぎめは つぶつぶで 目立たない）"""
    me = o.data
    if not me.uv_layers: me.uv_layers.new(name='UVMap')
    uvl = me.uv_layers[0]; c = sum((v.co for v in me.vertices), Vector()) / max(1, len(me.vertices))
    for pl in me.polygons:
        for li in pl.loop_indices:
            v = me.vertices[me.loops[li].vertex_index].co - c
            u = (math.atan2(v.y, v.x) / (2 * math.pi) + .5) * tile; w = (math.atan2(v.z, math.hypot(v.x, v.y)) / math.pi + .5) * tile * .5
            uvl.data[li].uv = (u, w)
    return o
_sphere, _cyl = sphere, cylinder
def sphere(m, bone, c, s, rot=(0, 0, 0), seg=32): return sph_uv(_sphere(m, bone, c, s, rot, seg))
def cylinder(m, bone, a, b, r, r2=None, seg=20): return sph_uv(_cyl(m, bone, a, b, r, r2, seg))
# ================= 頭 =================
HY, HW, HH, HD = 1.28, .445, .4, .41
def head():
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=64, v_segments=40, radius=1.0)
    uv = bm.loops.layers.uv.new('UVMap')
    for v in bm.verts: v.co = Vector((v.co.x * HW, v.co.y * HD, v.co.z * HH))
    for f in bm.faces:
        for l in f.loops:
            x, y, z = l.vert.co; l[uv].uv = (x / (2 * HW) + .5, z / (2 * HH) + .5)
    me = bpy.data.meshes.new('head'); bm.to_mesh(me); bm.free(); o = link(bpy.data.objects.new('head', me))
    o.location = P(0, HY, 0)
    bpy.context.view_layer.objects.active = o; o.select_set(True); bpy.ops.object.transform_apply(location=True); o.select_set(False)
    o = add(o, M_FACE, 'head')
    o.data.materials.append(M_BODY)
    for pl in o.data.polygons:                 # 前を むいた 面だけ 顔、ほかは つぶつぶ
        if pl.normal.y > -.2: pl.material_index = 1
    # うしろ側の UV は つぶつぶ用に はりなおす
    uvl = o.data.uv_layers[0]
    for pl in o.data.polygons:
        if pl.material_index == 1:
            for li in pl.loop_indices:
                v = o.data.vertices[o.data.loops[li].vertex_index].co - P(0, HY, 0)
                uvl.data[li].uv = ((math.atan2(v.y, v.x) / (2 * math.pi) + .5) * 3, (math.atan2(v.z, math.hypot(v.x, v.y)) / math.pi + .5) * 1.5)
    return o
HEAD_OBJ = head()
# ================= 体（ナシ形：下が ふっくら）=================
def pear():
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=32, radius=1.0)
    for v in bm.verts:
        t = (v.co.z + 1) / 2                   # 0 下 … 1 上
        w = .29 * (1.08 - .3 * t * t); dpt = .26 * (1.06 - .25 * t * t)
        v.co = Vector((v.co.x * w, v.co.y * dpt, v.co.z * .4))
    me = bpy.data.meshes.new('body'); bm.to_mesh(me); bm.free(); o = link(bpy.data.objects.new('body', me))
    o.location = P(0, .66, 0)
    bpy.context.view_layer.objects.active = o; o.select_set(True); bpy.ops.object.transform_apply(location=True); o.select_set(False)
    return sph_uv(add(o, M_BODY, 'body'))
pear()
sphere(M_BODY, 'body', (0, 1.0, -.01), (.32, .22, .3))             # 首（頭と 体を つなぐ）
for s in (-1, 1): sphere(M_BODY, 'coil', (s * .1, .42, -.13), (.26, .26, .22))   # おしり
# 足（みじかい）
for s, side in ((-1, 'R'), (1, 'L')):
    b = 'leg.' + side
    cylinder(M_BODY, b, (s * .14, .38, 0), (s * .15, .08, .01), .095, .085)
    sphere(M_BODY, b, (s * .15, .055, .05), (.21, .11, .28))
# うで と 手
for s, side in ((-1, 'R'), (1, 'L')):
    b = 'arm.' + side
    sphere(M_BODY, b, (s * .25, .93, 0), (.15, .15, .15))
    cylinder(M_BODY, b, (s * .25, .93, 0), (s * .31, .66, .02), .065, .055)
    sphere(M_BODY, b, (s * .32, .6, .03), (.13, .15, .1))
    for i in range(3): cylinder(M_BODY, b, (s * (.31 + (i - 1) * .03), .56, .04), (s * (.31 + (i - 1) * .035), .5, .05), .02, .018, seg=8)
    cylinder(M_BODY, b, (s * .28, .6, .06), (s * .25, .56, .09), .022, .018, seg=8)   # おやゆび
# ---------------- しっぽの骨の位置（形はない。ゲームの決まり用）----------------
coil = [(0, .5, -.3)]
tail = [(0, .5, -.3), (0, .45, -.5), (0, .4, -.6), (0, .35, -.7)]
HIP = .4

# ---------------- まとめて、骨を入れる ----------------
bpy.ops.object.select_all(action='DESELECT')
for o in PARTS: o.select_set(True)
bpy.context.view_layer.objects.active = HEAD_OBJ; bpy.ops.object.join(); mesh = bpy.context.active_object; mesh.name = 'nikomaru'   # 頭を基準に（顔の写真の UV を のこす）
arm = bpy.data.armatures.new('nikomaru_rig'); rig = bpy.data.objects.new('rig', arm); bpy.context.scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode='EDIT')
def bone(n, h, t, parent=None):
    b = arm.edit_bones.new(n); b.head = P(*h); b.tail = P(*t); b.roll = 0
    if parent: b.parent = arm.edit_bones[parent]
bone('coil', (0, .3, 0), (0, .5, 0))   # 腰（根っこ）
bone('body', (0, .52, 0), (0, .98, 0), 'coil')
bone('head', (0, 1.0, 0), (0, 1.7, 0), 'body')
for s, side in ((-1, 'R'), (1, 'L')):
    bone('arm.' + side, (s * .25, .93, 0), (s * .32, .6, .03), 'body')
    bone('leg.' + side, (s * .14, HIP, 0), (s * .15, .05, .02), 'coil')
    bone('fist.' + side, (s * .32, .6, .03), (s * .32, .45, .03), 'arm.' + side)   # 手の位置（戦闘のエフェクト用）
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
rig.scale = (1.0, 1.0, 1.0)            # 高さ 約1.7          # 高さ 約2.1（ほかの隊員 約1.8 より ひとまわり大きい）

n = len(mesh.data.vertices)
bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', export_animation_mode='ACTIONS', export_force_sampling=True,
                          export_apply=True, export_yup=True, export_skins=True, export_def_bones=False)
bpy.ops.wm.save_as_mainfile(filepath=out.replace('.glb', '.blend'))
print('wrote', out, n, 'verts')

