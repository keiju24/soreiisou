# 新キャラ「テツジャ」（仮の名前）：とぐろを巻くヘビの胴体の、鉄の鎧のタンク。オリジナルのデザイン。
#   使い方：python tools/blender/tetsuja_build.py models/tetsuja.glb   （pip の bpy でも、Blender の Python でもよい）
# ・足のかわりに 2重にとぐろを巻いた太い胴、上半身は鉄の胸当て・とげつきの大きな肩よろい・鉄のこて
# ・頭は丸い鉄のかぶと＋うしろに広がる扇の形のフード。顔は もらった写真（models/src/tetsuja_face_src.png）
# ・左うでに ヘビの紋の大盾
# ・骨：coil（とぐろ・根っこ）body head arm.L arm.R leg.L leg.R（足の骨は形を動かさない：ゲームの決まりに合わせるため）tail1.L tail2.L（しっぽの先がゆれる）
# ・前は Blender の −Y（ゲームの +Z）。背の高さ 約 2.3
import bpy, bmesh, sys, os, math
import numpy as np
from mathutils import Vector, Matrix
from PIL import Image, ImageDraw, ImageFilter
D = math.radians
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
out = sys.argv[-1] if sys.argv[-1].endswith('.glb') else os.path.join(ROOT, 'models', 'tetsuja.glb')
bpy.ops.wm.read_factory_settings(use_empty=True)
def P(x, y, z): return Vector((x, -z, y))          # ゲームの座標（x 右・y 上・z 前）→ Blender

# ---------------- 画像（うろこ・顔） ----------------
def to_image(name, pil):
    pil = pil.convert('RGBA'); w, h = pil.size
    a = np.asarray(pil, dtype=np.float32)[::-1] / 255.0
    img = bpy.data.images.new(name, w, h, alpha=True); img.pixels.foreach_set(a.ravel()); img.file_format = 'PNG'; img.pack(); return img
