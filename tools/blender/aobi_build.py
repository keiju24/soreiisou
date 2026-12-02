# 新キャラ「アオビ」（仮の名前）：もらった キャラクター設定図（models/src/aobi_sheet.png）から 作る 3D モデル。島犬隊の 初期キャラ
#   使い方：python tools/blender/aobi_build.py models/aobi.glb   （pip の bpy でも、Blender の Python でもよい）
# ・人の顔の 大きな頭（顔の絵は 設定図の 大きな絵から 切りぬいて はる）、黒い かみ、まゆの 上に 青い 炎、光る 目
# ・クリーム色の ずんぐりした 体、お腹に 青い うずまき、わき腹に 赤い うずまき、うしろに 青い 小さな しっぽ
# ・うずまきもようの 緑の マント（肩）、手は 胸の 前で 合わせている
# ・骨：coil（腰・根っこ） body head arm.L arm.R fist.L fist.R leg.L leg.R tail1.L tail2.L
# ・前は Blender の −Y（ゲームの +Z）。背の高さ 約 1.75
import bpy, bmesh, sys, os, math, random
import numpy as np
from mathutils import Vector, Matrix, noise
from PIL import Image, ImageDraw, ImageFilter
D = math.radians
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
out = sys.argv[-1] if sys.argv[-1].endswith('.glb') else os.path.join(ROOT, 'models', 'aobi.glb')
bpy.ops.wm.read_factory_settings(use_empty=True)
random.seed(13)
def P(x, y, z): return Vector((x, -z, y))          # ゲームの座標（x 右・y 上・z 前）→ Blender
def to_image(name, pil):
    pil = pil.convert('RGBA'); w, h = pil.size
    a = np.asarray(pil, dtype=np.float32)[::-1] / 255.0
    img = bpy.data.images.new(name, w, h, alpha=True); img.pixels.foreach_set(a.ravel()); img.file_format = 'PNG'; img.pack(); return img
