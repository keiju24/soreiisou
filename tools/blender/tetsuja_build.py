# 新キャラ「テツジャ」（仮の名前）：とぐろを巻くヘビの胴体の、鉄の鎧のタンク。オリジナルのデザイン。
#   使い方：python tools/blender/tetsuja_build.py models/tetsuja.glb   （pip の bpy でも、Blender の Python でもよい）
# ・インポニャンと同じ ちびキャラ：大きくてまるい頭・まるい体・みじかくて太い足（鉄のすね当てと まるいブーツ）
# ・顔は もらった写真（models/src/tetsuja_face_src.png）の特徴（坊主頭・大きな笑顔）を 絵にして描く
# ・鉄の胸当て（金の三つ巴）・まるい肩よろい・鉄のこて、左うでに お札をはった丸盾、頭のうしろに うろこの扇のえり
# ・妖怪らしく：腰に 紙垂つきの しめ縄、首に 大きな数珠、まわりに 青白い鬼火が 2つ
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
    W = 256; im = Image.new('RGB', (W, W), '#6a2818'); d = ImageDraw.Draw(im)
    R = 32
    for row in range(-1, W // (R // 2) + 2):
        for col in range(-1, W // R + 2):
            cx = col * R + (row % 2) * R / 2; cy = row * R / 2
            d.ellipse([cx - R * .62, cy - R * .2, cx + R * .62, cy + R * .95], fill='#8a3a22', outline='#3e140a', width=3)
            d.arc([cx - R * .45, cy, cx + R * .45, cy + R * .7], 200, 340, fill='#c0704a', width=2)
    return im.filter(ImageFilter.GaussianBlur(.6))
def belly_img():
    W = 256; im = Image.new('RGB', (W, W), '#e8dcb4'); d = ImageDraw.Draw(im)
    for y in range(0, W, 32): d.line([(0, y), (W, y)], fill='#a8996e', width=4)
    return im
# 顔：もらった写真の顔を 頭の正面に なじませて はる（肌の色も 写真から とる）
FACE_SRC = os.path.join(ROOT, 'models', 'src', 'tetsuja_face_src.png')
_src = Image.open(FACE_SRC).convert('RGB')
from PIL import ImageEnhance, ImageStat
_src = ImageEnhance.Brightness(_src).enhance(1.3)
def _avg(b): return tuple(int(v) for v in ImageStat.Stat(_src.crop(b)).mean)
_sk = [_avg(b) for b in ((88, 112, 100, 128), (150, 112, 162, 128), (105, 60, 140, 72), (110, 160, 140, 168))]   # ほっぺ・おでこ・あご
SKIN = '#%02x%02x%02x' % tuple(sum(c[i] for c in _sk) // len(_sk) for i in range(3))
_h = _avg((100, 15, 150, 35))
HAIR = '#%02x%02x%02x' % tuple(int(h * .78) for h in _h)   # 坊主頭：写真の かみの色（少し暗く）
def face_img():
    # 写真の 目の高さ（y≈100）を 絵のまん中、口（y≈150）を まん中から 0.4 下に合わせる
    W = 512; k = 3.2; ex, ey = 124, 100
    big = _src.resize((int(_src.width * k), int(_src.height * k)), Image.LANCZOS)
    im = Image.new('RGB', (W, W), SKIN)
    ox, oy = int(W / 2 - ex * k), int(W / 2 - ey * k - W * .06)   # 目を まん中より 少し上に
    m = Image.new('L', big.size, 0)
    ImageDraw.Draw(m).ellipse([80 * k, 40 * k, 164 * k, 170 * k], fill=255)   # おでこ〜あご・耳の手前まで
    m = m.filter(ImageFilter.GaussianBlur(9 * k))
    im.paste(big, (ox, oy), m)
    return im
def face_draw():
    W = 512; im = Image.new('RGB', (W, W), SKIN); d = ImageDraw.Draw(im)
    # 頭の正面を まっすぐ前から うつした絵（まん中＝顔のまん中）。上が頭のてっぺん
    def P2(x, y): return (W / 2 + x * W / 2, W / 2 - y * W / 2)   # x・y は −1〜1
    def ell(cx, cy, rx, ry, **k): a, b = P2(cx - rx, cy + ry), P2(cx + rx, cy - ry); d.ellipse([a[0], a[1], b[0], b[1]], **k)
    # ほっぺ
    for s in (-1, 1): ell(s * .5, -.3, .14, .08, fill='#f2a090')
    # まゆ（太くて まっすぐ）
    for s in (-1, 1): d.line([P2(s * .14, .2), P2(s * .44, .23)], fill='#2a2420', width=22)
    # 目（たて長の黒目に 白い光。少し笑って 下がわが ふくらむ）
    for s_ in (-1, 1):
        ell(s_ * .28, .0, .085, .12, fill='#2a2420')
        ell(s_ * .28 - .025, .04, .03, .04, fill='#ffffff')
        d.chord([*P2(s_ * .28 - .1, -.06), *P2(s_ * .28 + .1, -.2)], 180, 360, fill=SKIN) if False else None
    # 鼻
    d.arc([*P2(-.06, -.12), *P2(.06, -.22)], 20, 160, fill='#c98f70', width=6)
    # 大きく笑った口（白い歯）
    a, b = P2(-.3, -.26), P2(.3, -.62); d.chord([a[0], a[1] - (b[1] - a[1]), b[0], b[1]], 0, 180, fill='#7a2a24')
    a2, b2 = P2(-.26, -.26), P2(.26, -.36); d.rectangle([a2[0], a2[1], b2[0], b2[1]], fill='#ffffff')
    d.arc([a[0], a[1] - (b[1] - a[1]), b[0], b[1]], 0, 180, fill='#4a1a16', width=6); d.line([P2(-.3, -.26), P2(.3, -.26)], fill='#4a1a16', width=6)
    return im.filter(ImageFilter.GaussianBlur(.8))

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
M_SCALE = mat('scale', img=to_image('scales', scales_img()), rough=.55)
M_BELLY = mat('belly', img=to_image('belly', belly_img()), rough=.7)
M_IRON = mat('iron', '#4a4c52', rough=.4, metal=.75)       # 黒鉄
M_DARK = mat('iron_dark', '#222326', rough=.45, metal=.7)
M_GOLD = mat('gold', '#d8b04a', rough=.3, metal=.9)
M_SKIN = mat('skin', '#9a3a22', rough=.55)                 # 赤銅の服
M_FLESH = mat('flesh', SKIN, rough=.65)
M_FLESH.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (*[(int(SKIN[i:i + 2], 16) / 255) ** 2.2 for i in (1, 3, 5)], 1)   # 写真の肌と 同じ色に（リニアに なおす）
M_HAIR = mat('hair', HAIR, rough=.9)
M_HAIR.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (*[(int(HAIR[i:i + 2], 16) / 255) ** 2.2 for i in (1, 3, 5)], 1)   # 写真の色に合わせて 暗く（リニアに なおす）
M_RED = mat('red', '#a9402f', rough=.5)
M_EYE = mat('eye', '#ffd84a', rough=.3, emit=1.5)
M_ROPE = mat('rope', '#d6c08a', rough=.9)
M_PAPER = mat('paper', '#f4f1e6', rough=.85)
M_RED2 = mat('red2', '#b8302a', rough=.6)
M_WOOD = mat('wood', '#3a2216', rough=.5)
M_WISP = mat('wisp', '#e8203a', rough=.3, emit=4.0)          # 闇の炎（深紅に光る）
M_CAPE = mat('cape', '#16111a', rough=.8)
M_CAPE2 = mat('cape2', '#5a0f18', rough=.8)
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

# ---------------- 体（ちびキャラ：大きな頭・まるい体・ヘビのとぐろ）----------------
# 足：みじかくて太い2本の足。鉄のすね当てと まるい鉄のブーツ（足の骨で動く）
HIP = .62
for s_, side in ((-1, 'R'), (1, 'L')):
    b = 'leg.' + side; x0 = s_ * .27
    cylinder(M_SKIN, b, (x0, HIP + .04, 0), (x0 + s_ * .02, .34, .01), .23, .21)          # もも
    sphere(M_IRON, b, (x0 + s_ * .02, .36, .08), (.3, .22, .2))                             # ひざ当て
    sphere(M_GOLD, b, (x0 + s_ * .02, .37, .19), (.07, .07, .04))
    cylinder(M_IRON, b, (x0 + s_ * .02, .34, .02), (x0 + s_ * .03, .16, .03), .21, .22)    # すね当て
    cylinder(M_GOLD, b, (x0 + s_ * .025, .25, .03), (x0 + s_ * .025, .22, .03), .215)
    sphere(M_DARK, b, (x0 + s_ * .03, .1, .07), (.42, .22, .54))                           # 鉄のブーツ
    sphere(M_IRON, b, (x0 + s_ * .03, .14, .24), (.28, .13, .22))
# 腰まわり：短い鉄の草ずりを ぐるりと
sphere(M_SKIN, 'coil', (0, HIP + .04, 0), (.8, .34, .6))
for k in range(10):
    a = k / 10 * math.pi * 2
    sphere(M_DARK, 'coil', (math.sin(a) * .34, HIP - .02, math.cos(a) * .28), (.26, .2, .07), rot=(0, math.degrees(a), 0))
# しっぽの骨の位置（形はない。ゲームの決まり用）
coil = [(0, .5, -.3)]
tail = [(0, .5, -.3), (0, .45, -.5), (0, .4, -.6), (0, .35, -.7)]
# 胴：まるい体に 鉄の胸当て
sphere(M_SKIN, 'body', (0, .98, 0), (.98, .76, .76))
sphere(M_IRON, 'body', (0, 1.0, .1), (.92, .68, .6))
for s_ in (-1, 1): sphere(M_DARK, 'body', (s_ * .2, 1.12, .3), (.36, .2, .12), rot=(0, 0, s_ * 12))   # 胸の 厚い板（左右）
sphere(M_DARK, 'body', (0, 1.0, .3), (.36, .3, .1))
sphere(M_GOLD, 'body', (0, 1.0, .35), (.12, .12, .05))
for x, y in [(-.26, 1.14), (.26, 1.14), (-.3, .88), (.3, .88)]: sphere(M_GOLD, 'body', (x, y, .3 - abs(x) * .2), (.06, .06, .04))
cylinder(M_DARK, 'body', (0, .7, 0), (0, .8, 0), .44)
def box(m, bone, c, size, rot=(0, 0, 0)):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0); me = bpy.data.meshes.new('b'); bm.to_mesh(me); bm.free(); o = link(bpy.data.objects.new('b', me))
    o.location = P(*c); o.scale = (size[0], size[2], size[1]); o.rotation_euler = (D(rot[0]), D(rot[2]), D(rot[1]))
    bpy.context.view_layer.objects.active = o; o.select_set(True); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True); o.select_set(False)
    o = add(o, m, bone)
    for pl in o.data.polygons: pl.use_smooth = False
    return o
# ---- 妖怪らしい かざり ----
# しめ縄の帯：2本の縄を ねじって 腰に巻く。前に 紙垂（しで）
for ph in (0, math.pi):
    pts = [(math.sin(a) * .47, .75 + .03 * math.sin(a * 6 + ph), math.cos(a) * .4) for a in [i / 40 * math.pi * 2 for i in range(41)]]
    tube(M_ROPE, 'body', pts, [.045] * len(pts), res=1)
for k, x in enumerate((-.22, 0, .22)):
    for j in range(3):            # ジグザグに 3だん
        box(M_PAPER, 'body', (x + (.025 if j % 2 else -.025), .67 - j * .065, .43 - j * .01), (.07, .065, .01))
# 首の 大きな数珠（前に ひときわ大きな玉）
for k in range(18):
    a = k / 18 * math.pi * 2
    big = k == 0
    sphere(M_WOOD if not big else M_RED2, 'body', (math.sin(a) * .34, 1.3 - .06 * math.cos(a) + (-.04 if big else 0), math.cos(a) * .28 + .02), (.1, .1, .1) if not big else (.15, .15, .13))
# 胸当ての まん中に 金の三つ巴（みっつどもえ）
for k in range(3):
    a0 = k / 3 * math.pi * 2
    pts = [(math.cos(a0 + t * 2.2) * (.04 + t * .06), 1.0 + math.sin(a0 + t * 2.2) * (.04 + t * .06), .37) for t in [i / 8 for i in range(9)]]
    tube(M_GOLD, 'body', pts, [.035 - .004 * i for i in range(9)], res=2)
    sphere(M_GOLD, 'body', (math.cos(a0) * .045, 1.0 + math.sin(a0) * .045, .37), (.07, .07, .04))
# まわりに浮かぶ 深紅の 闇の炎（2つ）
for s_, h in ((-1, 1.55), (1, 1.42)):
    c = (s_ * .82, h, -.18)
    sphere(M_WISP, 'body', c, (.16, .16, .16))
    sphere(M_WISP, 'body', (c[0] - s_ * .03, c[1] + .14, c[2] - .03), (.12, .3, .12), rot=(0, 0, s_ * 12))   # ゆらめく ほのお
    sphere(M_WISP, 'body', (c[0] - s_ * .06, c[1] + .3, c[2] - .05), (.06, .16, .06), rot=(0, 0, s_ * 20))
# 肩よろい（まるくて大きい・とげ1本ずつ）
for s in (-1, 1):                     # 大きな2まい重ねの肩よろいに、とげ3本
    sphere(M_IRON, 'body', (s * .5, 1.22, 0), (.56, .38, .58), rot=(0, 0, s * -22))
    sphere(M_DARK, 'body', (s * .56, 1.13, 0), (.52, .26, .56), rot=(0, 0, s * -28))
    sphere(M_GOLD, 'body', (s * .56, 1.36, .0), (.09, .06, .09))
    for dz, ln in ((-.17, .26), (0, .34), (.17, .26)): cone(M_DARK, 'body', (s * .58, 1.32, dz), (s * (.78 + ln * .3), 1.32 + ln, dz * 1.3), .065)
# うで（みじかくて太い）と 鉄のこて・大きな手
for s, side in ((-1, 'R'), (1, 'L')):
    b = 'arm.' + side
    cylinder(M_SKIN, b, (s * .5, 1.12, 0), (s * .6, .9, .04), .15, .14)               # 太い うで
    cylinder(M_IRON, b, (s * .6, .95, .04), (s * .64, .74, .07), .19, .2)             # 大きな 鉄のこて
    cylinder(M_GOLD, b, (s * .61, .86, .05), (s * .615, .83, .05), .2)
    for k in range(3): cone(M_DARK, b, (s * (.64 + .14), .9 - k * .07, .05), (s * (.64 + .3), .92 - k * .07, .02), .04)   # こての とげ
    sphere(M_FLESH, b, (s * .65, .64, .1), (.3, .28, .3))                              # 大きな こぶし
    sphere(M_DARK, b, (s * .65, .68, .2), (.26, .14, .14))                             # こぶしの 鉄の板
# せなかに 闇色の やぶれマント（すそが ぎざぎざ。内がわは 深紅）
for k in range(9):
    a = (k - 4) / 4; ln = .62 + .14 * math.cos(k * 2.1) + .05 * (k % 2)
    x = a * .52; z = -.36 - abs(a) * -.08 - .04 * (1 - a * a)
    box(M_CAPE, 'body', (x, 1.28 - ln / 2, z - .02), (.13, ln, .03), rot=(-6, a * 14, -a * 8))
    box(M_CAPE2, 'body', (x, 1.28 - ln / 2 + .02, z + .01), (.12, ln - .04, .01), rot=(-6, a * 14, -a * 8))
# 左うでの 小さな丸盾（うずまきの紋）
sh_c = (.86, .84, .22)
cylinder(M_IRON, 'arm.L', (sh_c[0] + .05, sh_c[1], sh_c[2] - .04), (sh_c[0] + .02, sh_c[1], sh_c[2] + .03), .32, .3, seg=32)
cylinder(M_GOLD, 'arm.L', (sh_c[0] + .02, sh_c[1], sh_c[2] + .02), (sh_c[0] + .01, sh_c[1], sh_c[2] + .045), .32, .32, seg=32)
box(M_PAPER, 'arm.L', (sh_c[0], sh_c[1], sh_c[2] + .06), (.13, .4, .012), rot=(0, 0, 6))      # 盾に はった お札
for y, h in ((.12, .05), (-.02, .14), (-.15, .04)): box(M_RED2, 'arm.L', (sh_c[0] + y * -.1, sh_c[1] + y, sh_c[2] + .068), (.07, h, .006), rot=(0, 0, 6))
# ---------------- 頭（大きくてまるい。顔は描いた絵）----------------
HY, HR = 1.74, .56
# 頭の形：写真の本人に合わせて 球を変形する（座標は 頭のまん中が原点・Blender の −Y が前・Z が上）
def sstep(t): t = min(1, max(0, t)); return t * t * (3 - 2 * t)
# 写真から はかった 顔のはば（頭の高さ Z ごと。目の高さ＝0.12・口＝−0.5・あご先＝−0.7・おでこの生えぎわ＝0.6 あたり）
W_TAB = [(-1.0, .22), (-.86, .3), (-.7, .46), (-.5, .63), (-.25, .69), (.12, .71), (.4, .8), (.65, .93), (.85, 1.0), (1.0, 1.0)]
def lerp_tab(tab, z):
    for (z0, a), (z1, b) in zip(tab, tab[1:]):
        if z <= z1: t = (z - z0) / (z1 - z0); t = t * t * (3 - 2 * t); return a + (b - a) * t
    return tab[-1][1]
def head_shape(co, R):
    X, Y, Z = co.x / R, co.y / R, co.z / R
    x = X * lerp_tab(W_TAB, Z)
    y = Y * (.92 - .2 * sstep((-.45 - Z) / .5))            # 下のほうは 首へむけて 前後も しぼる
    z = Z * (1.15 if Z > 0 else 1.0)                      # 坊主頭の てっぺんは 少し高い
    if Y > 0: y *= 1 + .08 * math.exp(-((Z - .3) / .35) ** 2)   # 後頭部の ふくらみ
    if Y < 0:                                             # 前：鼻・まゆ・ほお骨・あご
        f = min(1, -Y * 1.4)
        y -= f * (.08 * math.exp(-((X / .12) ** 2 + ((Z + .19) / .15) ** 2))   # 鼻
                  + .04 * math.exp(-((Z - .2) / .07) ** 2) * math.exp(-(X / .4) ** 2)   # まゆ
                  + .03 * math.exp(-(((abs(X) - .38) / .14) ** 2 + ((Z + .12) / .16) ** 2))   # ほお骨
                  + .05 * math.exp(-((X / .24) ** 2 + ((Z + .68) / .12) ** 2)))   # あご
        y += f * .03 * math.exp(-(((abs(X) - .28) / .1) ** 2 + ((Z - .1) / .07) ** 2))   # 目のくぼみ
    return Vector((x * R, y * R, z * R))
def head_sphere():
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=96, v_segments=48, radius=HR)
    for v in bm.verts: v.co = head_shape(v.co, HR)
    uv = bm.loops.layers.uv.new('UVMap')
    for f in bm.faces:
        for l in f.loops:
            x, y, z = l.vert.co
            l[uv].uv = (x / (2 * HR) + .5, z / (2 * HR) + .5) if y < .12 * HR else (.02, .02)   # 前の半分だけに 顔の絵（Blender の −Y が前）
    me = bpy.data.meshes.new('head'); bm.to_mesh(me); bm.free(); o = link(bpy.data.objects.new('head', me))
    o.location = P(0, HY, 0)
    bpy.context.view_layer.objects.active = o; o.select_set(True); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True); o.select_set(False)
    o = add(o, M_FACE, 'head'); o.data.materials.append(M_FLESH)
    for pl in o.data.polygons:                 # 前を向いた面だけ 写真、ほかは 肌の色（つなぎめで 写真が のびないように）
        if pl.center.y > P(0, HY, 0).y - HR * .3: pl.material_index = 1
    return o