def scales_img():
    W = 256; im = Image.new('RGB', (W, W), '#2f6b5e'); d = ImageDraw.Draw(im)
    R = 32
    for row in range(-1, W // (R // 2) + 2):
        for col in range(-1, W // R + 2):
            cx = col * R + (row % 2) * R / 2; cy = row * R / 2
            d.ellipse([cx - R * .62, cy - R * .2, cx + R * .62, cy + R * .95], fill='#3f8574', outline='#1d4a40', width=3)
            d.arc([cx - R * .45, cy, cx + R * .45, cy + R * .7], 200, 340, fill='#6fb09a', width=2)
    return im.filter(ImageFilter.GaussianBlur(.6))
def belly_img():
    W = 256; im = Image.new('RGB', (W, W), '#e8dcb4'); d = ImageDraw.Draw(im)
    for y in range(0, W, 32): d.line([(0, y), (W, y)], fill='#a8996e', width=4)
    return im
def face_img():
    src = Image.open(os.path.join(ROOT, 'models', 'src', 'tetsuja_face_src.png')).convert('RGB')
    w, h = src.size; s = min(w, h); cx, cy = w * .5, h * .46
    crop = src.crop((int(cx - s * .5), int(max(0, cy - s * .5)), int(cx + s * .5), int(max(0, cy - s * .5) + s))).resize((512, 512), Image.LANCZOS)
    mask = Image.new('L', (512, 512), 0); ImageDraw.Draw(mask).ellipse([6, 6, 506, 506], fill=255); mask = mask.filter(ImageFilter.GaussianBlur(3))
    o = Image.new('RGBA', (512, 512), (0, 0, 0, 0)); o.paste(crop, (0, 0), mask); return o

# ---------------- 材質 ----------------
MATS = {}
def mat(name, col=None, rough=.7, metal=0., img=None, emit=0.):
    if name in MATS: return MATS[name]
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Roughness'].default_value = rough; b.inputs['Metallic'].default_value = metal
    if col: b.inputs['Base Color'].default_value = (*[int(col[i:i + 2], 16) / 255 for i in (1, 3, 5)], 1)
    if img:
        t = m.node_tree.nodes.new('ShaderNodeTexImage'); t.image = img
        m.node_tree.links.new(t.outputs['Color'], b.inputs['Base Color'])
        if img.alpha_mode != 'NONE' and name == 'face': m.node_tree.links.new(t.outputs['Alpha'], b.inputs['Alpha']); m.blend_method = 'BLEND' if hasattr(m, 'blend_method') else None
    if emit: b.inputs['Emission Color'].default_value = b.inputs['Base Color'].default_value; b.inputs['Emission Strength'].default_value = emit
    MATS[name] = m; return m
M_SCALE = mat('scale', img=to_image('scales', scales_img()), rough=.55)
M_BELLY = mat('belly', img=to_image('belly', belly_img()), rough=.7)
M_IRON = mat('iron', '#5d636b', rough=.38, metal=.75)
M_DARK = mat('iron_dark', '#33373d', rough=.45, metal=.7)
M_GOLD = mat('gold', '#d8b04a', rough=.3, metal=.9)
M_SKIN = mat('skin', '#3f8574', rough=.55)
M_RED = mat('red', '#a9402f', rough=.5)
M_EYE = mat('eye', '#ffd84a', rough=.3, emit=1.5)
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

# ---------------- 体 ----------------
# とぐろ：下から2周して、こしへ上がる。しっぽの先はうしろ右へ
coil = []
for i in range(0, 25):
    t = i / 24; a = t * math.pi * 4 + math.pi * .5; r = .62 - t * .2
    coil.append((math.cos(a) * r, .2 + t * .55, math.sin(a) * r))
coil += [(0.05, .95, .02), (0, 1.15, 0)]
rad = [.26 + .06 * min(1, i / 8) for i in range(len(coil))]
tube(M_SCALE, 'coil', coil, rad)
# おなかのじゃばら（前の帯）
for i, y in enumerate([.98, 1.08, 1.18]): sphere(M_BELLY, 'coil', (0, y, .15), (.52, .14, .32))
# しっぽの先（tail1 → tail2）
tail = [(.5, .2, -.35), (.75, .16, -.62), (.95, .13, -.85), (1.1, .12, -1.05)]
tube(M_SCALE, 'tail1.L', [coil[0], tail[0], tail[1]], [.26, .22, .17])
tube(M_SCALE, 'tail2.L', [tail[1], tail[2], tail[3]], [.17, .11, .03])
for i, (x, y, z) in enumerate(tail[1:]): cone(M_DARK, 'tail2.L' if i else 'tail1.L', (x, y + .12, z), (x, y + .32 - i * .05, z - .05), .07)
# 胸と鉄の胸当て
sphere(M_SKIN, 'body', (0, 1.42, 0), (.95, .82, .7))
sphere(M_IRON, 'body', (0, 1.45, .14), (.86, .7, .52))
sphere(M_DARK, 'body', (0, 1.47, .3), (.5, .36, .14))
for x, y in [(-.3, 1.62), (.3, 1.62), (-.34, 1.3), (.34, 1.3), (0, 1.16)]: sphere(M_GOLD, 'body', (x, y, .36 - abs(x) * .25), (.07, .07, .05))
cylinder(M_DARK, 'body', (0, 1.08, 0), (0, 1.16, 0), .5)          # 腰の帯
cylinder(M_GOLD, 'body', (0, 1.1, .02), (0, 1.14, .02), .51)
# 背中のとげ（せすじ）
for i in range(6): y = 1.12 + i * .12; cone(M_DARK, 'body', (0, y, -.3 + i * .0), (0, y + .05, -.55 + i * .02), .07)
# 肩よろい（大きな丸い板を2まい重ねて、とげ）
for s, side in ((-1, 'R'), (1, 'L')):
    sphere(M_IRON, 'body', (s * .55, 1.72, 0), (.62, .4, .62), rot=(0, 0, s * -18))
    sphere(M_DARK, 'body', (s * .6, 1.62, 0), (.6, .3, .6), rot=(0, 0, s * -22))
    for dz in (-.16, .16): cone(M_IRON, 'body', (s * .7, 1.82, dz), (s * .92, 2.05, dz * 1.2), .07)
    sphere(M_GOLD, 'body', (s * .55, 1.9, .02), (.1, .06, .1))
# うで（太い）と鉄のこて
for s, side in ((-1, 'R'), (1, 'L')):
    b = 'arm.' + side
    cylinder(M_SKIN, b, (s * .62, 1.55, 0), (s * .72, 1.12, .05), .17, .15)
    cylinder(M_IRON, b, (s * .72, 1.18, .05), (s * .78, .85, .1), .19, .17)
    for y in (1.08, .95): cylinder(M_GOLD, b, (s * .735, y, .07), (s * .74, y - .03, .07), .195)
    sphere(M_DARK, b, (s * .8, .76, .12), (.32, .3, .32))
# 左うでの大盾（ヘビの紋）
cylinder(M_IRON, 'arm.L', (1.02, 1.0, .32), (1.02, 1.0, .44), .58, .5, seg=32) if False else None
sh_c = (1.05, 1.0, .3)
o = cylinder(M_IRON, 'arm.L', (sh_c[0] + .06, sh_c[1], sh_c[2] - .06), (sh_c[0] + .02, sh_c[1], sh_c[2] + .04), .48, .45, seg=32)
cylinder(M_GOLD, 'arm.L', (sh_c[0] + .02, sh_c[1], sh_c[2] + .02), (sh_c[0] + .01, sh_c[1], sh_c[2] + .06), .48, .48, seg=32)
for k in range(14):                     # 紋：まるくとぐろを巻くヘビ（うろこの玉を うずまきに並べる）
    a = k / 14 * math.pi * 3.2; r = .38 - k * .022
    sphere(M_SCALE, 'arm.L', (sh_c[0] + .01 + math.cos(a) * 0, sh_c[1] + math.sin(a) * r, sh_c[2] + .08 + math.cos(a) * r * 0) if False else (sh_c[0] - .0 + 0, sh_c[1] + math.sin(a) * r, sh_c[2] + .09), (.1, .1, .06)) if False else None
for k in range(16):
    a = k / 16 * math.pi * 3.4; r = .32 - k * .017
    sphere(M_SCALE, 'arm.L', (sh_c[0] + math.cos(a) * r, sh_c[1] + math.sin(a) * r, sh_c[2] + .08), (.09 - k * .0025, .09 - k * .0025, .05))
for k in range(16):    # 盾の面に そって 左右にもひろげる（x 方向）
    pass
# ---------------- 頭 ----------------
HY = 2.22
sphere(M_DARK, 'head', (0, HY + .02, -.22), (.8, .84, .56))                   # かぶと
cylinder(M_IRON, 'head', (0, HY - .02, .0), (0, HY - .02, .2), .5, .47, seg=48)   # 顔のふち
cylinder(M_GOLD, 'head', (0, HY - .02, .17), (0, HY - .02, .22), .5, .5, seg=48)
# 顔（写真）：丸い板
bm = bmesh.new(); bmesh.ops.create_circle(bm, cap_ends=True, segments=48, radius=.44)
uv = bm.loops.layers.uv.new('UVMap')
for f in bm.faces:
    for l in f.loops: l[uv].uv = (l.vert.co.x / .88 + .5, l.vert.co.y / .88 + .5)
me = bpy.data.meshes.new('face'); bm.to_mesh(me); bm.free(); fo = link(bpy.data.objects.new('face', me))
fo.rotation_euler = (D(90), 0, 0); fo.location = P(0, HY - .02, .228)
bpy.context.view_layer.objects.active = fo; fo.select_set(True); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True); fo.select_set(False)
add(fo, M_FACE, 'head')
# 扇のフード（ヘビが首を広げた形）：うしろに板を並べる
for k in range(9):
    a = D(-80 + k * 20); x, y = math.sin(a) * .62, HY + .1 + math.cos(a) * .62
    sphere(M_SCALE, 'head', (x, y, -.3), (.38, .62, .1), rot=(0, 0, -math.degrees(a)))
    sphere(M_EYE if k in (2, 6) else M_DARK, 'head', (x * 1.02, y + .02, -.24), (.09, .09, .05)) if k in (2, 6) else None
# かぶとの角（短い2本）と 赤いふさ
for s in (-1, 1): cone(M_GOLD, 'head', (s * .25, HY + .38, .02), (s * .38, HY + .66, .08), .06)
sphere(M_RED, 'head', (0, HY + .42, -.02), (.16, .18, .16))

# ---------------- まとめて、骨を入れる ----------------
bpy.ops.object.select_all(action='DESELECT')
for o in PARTS: o.select_set(True)
bpy.context.view_layer.objects.active = PARTS[0]; bpy.ops.object.join(); mesh = bpy.context.active_object; mesh.name = 'tetsuja'
arm = bpy.data.armatures.new('tetsuja_rig'); rig = bpy.data.objects.new('rig', arm); bpy.context.scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode='EDIT')
def bone(n, h, t, parent=None):
    b = arm.edit_bones.new(n); b.head = P(*h); b.tail = P(*t); b.roll = 0
    if parent: b.parent = arm.edit_bones[parent]