SHEET = Image.open(os.path.join(ROOT, 'models', 'src', 'aobi_sheet.png')).convert('RGB')
SKIN = (240, 184, 146); HAIR = (34, 34, 40); CREAM = (238, 226, 206)
# 顔の絵：大きな絵の 顔（まん中 x=185・目 y=202）。まわりは 肌の色に なじませる
FCX, FCY, FS = 185, 228, 232                 # 切りぬく 四角の まん中 と 大きさ（設定図の px）
def face_img():
    K = 4; crop = SHEET.crop((FCX - FS // 2, FCY - FS // 2, FCX + FS // 2, FCY + FS // 2)).resize((FS * K, FS * K), Image.LANCZOS)
    W = FS * K; im = Image.new('RGB', (W, W), SKIN)
    m = Image.new('L', (W, W), 0); d = ImageDraw.Draw(m)
    def Q(x, y): return ((x - (FCX - FS / 2)) * K, (y - (FCY - FS / 2)) * K)
    d.ellipse([*Q(104, 118), *Q(266, 336)], fill=255)                     # 顔の 肌の ところ
    m = m.filter(ImageFilter.GaussianBlur(5 * K))
    im.paste(crop, (0, 0), m); return im
def swirl_img(fg, bg, W=256, turns=2.6, lw=16, ring=True):
    im = Image.new('RGBA', (W, W), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    if bg: d.ellipse([4, 4, W - 4, W - 4], fill=bg)
    pts = []
    for k in range(240):
        t = k / 239; a = t * math.pi * 2 * turns; r = 6 + t * (W * .42 - 6)
        pts.append((W / 2 + math.cos(a) * r, W / 2 + math.sin(a) * r))
    d.line(pts, fill=fg, width=lw, joint='curve')
    return im.filter(ImageFilter.GaussianBlur(1))
def cape_img():
    W = 512; im = Image.new('RGB', (W, W), (98, 128, 52)); d = ImageDraw.Draw(im)
    sw = swirl_img((214, 220, 160, 255), None, 150, 2.2, 14)
    for (x, y) in [(60, 80), (250, 60), (430, 120), (140, 260), (340, 280), (60, 440), (250, 450), (450, 400)]:
        for ox in (-W, 0, W): im.paste(sw, (x - 75 + ox, y - 75), sw)
    d = ImageDraw.Draw(im); d.rectangle([0, W - 22, W, W], fill=(70, 96, 36))
    return im.filter(ImageFilter.GaussianBlur(.6))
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
M_FACE = mat('face', img=to_image('face', face_img()), rough=.6)
M_SKIN = mat('skin', '#f0b892', rough=.6)
M_HAIR = mat('hair', '#22222a', rough=.75)
M_CREAM = mat('cream', '#eee2ce', rough=.65)
M_CAPE = mat('cape', img=to_image('cape', cape_img()), rough=.75)
M_CAPE_IN = mat('cape_in', '#56742c', rough=.8)
M_BELLY = mat('belly', img=to_image('belly', swirl_img((70, 128, 190, 255), (128, 186, 232, 255), 256, 2.4, 14)), rough=.6)
M_RSWIRL = mat('rswirl', img=to_image('rswirl', swirl_img((186, 62, 46, 255), (238, 226, 206, 255), 256, 2.2, 22)), rough=.6)
M_TAIL = mat('tail', '#3d6aa8', rough=.6)
M_FLAME = mat('flame', '#5cc0ff', rough=.3, emit=1.6); M_FLAME2 = mat('flame2', '#2f8fe0', rough=.3, emit=1.4)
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
def disc(m, bone, c, r, tilt_y=0, push=0.):
    """体の 前・横に はる まるい もよう（うすい 円板）。tilt_y：たての じくの 向き（0 が 前）"""
    bm = bmesh.new(); bmesh.ops.create_circle(bm, cap_ends=True, segments=40, radius=r); uv = bm.loops.layers.uv.new('UVMap')
    for f in bm.faces:
        for l in f.loops: l[uv].uv = (l.vert.co.x / (2 * r) + .5, l.vert.co.y / (2 * r) + .5)
    me = bpy.data.meshes.new('d'); bm.to_mesh(me); bm.free(); o = link(bpy.data.objects.new('d', me))
    for v in o.data.vertices:                     # 体の まるみに そわせる（まん中を 少し 前へ）
        v.co.z += (1 - (v.co.x ** 2 + v.co.y ** 2) / (r * r)) * push
    o.rotation_euler = (D(90), 0, D(tilt_y)); o.location = P(*c)
    bpy.context.view_layer.objects.active = o; o.select_set(True); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True); o.select_set(False)
    return add(o, m, bone)
# ================= 頭（大きな 顔）=================
HY, HW, HH, HD = 1.33, .37, .4, .35
def head():
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=64, v_segments=40, radius=1.0); uv = bm.loops.layers.uv.new('UVMap')
    for v in bm.verts:
        z = v.co.z; w = 1 - .22 * max(0, -z) ** 1.6        # あごへ 少し 細く
        v.co = Vector((v.co.x * HW * w, v.co.y * HD * (1 - .1 * max(0, -z)), z * HH))
        if v.co.y < 0:                                   # 前：鼻・ほお を 少し 前へ
            v.co.y -= .03 * math.exp(-((v.co.x / .07) ** 2 + ((v.co.z + .03) / .08) ** 2)) + .015 * math.exp(-((abs(v.co.x) - .19) / .1) ** 2 - ((v.co.z + .08) / .12) ** 2)
    # 顔の 絵：大きな 絵の 1px = 頭の はば / 顔の はば（設定図で 顔の はば 162px → 頭の はば の 0.86）
    sc = (2 * HW * .86) / 162
    for f in bm.faces:
        for l in f.loops:
            x, z = l.vert.co.x, l.vert.co.z
            px = FCX + x / sc; py = 202 - (z - .05) / sc        # 目の 高さ（y=202）を 頭の まん中より 少し 上に
            l[uv].uv = ((px - (FCX - FS / 2)) / FS, 1 - (py - (FCY - FS / 2)) / FS)
    me = bpy.data.meshes.new('head'); bm.to_mesh(me); bm.free(); o = link(bpy.data.objects.new('head', me))
    o.location = P(0, HY, 0)
    bpy.context.view_layer.objects.active = o; o.select_set(True); bpy.ops.object.transform_apply(location=True); o.select_set(False)
    o = add(o, M_FACE, 'head'); o.data.materials.append(M_SKIN)
    for pl in o.data.polygons:
        if pl.normal.y > -.25: pl.material_index = 1          # 前を むいた 面だけ 絵
    return o
HEAD_OBJ = head()
# かみ：頭より 少し 大きい 殻を 生えぎわで 切る ＋ とがった 房
def hairline(v, R):
    t = max(0, min(1, -v.co.y / R * 1.6 + .25)); t = t * t * (3 - 2 * t)     # 0 うしろ … 1 前
    side = abs(v.co.x) / R
    return R * (-.45 + .95 * t - .1 * side * t)
bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=72, v_segments=40, radius=1.0)
for v in bm.verts: v.co = Vector((v.co.x * HW * 1.07, v.co.y * HD * 1.08, v.co.z * HH * 1.06 + .02))
bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < hairline(v, HH)], context='VERTS')
for v in bm.verts:                                       # ぼさっと させる
    v.co += v.normal * (noise.noise(v.co * 14) * .018)
