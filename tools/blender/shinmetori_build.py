# シンメトリ仙生：ユーザーの モデル（shinmetori_sensei.py）を 作って、ゲーム用に 部品を 分けて GLB にする
#   形・色は かえない。かえるのは
#    ・うで（袖）と 手を 胴体と べつに する（ゲームで 腕組みを とく・ふりあげる ため）。形は 同じ remesh で つくる
#    ・頭・眼鏡・帽子・胴体・霊体・鬼火 6こ を 動かせる まとまり（空のオブジェクト）に
#    ・眼鏡と 目は 光らせる ため 専用の マテリアル（色は 同じ）
#    ・ゲームで 重くならないように 面を へらす（Decimate）
#   python3 tools/blender/shinmetori_build.py  →  models/shinmetori_sensei.glb
import bpy, os
from mathutils import Vector
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.abspath(os.path.join(HERE, '..', '..', 'models', 'shinmetori_sensei.glb'))
bpy.ops.wm.read_factory_settings(use_empty=True)
src = open(os.path.join(HERE, 'shinmetori_sensei.py'), encoding='utf-8').read()
# 袖と 手は 左右べつべつに（同じ remesh・同じ なめらかさ）
a = "coat=fuse('Sculpted coat and crossed sleeves',['Jacket body','Crossed sleeve','Raised collar'],white,.027,4)"
assert a in src
src = src.replace(a, """for o in list(C.objects):
    if o.name.startswith('Crossed sleeve') or o.name.startswith('Hand'):
        cx = sum((o.matrix_world @ v.co).x for v in o.data.vertices) / max(1, len(o.data.vertices))
        o.name = ('Sleeve' if o.name.startswith('Crossed') else 'Palm') + ('Neg' if cx < 0 else 'Pos')
coat=fuse('Sculpted coat',['Jacket body','Raised collar'],white,.027,4)
fuse('Sleeve R',['SleeveNeg'],white,.027,4); fuse('Sleeve L',['SleevePos'],white,.027,4)""")
a = "fuse('Crossed hands',['Hand'],skin,.018,4)"
assert a in src
src = src.replace(a, "fuse('Hand R',['PalmNeg'],skin,.018,4); fuse('Hand L',['PalmPos'],skin,.018,4)")
exec(compile(src, 'shinmetori_sensei.py', 'exec'), {'__name__': '__main__'})

O = bpy.data.objects
root = O['Boss_Root']
for o in O:
    if o.animation_data: o.animation_data_clear()
root.location = (0, 0, 0)
# 曲線（眼鏡・まゆ・ぬい目など）は メッシュに
for o in list(O):
    if o.type == 'CURVE':
        bpy.ops.object.select_all(action='DESELECT'); o.select_set(True); bpy.context.view_layer.objects.active = o; bpy.ops.object.convert(target='MESH')
bpy.context.view_layer.update()
def center(o): 
    vs = [o.matrix_world @ v.co for v in o.data.vertices]; return sum(vs, Vector()) / max(1, len(vs))
def empty(name, loc, parent):
    e = O.new(name, None); bpy.context.scene.collection.objects.link(e); e.parent = parent
    e.location = parent.matrix_world.inverted() @ Vector(loc); bpy.context.view_layer.update(); return e   # loc は 世界の 位置
def reparent(o, parent):
    mw = o.matrix_world.copy(); o.parent = parent; o.matrix_world = mw
def base(n): return n.split('.')[0]
meshes = [o for o in O if o.type == 'MESH']
# まとまり（前は -Y、上は Z）
body = empty('Body', (0, 0, 2.3), root)
head = empty('Head', (0, 0, 3.3), body)
glasses = empty('Glasses', (0, -.8, 4.0), head)
capg = empty('Cap', (0, 0, 4.4), head)
tail = empty('Tail', (0, 0, 1.35), root)
armR = empty('Arm R', (-1.02, -.12, 3.10), body)
armL = empty('Arm L', (1.02, -.12, 3.10), body)
HEAD = {'Sculpted head and neck', 'Hair back', 'Ear inner', 'Eye', 'Iris', 'Pupil', 'Eye shine', 'Eyebrow', 'Smile', 'Upper eyelid', 'Nostril'}
GLS = {'Glasses frame', 'Glasses arm', 'Glasses bridge'}
CAP = {'Cap crown', 'Cap visor', 'Cap emblem', 'Cap panel seam'}
# 眼鏡と 目は 専用マテリアル（光らせる）
gm = O['Glasses frame'].data.materials[0].copy(); gm.name = 'Glasses'
em = O['Eye'].data.materials[0].copy(); em.name = 'Eye glow'
flames = []
for o in meshes:
    b = base(o.name)
    if o.name == 'Sleeve R' or o.name == 'Hand R': reparent(o, armR)
    elif o.name == 'Sleeve L' or o.name == 'Hand L': reparent(o, armL)
    elif b in GLS: reparent(o, glasses); o.data.materials[0] = gm
    elif b in CAP: reparent(o, capg)
    elif b in HEAD:
        reparent(o, head)
        if b == 'Eye': o.data.materials[0] = em
    elif o.name == 'Continuous ghost tail': reparent(o, tail)
    elif b == 'Aura flame': flames.append(o)
    else: reparent(o, body)
# 鬼火：1つずつ まとまりに（中心が 原点。ゲームで 大きさ・ゆれを べつべつに）
flames.sort(key=lambda o: (center(o).x > 0, -center(o).z))
for i, o in enumerate(flames):
    c = center(o); side = 'L' if c.x > 0 else 'R'; k = i % 3
    e = empty(f'Flame {side}{k}', c, root); reparent(o, e)
# 面を へらす（大きい メッシュだけ）。仕上げの Subsurf は はずす
BIG = {'Sculpted head and neck': 5000, 'Sculpted coat': 5000, 'Continuous ghost tail': 2600, 'Sleeve R': 2000, 'Sleeve L': 2000, 'Hand R': 900, 'Hand L': 900}
for o in [o for o in O if o.type == 'MESH']:
    for m in list(o.modifiers):
        if m.type == 'SUBSURF' and o.name in BIG: o.modifiers.remove(m)
    bpy.context.view_layer.update()
    n = len(o.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.polygons)
    want = BIG.get(o.name, 1400 if base(o.name) == 'Aura flame' else 260)
    if n > want:
        d = o.modifiers.new('Game LOD', 'DECIMATE'); d.ratio = want / n
bpy.context.view_layer.update()
bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', use_selection=False, export_apply=True, export_animations=False, export_yup=True)
print('OK', OUT, os.path.getsize(OUT))
