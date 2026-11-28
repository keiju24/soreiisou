# 救急車（日本の 高規格救急車ふう：白い車体・赤い帯・屋根の赤色灯）を Blender で作り、models/ambulance.glb に書き出す。
#   使い方：python tools/blender/ambulance_build.py models/ambulance.glb   （pip の bpy・Pillow・numpy）
#
#   ゲームの座標（x 右、y 上、z 前）。車の前が +z、地面のまん中が原点。長さ 約5.7m・はば 1.95m・高さ 2.65m（赤色灯まで）
#   ゲームで動かす部品は 別の節にして、回転の中心を その部品の軸に置いてある：
#     wheel_FL・wheel_FR・wheel_RL・wheel_RR（車輪：x 軸で回す）、door_L・door_R（うしろのドア：ちょうつがいで y 軸に回す）
#     lamp_L・lamp_R（屋根の赤色灯：マテリアル lampRedL / lampRedR を 光らせる）、マテリアル headlight（前のライト）、taillight（うしろ）
#   商標や 本物の消防の しるしは つかわない（文字は「救急車」「風見消防」）
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fwb_common import *
import fwb_common as K
from mathutils import Matrix
out = sys.argv[-1] if sys.argv[-1].endswith('.glb') else os.path.join(ROOT, 'models', 'ambulance.glb')
reset()

L0, L1 = -2.85, 2.85          # うしろ・前（z）
HW = .975                      # はばの半分（車体）
WR, AX_F, AX_R, TR = .37, 1.72, -1.5, .84   # 車輪の半径・前の軸・うしろの軸・左右の位置

M = dict(
    body=C('#f6f6f2', .22, .05), body2=C('#e9e9e4', .3), red=C('#d42a2a', .3), red2=C('#a81e1e', .4),
    black=C('#1d1e21', .5), trim=C('#2b2d31', .45), rubber=C('#18181a', .9), rim=C('#c9ced3', .2, .85), rim2=C('#8f959b', .3, .8),
    chrome=C('#d6dadf', .15, .9), under=C('#2a2b2e', .8), plate=C('#f4f2e8', .5), amber=C('#f0a030', .3),
    frost=C('#dfe6ea', .25), white=C('#ffffff', .4),
)
GL = glass('glass', '#22303c', 1.0); GL.node_tree.nodes.get('Principled BSDF').inputs['Roughness'].default_value = .05
HEAD = mat('headlight', hexc('#fffbea'), .1); TAIL = mat('taillight', hexc('#c81818'), .2)
LAMPL = mat('lampRedL', hexc('#e01818'), .15); LAMPR = mat('lampRedR', hexc('#e01818'), .15); LAMPW = mat('lampWhite', hexc('#f4f6ff'), .15)

# 文字のデカール（まわりは すける。ゲームでは名前が txt_ のマテリアルを alphaTest にする）
TXT = {}
def textplane(text, x, y, z, w, h, side, col=(198, 32, 32), size=None):
    key = (text, col)
    if key not in TXT:
        W = 1024; H = max(64, int(W * h / w)); im = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        sz = size or int(H * .8); f = F(sz)
        while d.textlength(text, font=f) > W * .96 and sz > 8: sz -= 2; f = F(sz)
        d.text((W / 2, H / 2), text, font=f, fill=col + (255,), anchor='mm')
        m = mat('txt_%d' % len(TXT), (1, 1, 1), .5, img=to_image('txt_%d' % len(TXT), im))
        nt = m.node_tree; t = [n for n in nt.nodes if n.type == 'TEX_IMAGE'][0]
        nt.links.new(t.outputs['Alpha'], nt.nodes.get('Principled BSDF').inputs['Alpha'])
        try: m.surface_render_method = 'BLENDED'
        except Exception: pass
        TXT[key] = m
    m = TXT[key]; hw, hh = w / 2, h / 2
    # 外から見て 左下・右下・右上・左上（右の向き：+x 面は −z、−x 面は +z、+z 面は +x、−z 面は −x）
    R = {'+x': (0, 0, -1), '-x': (0, 0, 1), '+z': (1, 0, 0), '-z': (-1, 0, 0)}[side]
    pts = [(x - R[0] * hw, y - hh, z - R[2] * hw), (x + R[0] * hw, y - hh, z + R[2] * hw), (x + R[0] * hw, y + hh, z + R[2] * hw), (x - R[0] * hw, y + hh, z - R[2] * hw)]
    quad(m, pts, ((0, 0), (1, 0), (1, 1), (0, 1)), 'txt')