me = bpy.data.meshes.new('hair'); bm.to_mesh(me); bm.free(); o = link(bpy.data.objects.new('hair', me)); o.location = P(0, HY, 0)
bpy.context.view_layer.objects.active = o; o.select_set(True); bpy.ops.object.transform_apply(location=True); o.select_set(False)
o.modifiers.new('t', 'SOLIDIFY').thickness = .02; add(o, M_HAIR, 'head')
for k in range(18):                                      # 房
    a = random.uniform(-math.pi, math.pi); e = random.uniform(.15, 1.0)
    d = Vector((math.sin(a) * math.cos(e * 1.3), math.sin(e * 1.3) + .1, math.cos(a) * math.cos(e * 1.3) * .9)).normalized()
    if d.z > .55 and d.y < .7: continue                  # 顔の 前は よける
    base = (d.x * HW * 1.0, HY + d.y * HH * 1.0 + .02, d.z * HD * 1.0)
    tip = (base[0] + d.x * .07 + random.uniform(-.02, .02), base[1] + d.y * .05 + .02, base[2] + d.z * .06 - .03)
    cone(M_HAIR, 'head', base, tip, .06, seg=8)
# 前がみ（おでこの 上に 少し）
for k, x in enumerate((-.2, -.08, .05, .17)):
    cone(M_HAIR, 'head', (x, HY + .3, .22), (x + .03 * (1 if k % 2 else -1), HY + .2, .33), .06, seg=8)
# まゆの 上の 青い 炎（3D。光る）
for sd in (-1, 1):
    x0 = sd * .115
    for k, (dx, h, r, m) in enumerate([(0, .15, .05, M_FLAME), (sd * .035, .09, .034, M_FLAME2)]):
        sphere(m, 'head', (x0 + dx, HY + .13, .33 - k * .01), (r * 2.2, r * 1.6, r * 1.2))
        cone(m, 'head', (x0 + dx, HY + .14, .33 - k * .01), (x0 + dx - sd * .025, HY + .14 + h, .31 - k * .01), r, seg=12)
# ================= 体（ずんぐり）=================
def pear():
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=32, radius=1.0)
    for v in bm.verts:
        t = (v.co.z + 1) / 2
        w = .3 * (1.02 - .22 * t * t); dpt = .25 * (1.02 - .2 * t * t)
        v.co = Vector((v.co.x * w, v.co.y * dpt, v.co.z * .42))
    me = bpy.data.meshes.new('body'); bm.to_mesh(me); bm.free(); o = link(bpy.data.objects.new('body', me))
    o.location = P(0, .6, 0)
    bpy.context.view_layer.objects.active = o; o.select_set(True); bpy.ops.object.transform_apply(location=True); o.select_set(False)
    return add(o, M_CREAM, 'body')
pear()
disc(M_BELLY, 'body', (0, .52, .245), .17, push=.02)                      # お腹の 青い うずまき
for sd in (-1, 1): disc(M_RSWIRL, 'body', (sd * .285, .43, .03), .075, tilt_y=-sd * 82, push=.008)   # わき腹の 赤い うずまき
# しっぽ（青い 小さな しずく）
cone(M_TAIL, 'coil', (0, .3, -.18), (.02, .14, -.32), .07, seg=12)
sphere(M_TAIL, 'coil', (0, .3, -.18), (.14, .14, .14))
# 足（みじかい）
for sd, side in ((-1, 'R'), (1, 'L')):
    b = 'leg.' + side
    cylinder(M_CREAM, b, (sd * .14, .3, 0), (sd * .15, .06, .01), .1, .095)
    sphere(M_CREAM, b, (sd * .15, .05, .05), (.22, .1, .27))
    for i in range(3): sphere(M_CREAM, b, (sd * .15 + (i - 1) * .055, .045, .17), (.06, .06, .06))
