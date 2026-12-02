# 屋上の ガシャマシン「コケのついた 石の ガチャマシン」：もらった デザイン（models/src/gacha_flow.png の 左上）から 作る 3D モデル
#   使い方：python tools/blender/gacha_stone_build.py models/gacha_machine.glb   （pip の bpy でも、Blender の Python でもよい）
# ・石の 台（まわりに 平たい 石と 草）→ 少し 下ひろがりの 石の 本体（前に まるい 石の ハンドル、下に 四角い 出口）
#   → すきとおった ガラスの 箱 → 石の ふた。あちこちに コケと ひび
# ・ゲームで 動かす 部品は 別の 物（ノード）：crank（ハンドル）・inner（ガラスの 中の カプセル）・glass・machine（のこり）
# ・前は Blender の −Y（ゲームの +Z）。高さ 約 3.4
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

def stone_img(W=512, seed=1, moss=.0):
    """石：灰色に すこし 緑。ひび と 石の つなぎめ。moss（0〜1）で コケの 多さ"""
    n = fbm(W, 6, seed); n2 = fbm(W, 3, seed + 3)
    base = np.array([138, 140, 126]); dark = np.array([88, 92, 80])
    c = dark + (base - dark) * (.3 + .7 * n[..., None]); c = c * (.9 + .2 * n2[..., None])
    if moss:
        m = fbm(W, 5, seed + 11); mk = np.clip((m - (.62 - moss * .3)) * 6, 0, 1)[..., None]
        mc = np.array([92, 120, 48]) * (.8 + .4 * fbm(W, 6, seed + 5)[..., None])
        c = c * (1 - mk) + mc * mk
    im = Image.fromarray(np.clip(c, 0, 255).astype(np.uint8)); d = ImageDraw.Draw(im); rnd = random.Random(seed)
    for _ in range(16):
        x, y = rnd.uniform(0, W), rnd.uniform(0, W); a = rnd.uniform(0, 6.28); pts = [(x, y)]
        for k in range(rnd.randint(4, 8)):
            a += rnd.uniform(-.6, .6); x += math.cos(a) * rnd.uniform(10, 26); y += math.sin(a) * rnd.uniform(10, 26); pts.append((x, y))
        d.line(pts, fill=(58, 60, 52), width=rnd.randint(1, 3))
    return im.filter(ImageFilter.GaussianBlur(.6))
def blocks_img(W=512, seed=2):
    """本体：石を 積んだ つなぎめ（横 2だん）＋ コケ"""
    im = stone_img(W, seed, .55); d = ImageDraw.Draw(im)
    for y in (W * .34, W * .68): d.line([(0, y), (W, y)], fill=(70, 72, 62), width=5)
    for y0, y1, off in ((0, W * .34, 0), (W * .34, W * .68, .5), (W * .68, W, 0)):
        for k in range(3): x = (k + off) * W / 3; d.line([(x, y0), (x, y1)], fill=(70, 72, 62), width=5)
    return im.filter(ImageFilter.GaussianBlur(.8))
M_STONE = mat('stone', img=to_image('stone', stone_img(512, 1, .35)), rough=.92)
M_STONE2 = mat('stone_moss', img=to_image('stone2', stone_img(512, 4, .75)), rough=.95)
M_BLOCK = mat('stone_block', img=to_image('blocks', blocks_img()), rough=.92)
M_MOSS = mat('moss', '#5e7c2e', rough=1.0); M_MOSS2 = mat('moss2', '#78963a', rough=1.0)
M_GRASS = mat('grass', '#4f8a2a', rough=.9); M_GRASS2 = mat('grass2', '#6aa83a', rough=.9)
M_HOLE = mat('hole', '#101210', rough=.95)
M_GLASS = mat('glass', '#d8ecef', rough=.05, emit_col='#ffffff', emit=.05, alpha=.22)
M_CAP_T = mat('cap_top', '#4a5ce0', rough=.3, emit=.3); M_CAP_B = mat('cap_bot', '#e4def0', rough=.3, emit=.2)
M_CAP_T2 = mat('cap_top2', '#9a5ce0', rough=.3, emit=.3); M_CAP_T3 = mat('cap_top3', '#f2c230', rough=.3, emit=.3)
M_GLOW = mat('inner_glow', '#ffb040', emit=3.0)      # ガラスの おくで 光る（ゲームでは 色と 強さを 変える）
M_METAL = mat('knob', '#5a5e58', rough=.5, metal=.4)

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