HEAD_OBJ = head_sphere()
# 坊主頭（短いかみ：頭のてっぺん側だけ 少し大きい球）
bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=160, v_segments=80, radius=HR * 1.012)
def hairline(v):   # かみの生えぎわ：おでこは高く、横は耳の上、うしろは首まで
    t = min(1, max(0, -v.co.y / HR * 1.5 + .35)); t = t * t * (3 - 2 * t)
    return HR * (-.3 + .67 * t + .06 * (1 - (v.co.x / HR) ** 2) * t)
bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < hairline(v)], context='VERTS')
# ふちの点を 生えぎわの線の上に のせて、ガタガタを なくす
R1 = HR * 1.012
for v in bm.verts:
    if v.is_boundary:
        az = math.atan2(v.co.y, v.co.x)
        for _ in range(4):
            z = max(-R1 * .98, min(R1 * .98, hairline(v))); rr = math.sqrt(max(0, R1 * R1 - z * z))
            v.co = Vector((math.cos(az) * rr, math.sin(az) * rr, z))
for v in bm.verts: v.co = head_shape(v.co, R1) * 1.0
me = bpy.data.meshes.new('hair'); bm.to_mesh(me); bm.free(); o = link(bpy.data.objects.new('hair', me))
o.location = P(0, HY, 0)
bpy.context.view_layer.objects.active = o; o.select_set(True); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True); o.select_set(False)
add(o, M_HAIR, 'head')   # うすく（ふちの厚みが 帽子のように 見えないように）
# 耳
for s in (-1, 1): sphere(M_FLESH, 'head', (s * (HR * .7 + .015), HY + .01, -.03), (.09, .2, .11), rot=(0, s * 15, 0))
# 頭の左右の 刃のつばさ（もとの 耳のような えり）：黒鉄の 鋭い刃。内がわの すじは 深紅に光る
def blade(m, bone, base, tip, w, th, bend=0.):
    """平たい 刃（根もとの はば w・あつさ th）。base → tip。bend で 先を 少し そらす"""
    b, t = P(*base), P(*tip); d = (t - b); L = d.length; d.normalize()
    side = d.cross(Vector((0, 1, 0))); side = side.normalized() if side.length > 1e-4 else Vector((1, 0, 0))
    fwd = side.cross(d).normalized()
    mid = b + d * L * .45 + side * w * .15 + fwd * bend
    pts = [b - side * w / 2, mid + side * w * .42, t, mid - side * w * .2]          # かたほうに ふくらんだ 刃の形
    bm = bmesh.new(); vs = [bm.verts.new(p + fwd * th / 2) for p in pts] + [bm.verts.new(p - fwd * th / 2) for p in pts]
    for i in range(4):
        j = (i + 1) % 4; bm.faces.new((vs[i], vs[j], vs[j + 4], vs[i + 4]))
    bm.faces.new(vs[:4]); bm.faces.new(vs[4:][::-1]); bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new('blade'); bm.to_mesh(me); bm.free(); o = link(bpy.data.objects.new('blade', me))
    o = add(o, m, bone)
    for pl in o.data.polygons: pl.use_smooth = False
    return o
