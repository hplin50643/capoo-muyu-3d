"""Compare the unmodified v5/v6 mesh renders at a fixed photo-C camera."""
from pathlib import Path
import sys,json,hashlib
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'.tools/pythonlibs'))
import numpy as np,trimesh
from scipy.ndimage import binary_erosion
from PIL import Image,ImageDraw
from render_preview import font

BG='#F2F5F7';INK='#193A4B';MUTED='#587382'

def front_contour(path,size=(540,490)):
    mesh=trimesh.load_mesh(path,process=False)
    # A fixed physical front projection; no individual width/baseline fitting.
    scale=4.4;xy=np.column_stack([size[0]/2+mesh.vertices[:,0]*scale,
                                 size[1]-35-mesh.vertices[:,2]*scale])
    mask=Image.new('L',size,0);draw=ImageDraw.Draw(mask)
    for face in mesh.faces:draw.polygon([tuple(p) for p in xy[face]],fill=255)
    bits=np.array(mask)>0
    return bits & ~binary_erosion(bits,iterations=2)

def main():
    reference=ROOT/'build/visual_review/reference_c.png'
    old=ROOT/'build/cycles_v5_matched_c.png';new=ROOT/'build/cycles_v6_matched_c.png'
    before=json.loads(old.with_suffix('.json').read_text(encoding='utf-8'))
    after=json.loads(new.with_suffix('.json').read_text(encoding='utf-8'))
    fixed=lambda v:{k:x for k,x in v.items() if k!='pixel_mapping_validation'}
    assert fixed(before['view'])==fixed(after['view'])
    for report in [before,after]:
        assert report['geometry_modified'] is False
        assert max(p['analytic_error_pixels'] for p in report['view']['pixel_mapping_validation'])<.05
        for part in report['source_parts']:
            assert hashlib.sha256((ROOT/part['file']).read_bytes()).hexdigest()==part['sha256']
    fit=json.loads((ROOT/'output/camera_fit_v6.json').read_text(encoding='utf-8'))
    rw,rh=fit['reference_image_sizes']['c']
    canvas=Image.new('RGB',(2000,1400),BG);draw=ImageDraw.Draw(canvas)
    draw.text((45,26),'耳朵與肩部圓弧 · 新照片與實際模型對照',font=font(44,True),fill=INK)
    draw.text((47,91),'五官估計相機固定不變；照片／v5／v6 採相同投影座標與裁切。耳朵不參與相機擬合。',font=font(25),fill=MUTED)
    entries=[('新增參考照片 C',reference,45),('v5 · 調整前',old,710),('v6 · 圓潤耳根與肩部',new,1375)]
    for title,path,left in entries:
        im=Image.open(path).convert('RGBA').resize((580,round(580*rh/rw)),Image.Resampling.LANCZOS)
        draw.text((left,155),title,font=font(31,True),fill=INK)
        canvas.paste(im,(left,208),im)
    draw.text((47,777),'正面輪廓疊圖 · 同一毫米尺度',font=font(29,True),fill=INK)
    oldmesh=ROOT/'build/v5_before_ears/parts/Body_Blue.ply';newmesh=ROOT/'build/parts/Body_Blue.ply'
    a,b=front_contour(oldmesh),front_contour(newmesh)
    panel=np.full((*a.shape,3),[242,245,247],dtype=np.uint8)
    panel[a]=[209,125,41];panel[b]=[24,139,179]
    contour=Image.fromarray(panel);pd=ImageDraw.Draw(contour)
    for y in range(22,456,12):pd.line((270,y,270,y+6),fill='#A7B8C2',width=1)
    canvas.paste(contour,(60,838))
    draw.line((80,1350,120,1350),fill='#D17D29',width=5);draw.text((132,1331),'v5',font=font(24),fill=INK)
    draw.line((250,1350,290,1350),fill='#188BB3',width=5);draw.text((302,1331),'v6',font=font(24),fill=INK)
    roi=(40,20,780,400)
    for title,path,left in [('耳根近照 · v5',old,710),('耳根近照 · v6',new,1375)]:
        im=Image.open(path).convert('RGBA');sx,sy=im.width/rw,im.height/rh
        crop=im.crop(tuple(round(v*[sx,sy][i%2]) for i,v in enumerate(roi)))
        crop=crop.resize((580,298),Image.Resampling.LANCZOS)
        draw.text((left,800),title,font=font(29,True),fill=INK)
        canvas.paste(crop,(left,858),crop)
    draw.text((710,1210),'前後網格未做影像變形、平滑修圖或位置重對齊。',font=font(23),fill=MUTED)
    draw.text((710,1255),'原照鏡頭未知，視角為五官估計值；保留外型差異。',font=font(23),fill=MUTED)
    draw.text((710,1300),'正面疊圖直接投影列印網格，橙色 v5、藍色 v6。',font=font(23),fill=MUTED)
    dest=ROOT/'output/ear_comparison_v6.png';canvas.save(dest)
    record={'method':'Actual mesh renders at one fixed face-only estimated photo-C camera; identical crop coordinates. Direct orthographic front silhouette uses fixed 4.4 pixels/mm.',
            'camera':after['view'],'closeup_roi_reference_pixels':roi,
            'before':before['source_parts'],'after':after['source_parts'],
            'inputs':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [reference,old,new,oldmesh,newmesh]}}
    dest.with_suffix('.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
    print(dest)

if __name__=='__main__':main()