def moss_clump(c, s, n=6, group='machine'):
    """コケの かたまり：小さな ふくらみを いくつか"""
    for k in range(n):
        sphere(random.choice((M_MOSS, M_MOSS2)), (c[0] + random.uniform(-s[0], s[0]) * .5, c[1] + random.uniform(0, s[1]) * .3, c[2] + random.uniform(-s[2], s[2]) * .5),
               (s[0] * random.uniform(.35, .6), s[1] * random.uniform(.5, .9), s[2] * random.uniform(.35, .6)), seg=10, rough=.02, group=group)
def tapered(m, y0, y1, w0, w1, d0, d1, bevel=.04, uvs=None):
    """下が ひろい 四角の 台（石の 本体）"""
    o = cube(m, (0, (y0 + y1) / 2, 0), (1, y1 - y0, 1), bevel=0)
    for v in o.data.vertices:
        t = (v.co.z - y0) / (y1 - y0)                        # Blender の z = ゲームの y
        w = w0 + (w1 - w0) * t; dd = d0 + (d1 - d0) * t
        v.co.x *= w; v.co.y *= dd
    if bevel:
        bpy.context.view_layer.objects.active = o; mod = o.modifiers.new('b', 'BEVEL'); mod.width = bevel; mod.segments = 2; bpy.ops.object.modifier_apply(modifier='b')
    if uvs: box_uv(o, uvs)
    return o
# ================= 地面：石だたみ・石・草 =================
for k in range(16):                                      # まわりの 平たい 石
    a = k / 16 * 2 * math.pi + random.uniform(-.1, .1); r = random.uniform(1.15, 1.45)
    cube(random.choice((M_STONE, M_STONE2)), (math.sin(a) * r, .09, math.cos(a) * r), (random.uniform(.45, .7), random.uniform(.14, .22), random.uniform(.35, .5)),
         rot=(random.uniform(-4, 4), math.degrees(a) + random.uniform(-15, 15), random.uniform(-4, 4)), bevel=.05, rough=.03, uvscale=.8)
cube(M_STONE, (0, .1, 0), (2.2, .2, 2.0), bevel=.05, rough=.02, uvscale=.5)           # 本体の 下の 石の 台
for k in range(34):                                      # 草（細い 葉が 何本も）
    a = random.uniform(0, 2 * math.pi); r = random.uniform(.95, 1.6)
    if abs(math.sin(a)) < .35 and math.cos(a) > 0 and r < 1.35: continue      # 前の まん中は あける（カプセルの 通り道）
    bx, bz = math.sin(a) * r, math.cos(a) * r
    for j in range(random.randint(3, 6)):
        h = random.uniform(.25, .6); lean = random.uniform(-.25, .25)
        cone(random.choice((M_GRASS, M_GRASS2)), (bx + random.uniform(-.06, .06), .05, bz + random.uniform(-.06, .06)), (bx + lean, .05 + h, bz + random.uniform(-.2, .2)), .035, seg=5)
