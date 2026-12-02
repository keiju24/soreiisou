# 屋上の ガシャマシン「岩と炎の ガチャマシン」：もらった デザインシート（models/src/gacha_sheet.png）から 作る 3D モデル
#   使い方：python tools/blender/gacha_build.py models/gacha_machine.glb   （pip の bpy でも、Blender の Python でもよい）
# ・溶岩の 台座（岩の あいだが 光る）→ 炎もようの 本体（横と うしろに うずまき）→ 光る ガラスの 箱（中に カプセル）→ 岩の 頭（角2本・下に きば）
# ・前に 赤い「C」の ハンドル（水色の ふち・矢じるし）と まん中の つまみ。その下に カプセルの 出口
# ・ゲームで 動かす 部品は 別の 物（ノード）に しておく：
#     crank … ハンドル（前を 向いた 軸で 回る。原点 = ハンドルの まん中）
#     inner … ガラスの 中の カプセル（たてじくで 回る。原点 = ガラスの まん中）
#     glass … ガラス（すける）  / machine … のこり ぜんぶ
# ・前は Blender の −Y（ゲームの +Z）。高さ 約 4.1（角の 先まで）・はば 約 2.6（台座）
import bpy, bmesh, sys, os, math, random
import numpy as np
from mathutils import Vector, noise
from PIL import Image, ImageDraw, ImageFilter
D = math.radians
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
out = sys.argv[-1] if sys.argv[-1].endswith('.glb') else os.path.join(ROOT, 'models', 'gacha_machine.glb')
bpy.ops.wm.read_factory_settings(use_empty=True)
random.seed(21); RND = np.random.default_rng(21)
def P(x, y, z): return Vector((x, -z, y))          # ゲームの座標（x 右・y 上・z 前）→ Blender

# ---------------- 絵（テクスチャ）----------------
def to_image(name, pil):
    pil = pil.convert('RGBA'); w, h = pil.size
    a = np.asarray(pil, dtype=np.float32)[::-1] / 255.0
    img = bpy.data.images.new(name, w, h, alpha=True); img.pixels.foreach_set(a.ravel()); img.file_format = 'PNG'; img.pack(); return img