# マント（肩：うずまき もようの 緑。前は 手の 上で とじる）
def cape():
    ns, nr = 56, 8; bm = bmesh.new(); uv = bm.loops.layers.uv.new('UVMap'); rings = []
    for i in range(nr + 1):
        t = i / nr; row = []
        for k in range(ns):
            a = k / ns * 2 * math.pi                     # 0 が 前
            hem = .68 + .1 * max(0, math.cos(a))         # 前は 少し 短い
            y = 1.02 - (1.02 - hem) * t
            r = .2 + .2 * math.sin(min(1, t * 1.3) * math.pi / 2) + .02 * t
            row.append(bm.verts.new(P(math.sin(a) * r * 1.05, y, math.cos(a) * r * .95)))
        rings.append(row)
    for i in range(nr):
        for k in range(ns):
            a = (k + .5) / ns * 2 * math.pi
            if math.cos(a) > .8 and i > 1: continue           # 前の まん中は あける
            k2 = (k + 1) % ns; f = bm.faces.new((rings[i][k], rings[i][k2], rings[i + 1][k2], rings[i + 1][k]))
            for l, (kk, ii) in zip(f.loops, [(k, i), (k + 1, i), (k + 1, i + 1), (k, i + 1)]): l[uv].uv = (kk / ns * 3, 1 - ii / nr)
    o = bm_obj(bm, 'cape', M_CAPE, 'body'); o.modifiers.new('t', 'SOLIDIFY').thickness = .025
    return o
cape()
# うで と 合わせた 手（胸の 前）
for sd, side in ((-1, 'R'), (1, 'L')):
    b = 'arm.' + side
    cylinder(M_CREAM, b, (sd * .3, .88, .02), (sd * .14, .8, .24), .075, .07)
    sphere(M_CREAM, b, (sd * .055, .86, .29), (.12, .2, .13), rot=(0, sd * 20, sd * -12))
    for i in range(3): sphere(M_CREAM, b, (sd * .03, .96 - i * .045, .32 + i * .005), (.06, .055, .06))
coil = [(0, .5, -.3)]
tail = [(0, .5, -.3), (0, .45, -.5), (0, .4, -.6), (0, .35, -.7)]
HIP = .32

# ---------------- まとめて、骨を入れる ----------------
bpy.ops.object.select_all(action='DESELECT')
for o in PARTS: o.select_set(True)
bpy.context.view_layer.objects.active = HEAD_OBJ; bpy.ops.object.join(); mesh = bpy.context.active_object; mesh.name = 'aobi'   # 頭を基準に（顔の写真の UV を のこす）
arm = bpy.data.armatures.new('aobi_rig'); rig = bpy.data.objects.new('rig', arm); bpy.context.scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode='EDIT')
def bone(n, h, t, parent=None):
    b = arm.edit_bones.new(n); b.head = P(*h); b.tail = P(*t); b.roll = 0
    if parent: b.parent = arm.edit_bones[parent]
bone('coil', (0, .25, 0), (0, .45, 0))   # 腰（根っこ）
bone('body', (0, .47, 0), (0, .98, 0), 'coil')
bone('head', (0, 1.0, 0), (0, 1.75, 0), 'body')
for s, side in ((-1, 'R'), (1, 'L')):
    bone('arm.' + side, (s * .3, .9, .02), (s * .06, .86, .29), 'body')
    bone('leg.' + side, (s * .14, HIP, 0), (s * .15, .02, .02), 'coil')
    bone('fist.' + side, (s * .06, .86, .29), (s * .06, .7, .29), 'arm.' + side)   # 手の位置（戦闘のエフェクト用）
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
rig.scale = (1.0, 1.0, 1.0)            # 高さ 約1.75          # 高さ 約2.1（ほかの隊員 約1.8 より ひとまわり大きい）

n = len(mesh.data.vertices)
bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', export_animation_mode='ACTIONS', export_force_sampling=True,
                          export_apply=True, export_yup=True, export_skins=True, export_def_bones=False)
bpy.ops.wm.save_as_mainfile(filepath=out.replace('.glb', '.blend'))
print('wrote', out, n, 'verts')