bone('coil', (0, 0, 0), (0, 1.0, 0))
bone('body', (0, 1.02, 0), (0, 1.9, 0), 'coil')
bone('head', (0, 1.95, 0), (0, 2.7, 0), 'body')
for s, side in ((-1, 'R'), (1, 'L')):
    bone('arm.' + side, (s * .62, 1.6, 0), (s * .8, .76, .1), 'body')
    bone('leg.' + side, (s * .3, .5, 0), (s * .3, .1, 0), 'coil')     # 形は動かさない（ゲームの決まり用）
    bone('fist.' + side, (s * .8, .76, .12), (s * .8, .56, .12), 'arm.' + side)   # こぶしの位置（戦闘のエフェクト用。形は動かさない）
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
# 歩き・走り：体を左右にくねらせて すべるように進む
def slither(i, a=18, lean=0, sway=5, bob=.03):
    s = SIN[i]
    return dict(rot={'coil': (lean * .3, 0, sway * s), 'body': (lean, 8 * s, -sway * 1.4 * s), 'head': (-lean * .6, -6 * s, sway * s),
                     'arm.R': (-a * s, 0, 0), 'arm.L': (a * s, 0, 0), 'tail1.L': (0, 0, 16 * s), 'tail2.L': (0, 0, 24 * COS[i])},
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
rig.scale = (.7, .7, .7)            # ほかの隊員（約1.8）より ひとまわり大きい 約2.3 に

n = len(mesh.data.vertices)
bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', export_animation_mode='ACTIONS', export_force_sampling=True,
                          export_apply=True, export_yup=True, export_skins=True, export_def_bones=False)
bpy.ops.wm.save_as_mainfile(filepath=out.replace('.glb', '.blend'))
print('wrote', out, n, 'verts')
