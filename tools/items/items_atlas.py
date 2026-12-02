# アイテムの 絵：models/src/items_sheet.png（6×6）から img/items.webp を 作る。リポジトリの 一番上で  python3 tools/items/items_atlas.py
# まわりの キラキラ・効果線は 切りすて、彩度を 少し おさえて コントラストを 上げる（絵っぽさを おさえる）
from PIL import Image, ImageEnhance
import numpy as np
from scipy import ndimage as nd
A=np.array(Image.open('models/src/items_sheet.png').convert('RGBA'))
al=A[...,3]
cx=[80,320,540,765,1000,1215,1450]; ry=[0,175,340,510,680,850,1024]
core=al>200
lab,n=nd.label(core); areas=nd.sum(core,lab,range(1,n+1))
coms=nd.center_of_mass(core,lab,range(1,n+1))
C=192; atlas=Image.new('RGBA',(6*C,6*C),(0,0,0,0))
for r in range(6):
  for c in range(6):
    ids=[i+1 for i,(a,(y,x)) in enumerate(zip(areas,coms)) if a>30 and ry[r]<=y<ry[r+1] and cx[c]<=x<cx[c+1]]
    if not ids: continue
    big=max(areas[i-1] for i in ids)
    keep=[i for i in ids if areas[i-1]>=big*0.15]
    m=np.isin(lab,keep); m=nd.binary_fill_holes(m); m=nd.binary_dilation(m,iterations=3)
    full=al>8; lf,_=nd.label(full)
    mm=m&full
    ys,xs=np.where(mm); y0,y1,x0,x1=ys.min(),ys.max()+1,xs.min(),xs.max()+1
    B=A[y0:y1,x0:x1].copy(); B[...,3]=np.where(mm[y0:y1,x0:x1],B[...,3],0)
    im=Image.fromarray(B)
    # 絵っぽさを 少し おさえる：彩度を わずかに 下げ、コントラストを 上げて くっきり
    rgb=im.convert('RGB'); rgb=ImageEnhance.Color(rgb).enhance(.92); rgb=ImageEnhance.Contrast(rgb).enhance(1.06)
    im=Image.merge('RGBA',(*rgb.split(),im.split()[3]))
    s=172/max(im.size); im=im.resize((max(1,round(im.width*s)),max(1,round(im.height*s))),Image.LANCZOS)
    atlas.alpha_composite(im,(c*C+(C-im.width)//2,r*C+(C-im.height)//2))
atlas.save('img/items.webp',quality=92,method=6)
