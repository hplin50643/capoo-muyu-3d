"""Compare the supplied upright heart reference to actual final head meshes."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'.tools/pythonlibs'))
import numpy as np
from PIL import Image,ImageDraw
from render_preview import load_scene,font
from render_comparison import model_image

BG='#f2f5f7'
INK='#193a4b'
MUTED='#587382'
scene=load_scene(ROOT/'build/scene.json')
mallet=next(a for a in scene if a['name']=='Heart_Mallet')
transform=np.array([[-1,0,0,0],[0,0,-1,0],[0,-1,0,0],[0,0,0,1]],float)
parts=[]
for part in mallet['parts']:
    if part['name']=='Handle_Wood': continue
    mesh=part['mesh'].copy(deep=True)
    mesh.transform(transform,inplace=True)
    parts.append({**part,'mesh':mesh})
front=model_image(parts,0,0,0)
oblique=model_image(parts,-28,18,0)

reference=Image.open(ROOT/'build/reference_analysis/heart_front.png').convert('RGBA')
data=np.asarray(reference).copy()
# Empty black corners were introduced by rotating the source photo, not content.
data[np.max(data[:,:,:3],axis=2)==0,3]=0
reference=Image.fromarray(data)
r,g,b=data[:,:,0].astype(float),data[:,:,1].astype(float),data[:,:,2].astype(float)
red=(r>1.6*g)&(b>1.13*g)&(r>100)
yy,xx=np.nonzero(red)
left,top,right,bottom=int(xx.min()),int(yy.min()),int(xx.max()+1),int(yy.max()+1)
pad=14
reference=reference.crop((left-pad,top-pad,right+pad,bottom+pad))
scale=560/(right-left)
reference=reference.resize((round(reference.width*scale),round(reference.height*scale)),Image.Resampling.LANCZOS)

canvas=Image.new('RGB',(2100,1030),BG)
draw=ImageDraw.Draw(canvas)
draw.text((55,35),'愛心敲棒・實際網格對照',font=font(44,True),fill=INK)
draw.text((57,101),'檢查淺缺口、圓潤下緣與鼓起厚度',font=font(25),fill=MUTED)
labels=['參考照片（已轉正）','模型正面','模型斜側面']
for index,img in enumerate([reference,front,oblique]):
    if index:
        img=img.resize((560,round(img.height*560/img.width)),Image.Resampling.LANCZOS)
    x=350+700*index-img.width//2
    y=540-img.height//2
    canvas.paste(img,(x,y),img)
    draw.text((700*index+90,840),labels[index],font=font(30,True),fill=INK)
draw.text((57,961),'照片僅裁切與轉正；正面及斜面皆由最終彩色零件網格渲染。',font=font(24),fill=MUTED)
out=ROOT/'output/heart_comparison.png'
canvas.save(out)
print(out)
