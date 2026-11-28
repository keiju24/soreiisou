# 見回り袋：ユーザーの モデル（mimawari_bukuro.py）を そのまま作り、ゲーム用に 部品の親子だけ ととのえて GLB にする
#   形・色・大きさは かえない。かえるのは「動かすための まとまり（空のオブジェクト）」と アニメの キーだけ
#   python3 tools/blender/mimawari_build.py  →  models/mimawari_bukuro.glb
import bpy, os, runpy
from mathutils import Vector
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', '..', 'models', 'mimawari_bukuro.glb')
runpy.run_path(os.path.join(HERE, 'mimawari_bukuro.py'), run_name='__main__')
O = bpy.data.objects
root = O['Mimawari_Bukuro']
# アニメの キーは ゲーム側で 動かすので 消す（root の 浮き 0.20 も もどす）
for o in O:
    if o.animation_data: o.animation_data_clear()
root.location = (0, 0, 0)
for o in O:
    if o.type == 'EMPTY' and o.name.startswith('Arm pivot'): o.rotation_euler = (0, 0, 0)
O['Handle pivot'].rotation_euler = (0, 0, 0)
bpy.context.view_layer.update()

def empty(name, loc, parent):
    e = O.new(name, None); bpy.context.collection.objects.link(e); e.parent = parent; e.location = loc; return e
def reparent(o, parent):
    mw = o.matrix_world.copy(); o.parent = parent; o.matrix_world = mw
# 目：Eye（位置）→ まぶたのふち ＋ Eye open（まばたきで たてに つぶす）→ 白目 ＋ Iris pivot（視線）→ 虹彩・瞳孔・光
eye = empty('Eye', (0, -.60, 1.07), root); bpy.context.view_layer.update()
eopen = empty('Eye open', (0, 0, 0), eye); bpy.context.view_layer.update()
iris = empty('Iris pivot', (0, -.34, .01), eopen); bpy.context.view_layer.update()
reparent(O['Dark eyelid'], eye); reparent(O['Yellow sclera'], eopen)
for n in ['Green iris', 'Vertical pupil', 'Eye glint']: reparent(O[n], iris)
pupil = O['Vertical pupil']
# 底の ぬい目は 袋本体と いっしょに のびちぢみ
reparent(O['Bottom seam'], O['Bag body'])
bpy.context.view_layer.update()
bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(filepath=os.path.abspath(OUT), export_format='GLB', use_selection=False, export_apply=True,
                          export_animations=False, export_yup=True, export_extras=False)
print('OK', os.path.abspath(OUT), os.path.getsize(OUT))