# =====================================================================
#  車体
# =====================================================================
CUR[0] = 'body'
# 下まわり・シャシー
box(M['under'], -.6, .6, .28, .48, L0 + .3, L1 - .35)                   # 車輪の あいだだけ
# うしろの 大きな箱（患者室）：角を丸めた 高い箱
# 車輪の ところは 車体を 半円に くりぬく（タイヤハウス）。下の方は 車輪をよけた 板を ならべる
ARCH_R, SK = WR + .1, 1.0                      # くりぬく半径・ここから上は ふつうの箱
ARCHES = (AX_R, AX_F)
def skirt(x0, x1, y0, z0, z1, m=None):
    """車体の 下の部分（y0〜SK）を z0〜z1 に。車輪のところは 半円の 形に あける"""
    m = m or M['body']; cuts = sorted([(a - ARCH_R, a + ARCH_R, a) for a in ARCHES if a + ARCH_R > z0 and a - ARCH_R < z1])
    z = z0
    for (c0, c1, a) in cuts:
        if c0 > z: box(m, x0, x1, y0, SK, z, c0)
        n = 12
        for k in range(n):                     # アーチの上（細い板を 重ねて 半円に）
            za, zb = c0 + (c1 - c0) * k / n, c0 + (c1 - c0) * (k + 1) / n
            if zb <= z0 or za >= z1: continue
            zm = (za + zb) / 2; dy = math.sqrt(max(0, ARCH_R * ARCH_R - (zm - a) ** 2))
            yb = max(y0, .45 + dy)
            if yb < SK: box(m, x0, x1, yb, SK, max(za, z0), min(zb, z1))
        z = max(z, c1)
    if z < z1: box(m, x0, x1, y0, SK, z, z1)
box(M['body'], -HW, HW, SK, 2.5, L0, 1.05, bevel=.09)
skirt(-HW, HW, .45, L0, 1.05)
# 屋根の前の でっぱり（運転席の上まで）
box(M['body'], -HW + .02, HW - .02, 2.12, 2.5, .9, 1.62, bevel=.09)
# 運転席（キャブ）
box(M['body'], -HW + .01, HW - .01, SK, 1.2, .9, 2.25, bevel=.06)        # 下
skirt(-HW + .01, HW - .01, .45, .9, 2.25)
box(M['body'], -HW + .03, HW - .03, 1.15, 2.14, .95, 1.5, bevel=.06)     # 屋根の下（ドアの上）
# ボンネット（前へ 低く）とフロントのかたむき
quad(M['body'], [(-HW + .05, 1.2, 2.25), (HW - .05, 1.2, 2.25), (HW - .08, 1.06, 2.82), (-HW + .08, 1.06, 2.82)][::-1], name='hood')
box(M['body'], -HW + .05, HW - .05, .5, 1.08, 2.2, 2.84, bevel=.07)
# フロントガラス（ななめ）
ws = [(-HW + .08, 1.22, 2.22), (HW - .08, 1.22, 2.22), (HW - .1, 2.08, 1.55), (-HW + .1, 2.08, 1.55)]
quad(GL, ws[::-1], name='windshield')
for s in (-1, 1):                                                                       # Aピラー
    bar(M['trim'], (s * (HW - .07), 1.2, 2.24), (s * (HW - .09), 2.1, 1.54), .045, 6)