def fbm(W, oct_=5, seed=0):        # つなぎめの ない ノイズ（0〜1）
    rng = np.random.default_rng(seed); acc = np.zeros((W, W)); amp = 1; tot = 0
    for o in range(oct_):
        n = 4 * 2 ** o; g = rng.random((n, n))
        im = Image.fromarray((g * 255).astype(np.uint8)).resize((W, W), Image.BICUBIC)
        g2 = np.asarray(Image.fromarray(np.tile((g * 255).astype(np.uint8), (2, 2))).resize((W * 2, W * 2), Image.BICUBIC))[W // 2:W // 2 + W, W // 2:W // 2 + W] / 255
        acc += np.roll(g2, (W // 2, W // 2), (0, 1)) * amp; tot += amp; amp *= .5
    acc /= tot; return (acc - acc.min()) / (acc.max() - acc.min())
def rock_img(W=512, seed=1, base=(122, 92, 74), dark=(70, 50, 40)):
    n = fbm(W, 6, seed); n2 = fbm(W, 4, seed + 7)
    c = np.zeros((W, W, 3))
    for i in range(3): c[..., i] = dark[i] + (base[i] - dark[i]) * (.35 + .65 * n)
    c *= (.85 + .3 * n2[..., None])
    im = Image.fromarray(np.clip(c, 0, 255).astype(np.uint8)); d = ImageDraw.Draw(im); rnd = random.Random(seed)
    for _ in range(22):                          # ひび
        x, y = rnd.uniform(0, W), rnd.uniform(0, W); a = rnd.uniform(0, 6.28); pts = [(x, y)]
        for k in range(rnd.randint(4, 9)):
            a += rnd.uniform(-.7, .7); x += math.cos(a) * rnd.uniform(8, 22); y += math.sin(a) * rnd.uniform(8, 22); pts.append((x, y))
        d.line(pts, fill=tuple(int(v * .45) for v in dark), width=rnd.randint(1, 3))
    for _ in range(900):                         # つぶ
        x, y = rnd.uniform(0, W), rnd.uniform(0, W); r = rnd.uniform(.5, 1.6); v = rnd.choice([(150, 120, 100), (60, 42, 34)])
        d.ellipse([x - r, y - r, x + r, y + r], fill=v)
    return im.filter(ImageFilter.GaussianBlur(.6))
def flame_img(W=512):
    """本体：オレンジに こい赤の 炎もよう と、まん中に 黄色い うずまき"""
    n = fbm(W, 5, 3)
    c = np.zeros((W, W, 3)); base = np.array([216, 92, 34]); hi = np.array([240, 140, 58]); lo = np.array([168, 52, 26])
    c[:] = base; c = c * (1 - .25 * n[..., None]) + hi * (.25 * n[..., None])
    im = Image.fromarray(c.astype(np.uint8)); d = ImageDraw.Draw(im); rnd = random.Random(5)
    for _ in range(26):                          # 炎の 形（下から 上へ ゆらぐ しずく）
        x, y = rnd.uniform(0, W), rnd.uniform(0, W); h = rnd.uniform(40, 110); w = h * rnd.uniform(.28, .45); col = tuple(lo) if rnd.random() < .7 else (232, 120, 44)
        pts = []
        for k in range(21):
            t = k / 20; s = math.sin(t * math.pi) * (1 - t) ** .3
            pts.append((x - w * s + math.sin(t * 7) * 4, y - h * t))
        for k in range(21):
            t = 1 - k / 20; s = math.sin(t * math.pi) * (1 - t) ** .3
            pts.append((x + w * s + math.sin(t * 7) * 4, y - h * t))
        for ox in (-W, 0, W):
            for oy in (-W, 0, W): d.polygon([(px + ox, py + oy) for px, py in pts], fill=col)
    im = im.filter(ImageFilter.GaussianBlur(3)); d = ImageDraw.Draw(im)
    cx, cy = W / 2, W / 2; pts = []                 # うずまき
    for k in range(260):
        t = k / 259; a = t * math.pi * 4.2; r = 12 + t * 120
        pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
    d.line(pts, fill=(236, 168, 64), width=26, joint='curve')
    im = im.filter(ImageFilter.GaussianBlur(1.2))
    edge = Image.new('L', (W, W), 0); ImageDraw.Draw(edge).rectangle([10, 10, W - 10, W - 10], fill=255); edge = edge.filter(ImageFilter.GaussianBlur(24))
    dark = Image.new('RGB', (W, W), (120, 40, 20)); im = Image.composite(im, dark, edge)    # ふちを こく（角が しまって 見える）
    return im
def lava_imgs(W=512):
    """台座の まわりの 地面：黒い 岩と、ひびから 光る 溶岩（色の 絵 と 光る 絵）"""
    rk = rock_img(W, 9, base=(70, 54, 48), dark=(30, 22, 20))
    em = Image.new('RGB', (W, W), (0, 0, 0)); d = ImageDraw.Draw(em); rnd = random.Random(8)
    for _ in range(40):
        x, y = rnd.uniform(0, W), rnd.uniform(0, W); a = rnd.uniform(0, 6.28); pts = [(x, y)]
        for k in range(rnd.randint(5, 12)):
            a += rnd.uniform(-.8, .8); x += math.cos(a) * rnd.uniform(10, 30); y += math.sin(a) * rnd.uniform(10, 30); pts.append((x, y))
        w = rnd.randint(4, 11)
        for ox in (-W, 0, W):
            for oy in (-W, 0, W):
                pp = [(px + ox, py + oy) for px, py in pts]
                d.line(pp, fill=(255, 110, 20), width=w + 6); d.line(pp, fill=(255, 190, 60), width=max(2, w - 3))
    em = em.filter(ImageFilter.GaussianBlur(2.5))
    col = Image.blend(rk, em, .0); col = Image.composite(em, rk, em.convert('L').point(lambda v: min(255, v * 2)))
    return col, em

# ---------------- 材質 ----------------
MATS = {}
def lin(h): return tuple((int(h[i:i + 2], 16) / 255) ** 2.2 for i in (1, 3, 5))
def mat(name, col=None, rough=.7, metal=0., img=None, emit=0., emit_img=None, emit_col=None, alpha=None):
    if name in MATS: return MATS[name]
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; b = nt.nodes['Principled BSDF']
    b.inputs['Roughness'].default_value = rough; b.inputs['Metallic'].default_value = metal
    if col: b.inputs['Base Color'].default_value = (*lin(col), 1)
    if img:
        t = nt.nodes.new('ShaderNodeTexImage'); t.image = img; nt.links.new(t.outputs['Color'], b.inputs['Base Color'])
    if emit_img:
        t = nt.nodes.new('ShaderNodeTexImage'); t.image = emit_img; nt.links.new(t.outputs['Color'], b.inputs['Emission Color'])
    elif emit_col: b.inputs['Emission Color'].default_value = (*lin(emit_col), 1)
    elif emit: b.inputs['Emission Color'].default_value = b.inputs['Base Color'].default_value
    if emit: b.inputs['Emission Strength'].default_value = emit
    if alpha is not None:
        b.inputs['Alpha'].default_value = alpha
        for attr, v in (('blend_method', 'BLEND'), ('surface_render_method', 'BLENDED')):
            try: setattr(m, attr, v)
            except Exception: pass
    MATS[name] = m; return m
M_ROCK = mat('rock', img=to_image('rock', rock_img(512, 1)), rough=.9)
M_ROCK2 = mat('rock_dark', img=to_image('rock2', rock_img(512, 4, base=(96, 72, 60), dark=(48, 34, 28))), rough=.9)
M_BODY = mat('flame_body', img=to_image('flame', flame_img()), rough=.6)
_lc, _le = lava_imgs()
M_LAVA = mat('lava', img=to_image('lava', _lc), emit_img=to_image('lava_e', _le), emit=2.2, rough=.85)
M_HORN = mat('horn', '#b8642e', rough=.55); M_HORN2 = mat('horn_dark', '#3a2620', rough=.6)
M_FANG = mat('fang', '#2c201c', rough=.5); M_FANGT = mat('fang_tip', '#c86a2a', rough=.5)
M_RED = mat('handle_red', '#e0383c', rough=.35); M_CYAN = mat('handle_cyan', '#36c8e8', rough=.35, emit=.6)
M_KNOB = mat('knob', '#3a3434', rough=.35, metal=.8); M_GRIP = mat('grip', '#8a5a34', rough=.45, metal=.4)
M_HOLE = mat('hole', '#120a08', rough=.9)
M_GLASS = mat('glass', '#ffc070', rough=.08, emit_col='#ff9a30', emit=.6, alpha=.3)
M_CAP_T = mat('cap_top', '#e8501e', rough=.3, emit=.55); M_CAP_B = mat('cap_bot', '#ffc23a', rough=.3, emit=.55)
M_GLOW = mat('inner_glow', '#ffb040', emit=3.0)      # ガラスの おくで 光る（ゲームでは 色と 強さを 変える）

# ---------------- 形の 道具 ----------------
def link(o): bpy.context.scene.collection.objects.link(o); return o
def apply(o):
    bpy.context.view_layer.objects.active = o; o.select_set(True); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True); o.select_set(False)
def box_uv(o, scale=1.0):
    """面の 向きで 平らに うつす UV（箱・岩 向け）"""
    me = o.data
    if not me.uv_layers: me.uv_layers.new(name='UVMap')
    uvl = me.uv_layers[0]
    for pl in me.polygons:
        n = pl.normal; ax = max(range(3), key=lambda i: abs(n[i]))
        for li in pl.loop_indices:
            v = me.vertices[me.loops[li].vertex_index].co
            u, w = [(v.y, v.z), (v.x, v.z), (v.x, v.y)][ax]
            uvl.data[li].uv = (u * scale + .5, w * scale + .5)
    return o
PARTS = {'machine': [], 'crank': [], 'inner': [], 'glass': []}
def add(o, m, group='machine', smooth=True, uvscale=None):
    o.data.materials.clear(); o.data.materials.append(m)
    for p in o.data.polygons: p.use_smooth = smooth
    if uvscale: box_uv(o, uvscale)
    PARTS[group].append(o); return o
def cube(m, c, size, group='machine', bevel=0., rot=(0, 0, 0), uvscale=None, smooth=False, rough=0.):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    if bevel: bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=3, affect='EDGES')
    me = bpy.data.meshes.new('c'); bm.to_mesh(me); bm.free(); o = link(bpy.data.objects.new('c', me))
    o.scale = (size[0], size[2], size[1]); o.rotation_euler = (D(rot[0]), D(rot[2]), D(rot[1])); o.location = P(*c); apply(o)
    if rough:
        sub = o.modifiers.new('s', 'SUBSURF'); sub.levels = 2; sub.subdivision_type = 'SIMPLE'; bpy.context.view_layer.objects.active = o; bpy.ops.object.modifier_apply(modifier='s')
        for v in o.data.vertices:
            v.co += v.normal * (noise.noise(v.co * 3.1) * rough + noise.noise(v.co * 9.0) * rough * .35)
    return add(o, m, group, smooth, uvscale)
def sphere(m, c, s, group='machine', rot=(0, 0, 0), seg=24, rough=0., uvscale=None):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=.5)
    me = bpy.data.meshes.new('s'); bm.to_mesh(me); bm.free(); o = link(bpy.data.objects.new('s', me))
    o.scale = (s[0], s[2], s[1]); o.rotation_euler = (D(rot[0]), D(rot[2]), D(rot[1])); o.location = P(*c); apply(o)
    if rough:
        for v in o.data.vertices: v.co += v.normal * (noise.noise(v.co * 4.0 + Vector((c[0], c[1], c[2]))) * rough)
    return add(o, m, group, True, uvscale)
