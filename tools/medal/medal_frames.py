# 隊員メダルの わく（属性ごとの 色）を、もらった お手本（models/src/medal_sample.png）から 作る。
#   使い方：python3 tools/medal/medal_frames.py   →  img/medal/frame.png（お手本の 色の まま）・frame_lock.png（灰色）と 内がわの 色を 出す
#   わく＝内がわの 円（半径 471）の 外 ＋ 上と 下の かざり。わくの 色は お手本の まま、属性は 内がわの 地の 色で 分ける
from PIL import Image, ImageDraw
import numpy as np, os
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
src = Image.open(os.path.join(ROOT, 'models', 'src', 'medal_sample.png')).convert('RGB')
S = src.size[0]; im = np.array(src).astype(float) / 255
yy, xx = np.mgrid[:S, :S]; r = np.hypot(xx - 627, yy - 627)
mk = Image.new('L', (S, S), 0); d = ImageDraw.Draw(mk)
d.polygon([(290, 40), (330, 90), (455, 336), (505, 264), (748, 264), (800, 336), (924, 90), (965, 40)], fill=255)          # 上の かざり
d.polygon([(300, 1080), (395, 970), (458, 970), (472, 1042), (785, 1042), (798, 970), (852, 970), (950, 1080), (950, 1260), (300, 1260)], fill=255)   # 下の かざり
alpha = np.where((r >= 471) | (np.array(mk) > 0), np.clip((611 - r) / 2.5, 0, 1), 0)
def rgb2hsv(a):
    R, G, B = a[..., 0], a[..., 1], a[..., 2]; mx = a.max(-1); mn = a.min(-1); dd = mx - mn
    h = np.zeros_like(mx); m = dd > 1e-6
    rr = (mx == R) & m; gg = (mx == G) & m & ~rr; bb = m & ~rr & ~gg
    h[rr] = ((G - B)[rr] / dd[rr]) % 6; h[gg] = ((B - R)[gg] / dd[gg]) + 2; h[bb] = ((R - G)[bb] / dd[bb]) + 4
    return h / 6, np.where(mx > 0, dd / np.maximum(mx, 1e-6), 0), mx
def hsv2rgb(h, s, v):
    i = np.floor(h * 6) % 6; f = h * 6 - np.floor(h * 6); p = v * (1 - s); q = v * (1 - f * s); t = v * (1 - (1 - f) * s)
    out = np.zeros(h.shape + (3,))
    for k, (a, b, c) in enumerate([(v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q)]):
        m = i == k; out[m] = np.stack([a[m], b[m], c[m]], -1)
    return out
h, s, v = rgb2hsv(im); BASE = .745
INNER = np.array([216, 187, 251]) / 255   # お手本の 内がわの 紫
# 属性：（色相, 色の こさ, 明るさ）
ELEM = {'': (BASE, 1, 1), 'fire': (0.0, 1.15, 1), 'water': (0.6, 1.1, 1), 'thunder': (0.13, 1.25, 1.02), 'earth': (0.07, .8, .88), 'wind': (0.36, 1.05, .97), 'ice': (0.52, .9, 1.03), 'lock': (BASE, 0, .92)}
FRAMES = ('', 'lock')   # わくの 絵を 書き出すのは お手本の 色と 灰色だけ（ほかは 内がわの 色だけ 出す）
cols = {}
for name, (th, sm, vm) in ELEM.items():
    if name in FRAMES:
        rgb = hsv2rgb((h - BASE + th) % 1, np.clip(s * sm, 0, 1), np.clip(v * vm, 0, 1))
        Image.fromarray((np.dstack([rgb, alpha]) * 255).astype(np.uint8), 'RGBA').resize((320, 320), Image.LANCZOS).save(os.path.join(ROOT, 'img', 'medal', 'frame' + ('_' + name if name else '') + '.png'), optimize=True)
    ih, isat, iv = rgb2hsv(INNER[None, None, :]); c = hsv2rgb((ih - BASE + th) % 1, np.clip(isat * sm, 0, 1), np.clip(iv * vm, 0, 1))[0, 0]
    cols[name] = '#%02x%02x%02x' % tuple(int(x * 255) for x in c)
print(cols)