box(M['trim'], -HW + .08, HW - .08, 2.06, 2.13, 1.5, 1.6)
for s in (-1, 1):                                                                       # ワイパー
    bar(M['black'], (s * .45 - .2, 1.24, 2.2), (s * .45 + .25, 1.45, 2.05), .012, 4)
# 運転席の 横の窓・ドア
for s in (-1, 1):
    x = s * (HW + .005)
    quad(GL, [(x, 1.25, 1.0), (x, 1.25, 2.12), (x, 2.02, 1.58), (x, 2.05, 1.0)][::(1 if s > 0 else -1)], name='sidewin')
    box(M['trim'], x - .006, x + .006, .55, 2.06, 1.0, 1.03)                            # ドアの すきま
    box(M['trim'], x - .006, x + .006, .55, 1.2, 2.18, 2.21)
    box(M['chrome'], x + s * .01 - .015, x + s * .01 + .015, 1.05, 1.1, 1.85, 2.05)      # とって
    # ミラー（大きな 四角）
    bar(M['black'], (s * HW, 1.75, 2.12), (s * (HW + .22), 1.85, 2.15), .025, 6)
    box(M['black'], s * (HW + .2) - .05, s * (HW + .2) + .05, 1.6, 2.0, 2.1, 2.2, bevel=.02)
    box(GL, s * (HW + .2) - .04, s * (HW + .2) + .04, 1.63, 1.97, 2.095, 2.1)
# 患者室の 横の窓（くもりガラス）とスライドドア
for s in (-1, 1):
    x = s * (HW + .004)
    box(M['frost'], x - .006, x + .006, 1.55, 2.2, -.4, .75)                            # スライドドアの窓
    box(M['frost'], x - .006, x + .006, 1.6, 2.2, -2.55, -1.75)
    for (z0, z1) in ((-.55, .9),):
        box(M['trim'], x - .007, x + .007, .52, 2.35, z0 - .02, z0); box(M['trim'], x - .007, x + .007, .52, 2.35, z1, z1 + .02)
        box(M['trim'], x - .007, x + .007, 2.33, 2.35, z0, z1)
    box(M['chrome'], x + s * .012 - .015, x + s * .012 + .015, 1.25, 1.3, .55, .8)
    box(M['trim'], x - .008, x + .008, 2.38, 2.42, L0 + .2, .85)                         # 雨どい
# 赤い帯（横・前・うしろ）と 細い帯
for s in (-1, 1):
    x = s * (HW + .006)
    box(M['red'], x - .004, x + .004, 1.05, 1.32, L0 + .05, 2.2)
    box(M['red'], x - .004, x + .004, 1.38, 1.43, L0 + .05, .88)

box(M['red'], -HW + .05, HW - .05, 1.05, 1.32, L0 - .006, L0 + .02)
box(M['red'], -HW + .08, HW - .08, .78, .9, 2.83, 2.86)
# 文字（ラノベPOP v2）
for s in (-1, 1):
    textplane('風情救急', s * (HW + .012), 1.9, -1.15, 1.25, .38, '+x' if s > 0 else '-x')
    textplane('風見消防', s * (HW + .012), 1.185, 1.62, .66, .2, '+x' if s > 0 else '-x', col=(255, 255, 255))
textplane('風情救急', 0, 2.31, 1.63, 1.3, .3, '+z')
textplane('風情救急', 0, 2.33, L0 - .013, 1.0, .24, '-z')
# 前：グリル・ライト・バンパー・ナンバー
box(M['black'], -.62, .62, .62, .98, 2.82, 2.87, bevel=.02)
for k in range(5): box(M['chrome'], -.58, .58, .66 + k * .065, .68 + k * .065, 2.86, 2.88)
for s in (-1, 1):
    box(HEAD, s * .8 - .16, s * .8 + .16, .82, 1.0, 2.8, 2.865, bevel=.02)
    box(M['amber'], s * .8 - .16, s * .8 + .16, .74, .8, 2.8, 2.86)
    box(LAMPL if s < 0 else LAMPR, s * .55 - .07, s * .55 + .07, .66, .74, 2.84, 2.88)          # 前の赤いライト（光る）