def cylinder(m, a, b, r, r2=None, seg=24, group='machine'):
    a, b = P(*a), P(*b); L = (b - a).length
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r if r2 is None else r2, depth=L)
    me = bpy.data.meshes.new('cy'); bm.to_mesh(me); bm.free(); o = link(bpy.data.objects.new('cy', me))
    o.location = (a + b) / 2; o.rotation_euler = (b - a).to_track_quat('Z', 'Y').to_euler(); apply(o)
    o = add(o, m, group); ax = (b - a).normalized()
    for pl in o.data.polygons:                     # ふた（はしの まるい 面）は 平らに ぬる（まるく かげが つかないように）
        if abs(pl.normal.dot(ax)) > .9: pl.use_smooth = False
    return o
def cone(m, base, tip, r, seg=16, group='machine', bend=None):
    o = cylinder(m, base, tip, r, .002, seg, group)
    if bend:                                   # 先を 少し 曲げる（角）
        b0 = P(*base); bt = P(*tip); L = (bt - b0).length
        for v in o.data.vertices:
            t = max(0, (v.co - b0).dot((bt - b0).normalized()) / L); v.co += P(*bend) * (t * t)
    return o
def arc_tube(m, center, R, r, a0, a1, group, n=48, normal='z'):
    """前を 向いた 輪（ゲームの xy 平面）の 一部。角度は 上が 90°、反時計まわり"""
    cu = bpy.data.curves.new('arc', 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = r; cu.bevel_resolution = 4; cu.use_fill_caps = True
    sp = cu.splines.new('POLY'); sp.points.add(n - 1)
    for i, p in enumerate(sp.points):
        a = D(a0 + (a1 - a0) * i / (n - 1)); v = P(center[0] + math.cos(a) * R, center[1] + math.sin(a) * R, center[2]); p.co = (v.x, v.y, v.z, 1)
    o = link(bpy.data.objects.new('arc', cu)); bpy.context.view_layer.objects.active = o; o.select_set(True); bpy.ops.object.convert(target='MESH'); o.select_set(False)
    o = bpy.context.view_layer.objects.active
    return add(o, m, group)
def prism(m, pts2d, z0, z1, group, smooth=False):
    """ゲームの xy 平面の 多角形を z0〜z1 に のばす"""
    bm = bmesh.new()
    f = [bm.verts.new(P(x, y, z0)) for x, y in pts2d]; b_ = [bm.verts.new(P(x, y, z1)) for x, y in pts2d]
    bm.faces.new(f); bm.faces.new(b_[::-1])
    for i in range(len(pts2d)):
        j = (i + 1) % len(pts2d); bm.faces.new((f[i], f[j], b_[j], b_[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new('pr'); bm.to_mesh(me); bm.free(); o = link(bpy.data.objects.new('pr', me))
    return add(o, m, group, smooth)

# ================= 台座：溶岩の 地面と 岩 =================
bm = bmesh.new(); bmesh.ops.create_circle(bm, cap_ends=True, segments=48, radius=1.0)
me = bpy.data.meshes.new('lava'); bm.to_mesh(me); bm.free(); o = link(bpy.data.objects.new('lava', me))
o.scale = (1.5, 1.4, 1); o.location = P(0, .03, 0); apply(o); add(o, M_LAVA, uvscale=.45)
for k in range(30):                                     # まわりの ごつごつ岩（2重）
    a = k / 30 * 2 * math.pi + random.uniform(-.08, .08); ring = k % 2
    r = (1.08 if ring else 1.28) + random.uniform(-.05, .05); s = random.uniform(.32, .5) * (1.1 if ring else .85)
    sphere(M_ROCK2 if k % 3 else M_ROCK, (math.sin(a) * r * 1.02, s * .3, math.cos(a) * r), (s * 1.3, s * .9, s), rot=(0, math.degrees(a) + random.uniform(-20, 20), 0), seg=14, rough=.09, uvscale=.6)
cube(M_ROCK2, (0, .2, 0), (2.0, .4, 2.0), bevel=.05, uvscale=.5)                  # 本体の 下の 台
# ================= 本体（炎もよう）=================
BW, BY0, BY1 = 1.8, .38, 1.86
cube(M_BODY, (0, (BY0 + BY1) / 2, 0), (BW, BY1 - BY0, BW), bevel=.06)
o = PARTS['machine'][-1]; box_uv(o, 1 / BW * .98)
# 出口（カプセルが 出てくる 穴）：前の 下
cube(M_HOLE, (0, .52, .86), (.62, .26, .12))
cube(M_ROCK2, (0, .37, .93), (.78, .07, .1), bevel=.02, uvscale=1.2)              # 出口の 下の ふち（岩）
cube(M_ROCK2, (0, .67, .93), (.78, .05, .08), bevel=.02, uvscale=1.2)
# ================= ガラス と 中の カプセル =================
GY0, GY1, GW = BY1, 2.98, 1.56
cube(M_ROCK2, (0, GY0 + .03, 0), (BW + .04, .08, BW + .04), bevel=.02, uvscale=.8)  # 本体と ガラスの さかい
cube(M_GLASS, ((0), (GY0 + GY1) / 2, 0), (GW, GY1 - GY0, GW), group='glass', bevel=.05)
for sx in (-1, 1):                                       # ガラスの 角の 細い わく（こい オレンジ）
    for sz in (-1, 1): cylinder(M_BODY, (sx * GW / 2, GY0, sz * GW / 2), (sx * GW / 2, GY1, sz * GW / 2), .035, seg=8)
GC = (0, 2.24, 0)                                         # ガラスの まん中（inner の 原点）
sphere(M_GLOW, (0, 2.05, 0), (.9, .5, .9), group='inner', seg=20)                 # おくの 光
caps = []
for k in range(20):
    for _ in range(40):
        x, z = random.uniform(-.56, .56), random.uniform(-.56, .56); y = 1.98 + (k // 7) * .3 + random.uniform(0, .1)
        if all((x - a) ** 2 + (y - b) ** 2 + (z - c) ** 2 > .3 ** 2 for a, b, c in caps): break
    caps.append((x, y, z))
for (x, y, z) in caps:
    tilt = (random.uniform(-35, 35), random.uniform(0, 360), random.uniform(-35, 35)); r = .17
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=r)
    me = bpy.data.meshes.new('cap'); bm.to_mesh(me); bm.free(); o = link(bpy.data.objects.new('cap', me))
    o.data.materials.append(M_CAP_T); o.data.materials.append(M_CAP_B)
    for pl in o.data.polygons: pl.material_index = 0 if pl.center.z > 0 else 1; pl.use_smooth = True
    o.rotation_euler = (D(tilt[0]), D(tilt[2]), D(tilt[1])); o.location = P(x, y, z); apply(o); PARTS['inner'].append(o)
# ================= 頭（岩の かたまり）・角・きば =================
HY0, HY1 = GY1, 3.56
cube(M_ROCK, (0, (HY0 + HY1) / 2 + .02, 0), (2.25, HY1 - HY0, 2.1), bevel=.08, rough=.045, uvscale=.42)
cube(M_ROCK2, (0, HY0 + .05, 0), (1.9, .12, 1.85), bevel=.03, uvscale=.6)
for sx in (-1, 1):
    sphere(M_ROCK2, (sx * .5, HY1 + .02, -.05), (.42, .2, .42), seg=16, rough=.03, uvscale=.8)       # 角の 根もと
    cone(M_HORN2, (sx * .5, HY1, -.05), (sx * .5, HY1 + .3, -.05), .27, seg=20)
    cone(M_HORN, (sx * .5, HY1 + .2, -.05), (sx * .47, HY1 + .9, -.05), .22, seg=20, bend=(-sx * .08, 0, 0))
    for z in (.98, -.98):                                 # きば（前と うしろ）
        cone(M_FANG, (sx * .44, HY0 + .02, z * .96), (sx * .42, HY0 - .34, z * .96), .085, seg=12)
        cone(M_FANGT, (sx * .425, HY0 - .2, z * .96), (sx * .42, HY0 - .35, z * .96), .05, seg=12)
# ================= ハンドル（C の 形・前に 1つ）=================
HC = (0, 1.26, BW / 2 + .07)
cylinder(M_KNOB, (HC[0], HC[1], BW / 2), (HC[0], HC[1], HC[2] - .02), .3, seg=32)                               # 軸の 台（machine）
arc_tube(M_CYAN, HC, .5, .09, 25, 300, 'crank')                                       # 水色の ふち（うしろ）
arc_tube(M_RED, (HC[0], HC[1], HC[2] + .03), .5, .072, 25, 300, 'crank')              # 赤い 輪
# 矢じるし（上の 右）
a = D(25); ax, ay = HC[0] + math.cos(a) * .5, HC[1] + math.sin(a) * .5
tri = [(ax - .17, ay + .06), (ax + .2, ay + .02), (ax + .02, ay - .27)]
prism(M_CYAN, [(x + (x - ax) * .25, y + (y - ay) * .25) for x, y in tri], HC[2] - .03, HC[2] + .02, 'crank')
prism(M_RED, tri, HC[2] + .02, HC[2] + .1, 'crank')
# しっぽ（下の 右）：四角い はしに 赤い 点 2つ
a = D(300); tx, ty = HC[0] + math.cos(a) * .5, HC[1] + math.sin(a) * .5
cube(M_CYAN, (tx + .02, ty - .02, HC[2] + .01), (.26, .2, .1), group='crank', rot=(0, 0, 30))
cube(M_RED, (tx + .02, ty - .02, HC[2] + .05), (.21, .15, .08), group='crank', rot=(0, 0, 30))
for d_ in (-.05, .05):
    sphere(M_HOLE, (tx + .02 + d_ * .87, ty - .02 + d_ * .5, HC[2] + .1), (.06, .06, .03), group='crank')
# まん中の つまみ（まるい 台 と たての にぎり）
cylinder(M_KNOB, (HC[0], HC[1], HC[2] - .03), (HC[0], HC[1], HC[2] + .06), .24, seg=32, group='crank')
cube(M_GRIP, (HC[0], HC[1], HC[2] + .12), (.1, .36, .12), group='crank', bevel=.025)

# ================= まとめる（グループ ごとに 1つの 物）=================
def join(name, objs, origin=None):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs: o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]; bpy.ops.object.join(); o = bpy.context.active_object; o.name = name; o.data.name = name
    if origin is not None:
        bpy.context.scene.cursor.location = P(*origin); bpy.ops.object.origin_set(type='ORIGIN_CURSOR')
    o.select_set(False); return o
OBJ = {'machine': join('machine', PARTS['machine']), 'glass': join('glass', PARTS['glass'], GC),
       'inner': join('inner', PARTS['inner'], GC), 'crank': join('crank', PARTS['crank'], HC)}
ntri = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in OBJ.values())
bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', export_apply=True, export_yup=True)
bpy.ops.wm.save_as_mainfile(filepath=out.replace('.glb', '.blend'))
print('wrote', out, ntri, 'tris')