# ================= 本体（石・少し 下ひろがり）=================
BY0, BY1 = .2, 1.78
tapered(M_BLOCK, BY0, BY1, 1.95, 1.72, 1.85, 1.62, uvs=.5)
cube(M_STONE, (0, BY1 + .05, 0), (1.86, .12, 1.76), bevel=.03, uvscale=.6)               # 上の ふち
moss_clump((-.7, BY1 + .1, .7), (.5, .14, .4)); moss_clump((.75, BY1 + .1, -.6), (.5, .14, .5)); moss_clump((.85, .4, .8), (.3, .4, .25), 4)
moss_clump((-.9, .3, .3), (.25, .5, .5), 5)
# 出口（四角い 穴）と 石の わく
cube(M_HOLE, (0, .5, .9), (.9, .5, .16))
cube(M_STONE, (0, .79, .97), (1.1, .09, .12), bevel=.02, uvscale=1)
for sx in (-1, 1): cube(M_STONE, (sx * .5, .5, .97), (.1, .56, .12), bevel=.02, uvscale=1)
cube(M_STONE, (0, .23, 1.0), (1.1, .07, .2), bevel=.02, uvscale=1)          # 出口の 下の 石（カプセルが 出る 台）
# てっぺんの 小さな つまみ（デザインの 本体の 上）
cylinder(M_METAL, (0, BY1 + .1, .3), (0, BY1 + .2, .3), .07, seg=12); sphere(M_METAL, (0, BY1 + .22, .3), (.12, .08, .12), seg=12)
# ================= ガラス と 中の カプセル =================
GY0, GY1, GW = BY1 + .11, 2.95, 1.5
cube(M_GLASS, (0, (GY0 + GY1) / 2, 0), (GW, GY1 - GY0, GW), group='glass', bevel=.03)
for sx in (-1, 1):
    for sz in (-1, 1): cube(M_STONE, (sx * GW / 2, (GY0 + GY1) / 2, sz * GW / 2), (.09, GY1 - GY0, .09), uvscale=1.5)
GC = (0, 2.3, 0)
sphere(M_GLOW, (0, GY0 + .12, 0), (.55, .14, .55), group='inner', seg=16)
caps = []
for k in range(10):
    for _ in range(40):
        x, z = random.uniform(-.5, .5), random.uniform(-.5, .5); y = GY0 + .18 + (k // 6) * .3 + random.uniform(0, .06)
        if all((x - a) ** 2 + (y - b) ** 2 + (z - c) ** 2 > .32 ** 2 for a, b, c in caps): break
    caps.append((x, y, z))
for i, (x, y, z) in enumerate(caps):
    tilt = (random.uniform(-35, 35), random.uniform(0, 360), random.uniform(-35, 35)); r = .17
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=r)
    me = bpy.data.meshes.new('cap'); bm.to_mesh(me); bm.free(); o = link(bpy.data.objects.new('cap', me))
    o.data.materials.append((M_CAP_T, M_CAP_T2, M_CAP_T3)[i % 3]); o.data.materials.append(M_CAP_B)
    for pl in o.data.polygons: pl.material_index = 0 if pl.center.z > 0 else 1; pl.use_smooth = True
    o.rotation_euler = (D(tilt[0]), D(tilt[2]), D(tilt[1])); o.location = P(x, y, z); apply(o); PARTS['inner'].append(o)
# ================= ふた（石）=================
HY0, HY1 = GY1, 3.42
cube(M_STONE2, (0, (HY0 + HY1) / 2, 0), (1.95, HY1 - HY0, 1.85), bevel=.06, rough=.03, uvscale=.45)
cube(M_STONE, (0, HY0 + .03, 0), (1.7, .08, 1.62), bevel=.02, uvscale=.6)
moss_clump((-.55, HY1, .5), (.6, .12, .45), 7); moss_clump((.6, HY1, -.4), (.5, .1, .5), 6); moss_clump((.85, HY1 - .15, .85), (.25, .3, .2), 4)
# ================= ハンドル（まるい 石の 円板に たての にぎり）=================
HC = (0, 1.33, .94)
cylinder(M_STONE, (HC[0], HC[1], .82), (HC[0], HC[1], .9), .42, seg=40)                   # 台（machine）
cylinder(M_STONE2, (HC[0], HC[1], .88), (HC[0], HC[1], .98), .37, seg=40, group='crank')
cylinder(M_STONE, (HC[0], HC[1], .97), (HC[0], HC[1], 1.0), .3, seg=40, group='crank')
cylinder(M_STONE, (HC[0], HC[1], .99), (HC[0], HC[1], 1.02), .21, seg=40, group='crank')
cube(M_STONE2, (HC[0], HC[1], 1.06), (.12, .42, .12), group='crank', bevel=.03, uvscale=1.5)   # にぎり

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