box(M['trim'], -HW - .02, HW + .02, .42, .62, 2.72, 2.95, bevel=.05)                   # バンパー
box(M['plate'], -.25, .25, .44, .58, 2.95, 2.96)
textplane('風見 800 す 1-19', 0, .51, 2.962, .46, .11, '+z', col=(40, 74, 40))
# うしろ：テールランプ・バンパー・ステップ
for s in (-1, 1):
    box(TAIL, s * (HW - .1) - .07, s * (HW - .1) + .07, .7, 1.25, L0 - .02, L0 + .02, bevel=.02)
    box(M['amber'], s * (HW - .1) - .07, s * (HW - .1) + .07, .6, .7, L0 - .02, L0 + .02)
    box(LAMPL if s < 0 else LAMPR, s * (HW - .12) - .09, s * (HW - .12) + .09, 2.3, 2.44, L0 - .02, L0 + .03, bevel=.02)   # うしろ上の赤色灯
box(M['trim'], -HW, HW, .32, .5, L0 - .22, L0 + .05, bevel=.03)
box(M['chrome'], -.6, .6, .3, .34, L0 - .45, L0 - .15)                                  # ステップ
box(M['under'], .55, .7, .26, .32, L0 + .1, L0 + .4)                                   # マフラー
cyl(M['chrome'], .62, .29, L0 + .05, .04, .1, 'z', 10)
# タイヤハウス（黒い ふち：くりぬいた 半円に そって）
for z in ARCHES:
    for s_ in (-1, 1):
        x = s_ * (HW + .004)
        for k in range(14):
            a0, a1 = math.pi * k / 14, math.pi * (k + 1) / 14; r = ARCH_R
            y0, y1 = .45 + math.sin(a0) * r, .45 + math.sin(a1) * r; z0, z1 = z + math.cos(a0) * r, z + math.cos(a1) * r
            ro = r + .06; Y0, Y1 = .45 + math.sin(a0) * ro, .45 + math.sin(a1) * ro; Z0, Z1 = z + math.cos(a0) * ro, z + math.cos(a1) * ro
            quad(M['trim'], [(x, y0, z0), (x, y1, z1), (x, Y1, Z1), (x, Y0, Z0)][::(1 if s_ > 0 else -1)], name='arch')

# タイヤハウスの 内がわ（黒い かべと天井。くりぬいた所から 中が見えないように）
for a in ARCHES:
    box(M['under'], -HW + .3, HW - .3, .3, SK, a - ARCH_R, a + ARCH_R)
# 屋根：赤色灯（左右）・サイレン・アンテナ・エアコン
CUR[0] = 'body'
box(M['black'], -.72, .72, 2.5, 2.56, 1.0, 1.42, bevel=.02)
box(M['trim'], -.3, .3, 2.5, 2.6, -1.8, -.8, bevel=.04)                                # 屋根のエアコン
box(M['body2'], -.28, .28, 2.6, 2.7, -1.75, -.85, bevel=.03)
box(M['black'], -.12, .12, 2.56, 2.66, .7, .9, bevel=.02)                               # スピーカー
bar(M['black'], (.7, 2.5, -2.4), (.7, 3.05, -2.45), .012, 4)                             # アンテナ
box(LAMPW, -.18, .18, 2.56, 2.68, 1.08, 1.34, bevel=.03)
for s, nm, m in ((-1, 'lamp_L', LAMPL), (1, 'lamp_R', LAMPR)):
    CUR[0] = nm
    box(m, s * .45 - .25, s * .45 + .25, 2.56, 2.76, 1.06, 1.36, bevel=.05)
    box(M['chrome'], s * .45 - .27, s * .45 + .27, 2.555, 2.57, 1.04, 1.38)
