"""Compose photo and actual-mesh before/after crops at one fixed camera."""
from pathlib import Path
import sys,json,hashlib
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'.tools/pythonlibs'))
from PIL import Image,ImageDraw
from render_preview import font

def main():
    old=ROOT/'build/cycles_v4_blood_before_b.png'
    new=ROOT/'build/cycles_v5_matched_b.png'
    reference=ROOT/'build/visual_review/reference_b.png'
    before=json.loads(old.with_suffix('.json').read_text())
    after=json.loads(new.with_suffix('.json').read_text())
    # Blender's float camera matrices vary at subpixel precision when the
    # scene bounds change; the requested camera and pixel mapping stay fixed.
    fixed=lambda v:{k:x for k,x in v.items() if k!='pixel_mapping_validation'}
    assert fixed(before['view'])==fixed(after['view']),'Before and after camera settings must be identical'
    assert max(p['analytic_error_pixels'] for report in [before,after] for p in report['view']['pixel_mapping_validation'])<.05
    assert before['geometry_modified'] is False and after['geometry_modified'] is False
    for report in [before,after]:
        for part in report['source_parts']:
            assert hashlib.sha256((ROOT/part['file']).read_bytes()).hexdigest()==part['sha256']
    bg='#F2F5F7';ink='#193A4B';muted='#587382'
    canvas=Image.new('RGB',(1900,750),bg);d=ImageDraw.Draw(canvas)
    d.text((45,30),'嘴角血跡上移 3 mm · 實際模型前後對照',font=font(43,True),fill=ink)
    d.text((47,94),'大血斑與小血滴一起上移；黑色嘴線已左右鏡射。三欄保留相同裁切座標。',font=font(26),fill=muted)
    roi=(275,450,545,670)
    target=(560,456)
    entries=[('參考照片 B',reference,45),('v4 · 調整前',old,670),('v5 · 血跡上移後',new,1295)]
    for title,path,left in entries:
        im=Image.open(path).convert('RGBA')
        sx,sy=im.width/910,im.height/970
        crop=im.crop(tuple(round(v*[sx,sy][i%2]) for i,v in enumerate(roi)))
        crop=crop.resize(target,Image.Resampling.LANCZOS)
        d.text((left,165),title,font=font(31,True),fill=ink)
        canvas.paste(crop,(left,215),crop)
    d.text((47,700),'前後模型沿用同一組 v4 估計相機與渲染設定；照片鏡頭未知，仍保留投影誤差。',font=font(23),fill=muted)
    out=ROOT/'output/blood_position_v5.png';canvas.save(out)
    report={'method':'Unmodified actual mesh renders before/after; same inherited v4 camera and crop coordinates',
            'blood_shift_z_mm':3.0,'reference_view':'b','reference_roi_pixels':roi,
            'camera':after['view'],'before':before['source_parts'],'after':after['source_parts'],
            'inputs':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [reference,old,new]}}
    out.with_suffix('.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(out)

if __name__=='__main__':main()