CX, CY, CZ = 0, HY - .08, -.3
for k in range(8):                     # 左右に 4まいずつ：つばさのように 外へ・少し上へ 広がる
    sd = -1 if k < 4 else 1; j = k % 4
    a = D(sd * (48 + j * 20)); ln = .7 - j * .1
    base = (CX + sd * .3 + math.sin(a) * .05, CY + .05 + math.cos(a) * .05, CZ)
    tip = (base[0] + math.sin(a) * ln, base[1] + math.cos(a) * ln, CZ - .14)
    blade(M_DARK, 'head', base, tip, .2, .035, -.04)
    tip2 = (base[0] + math.sin(a) * ln * .78, base[1] + math.cos(a) * ln * .78, CZ - .1)
    blade(M_WISP, 'head', (base[0], base[1], CZ + .02), tip2, .07, .02, -.03)        # 深紅の 光るすじ
for sd in (-1, 1):
    sphere(M_IRON, 'head', (CX + sd * .3, CY + .05, CZ + .02), (.2, .2, .1))      # 刃の 根もとの 鉄の金具
    sphere(M_GOLD, 'head', (CX + sd * .32, CY + .05, CZ - .03), (.08, .08, .05))

# ---------------- まとめて、骨を入れる ----------------
bpy.ops.object.select_all(action='DESELECT')
for o in PARTS: o.select_set(True)
bpy.context.view_layer.objects.active = HEAD_OBJ; bpy.ops.object.join(); mesh = bpy.context.active_object; mesh.name = 'tetsuja'   # 頭を基準に（顔の写真の UV を のこす）
arm = bpy.data.armatures.new('tetsuja_rig'); rig = bpy.data.objects.new('rig', arm); bpy.context.scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode='EDIT')
def bone(n, h, t, parent=None):
    b = arm.edit_bones.new(n); b.head = P(*h); b.tail = P(*t); b.roll = 0
    if parent: b.parent = arm.edit_bones[parent]
bone('coil', (0, .4, 0), (0, .72, 0))   # 腰（根っこ）
bone('body', (0, .74, 0), (0, 1.3, 0), 'coil')
bone('head', (0, 1.3, 0), (0, 2.2, 0), 'body')
for s, side in ((-1, 'R'), (1, 'L')):
    bone('arm.' + side, (s * .5, 1.14, 0), (s * .65, .66, .1), 'body')
    bone('leg.' + side, (s * .27, HIP, 0), (s * .3, .08, .02), 'coil')
    bone('fist.' + side, (s * .65, .64, .1), (s * .65, .46, .1), 'arm.' + side)   # こぶしの位置（戦闘のエフェクト用）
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
rig.scale = (1.0, 1.0, 1.0)          # 高さ 約2.1（ほかの隊員 約1.8 より ひとまわり大きい）

n = len(mesh.data.vertices)
bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', export_animation_mode='ACTIONS', export_force_sampling=True,
                          export_apply=True, export_yup=True, export_skins=True, export_def_bones=False)
bpy.ops.wm.save_as_mainfile(filepath=out.replace('.glb', '.blend'))
print('wrote', out, n, 'verts')