CUR[0] = 'body'

# =====================================================================
#  車輪（4つ。それぞれ 軸を中心に作る）
# =====================================================================
def wheel(name, s):
    CUR[0] = name
    cyl(M['rubber'], 0, 0, 0, WR, .26, 'x', 32)
    for k in range(16):                                                                  # タイヤの みぞ
        a = k / 16 * math.tau; y, z = math.sin(a) * WR, math.cos(a) * WR
    cyl(M['rim'], s * .131, 0, 0, .24, .01, 'x', 24); cyl(M['rim2'], s * .136, 0, 0, .1, .02, 'x', 16)
    for k in range(6):
        a = k / 6 * math.tau; bar(M['rim'], (s * .135, math.sin(a) * .09, math.cos(a) * .09), (s * .135, math.sin(a) * .22, math.cos(a) * .22), .022, 5)
    for k in range(6):
        a = k / 6 * math.tau + .3; ball(M['chrome'], s * .145, math.sin(a) * .06, math.cos(a) * .06, .012, .012, .012, 6)
WHEELS = {'wheel_FL': (-TR, AX_F, -1), 'wheel_FR': (TR, AX_F, 1), 'wheel_RL': (-TR, AX_R, -1), 'wheel_RR': (TR, AX_R, 1)}
for nm, (x, z, s) in WHEELS.items(): wheel(nm, s)

# =====================================================================
#  うしろのドア（観音びらき：ちょうつがいを 原点に）
# =====================================================================
def door(name, s):
    CUR[0] = name
    w = HW - .02
    box(M['body'], -s * w, 0, .5, 2.16, -.06, 0, bevel=.02)                              # ドア（ちょうつがいから まん中へ）
    box(M['red'], -s * w, 0, 1.05, 1.32, -.07, -.06)
    box(M['frost'], -s * (w - .12), -s * .18, 1.5, 2.05, -.075, -.06)
    box(M['chrome'], -s * (w - .1) - .02, -s * (w - .1) + .02, 1.2, 1.4, -.1, -.06)
    box(M['trim'], -s * w - .01, -s * w + .01, .5, 2.16, -.07, -.05)
door('door_L', -1); door('door_R', 1)

# =====================================================================
#  書き出し：部品ごとに 1つのメッシュ。車輪とドアは 回す中心を 節の位置に
# =====================================================================
PIVOT = {nm: (x, WR + .08, z) for nm, (x, z, s) in WHEELS.items()}
PIVOT.update({'door_L': (-(HW - .02) - 0, 0, L0 - .005), 'door_R': ((HW - .02), 0, L0 - .005)})
# ドアは ちょうつがい（外がわの はし）を原点に作ったので、原点を外がわに置く：door_L は x = −HW のところ
PIVOT['door_L'] = (-(HW - .02), 0, L0 - .005); PIVOT['door_R'] = ((HW - .02), 0, L0 - .005)
ROOTE = bpy.data.objects.new('Ambulance', None); bpy.context.scene.collection.objects.link(ROOTE)
for name, c in K.COLS.items():
    objs = [o for o in c.objects if o.type == 'MESH']
    if not objs: continue
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs: o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]; bpy.ops.object.join()
    j = bpy.context.active_object; j.name = name + '_mesh'
    e = bpy.data.objects.new(name, None); c.objects.link(e); e.parent = ROOTE; j.parent = e
    if name in PIVOT:
        px, py, pz = PIVOT[name]
        if name.startswith('door'):
            # ドアの形は x が 0（ちょうつがい）から内がわへ 作ってあるので、置き場所だけ ずらす
            e.location = P(px, py, pz)
        else:
            e.location = P(px, py, pz)        # 車輪は 原点（軸）で作ったので そのまま
    print(name, len(j.data.vertices))
bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', export_apply=True, export_yup=True, export_image_format='AUTO')
print('wrote', out)
