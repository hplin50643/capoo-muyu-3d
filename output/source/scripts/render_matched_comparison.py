"""Compose actual mesh renders using complete fitted reference pixel mapping.

No post-render normalization of model width, baseline, feature positions, or
silhouette occurs. Each paired image uses the same reference crop coordinates.
"""
from pathlib import Path
import sys,json,argparse,shutil
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'.tools/pythonlibs'))
from PIL import Image,ImageDraw
from render_preview import font

BG='#f2f5f7';INK='#193a4b';MUTED='#587382'

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--a-image',type=Path,default=ROOT/'build/cycles_v4_matched_a.png')
    ap.add_argument('--b-image',type=Path,default=ROOT/'build/cycles_v4_matched_b.png')
    ap.add_argument('--fit',type=Path,default=ROOT/'build/reference_analysis/v4_camera_fit.json')
    ap.add_argument('--out',type=Path,default=ROOT/'output/reference_comparison.png')
    ap.add_argument('--inherited-camera',action='store_true',help='Use the previous fit as a fixed camera, without claiming new landmark residual measurements')
    args=ap.parse_args()
    report=json.loads(args.fit.read_text(encoding='utf-8'))
    canvas=Image.new('RGB',(1900,2280),BG);d=ImageDraw.Draw(canvas)
    d.text((45,35),'參考照片與實際模型 · 擬合視角對照',font=font(43,True),fill=INK)
    d.text((47,100),'沿用 v4 相機方向、投影尺度及平移；v5 修改五官後未重新擬合。' if args.inherited_camera else '使用固定五官、耳頂與外輪廓估計視角；保留擬合的投影尺度及平移。',font=font(24),fill=MUTED)
    evidence=Image.new('RGB',(1900,1190),BG);ed=ImageDraw.Draw(evidence)
    ed.text((45,27),'相機對位依據 · 不使用音槽形狀擬合',font=font(40,True),fill=INK)
    ed.text((47,87),'黃圈：照片量測點　洋紅十字／方框：實際模型固定位置的投影　白線：殘差',font=font(24),fill=MUTED)
    opening=Image.new('RGB',(1900,1130),BG);od=ImageDraw.Draw(opening)
    od.text((45,30),'音槽端部細節 · 相同擬合投影',font=font(43,True),fill=INK)
    od.text((47,94),'孔軸截面為真圓，圓心與水平槽同高；斜視時自然呈橢圓。',font=font(26),fill=MUTED)
    for name,top,renderpath,x in [('a',164,args.a_image,45),('b',1195,args.b_image,985)]:
        photo=Image.open(ROOT/f'build/visual_review/reference_{name}.png').convert('RGB')
        model=Image.open(renderpath).convert('RGBA')
        full_model=model
        metadata=json.loads(renderpath.with_suffix('.json').read_text(encoding='utf-8'))
        fit=report['results'][name][report['selected_model']];p=fit['parameters']
        assert metadata['view']['reference_view']==name
        assert metadata['view']['fitted_projection']==fit
        assert max(v['analytic_error_pixels'] for v in metadata['view']['pixel_mapping_validation'])<.05
        w=870; h=round(photo.height*w/photo.width)
        d.text((45,top),f'參考照片 {name.upper()}',font=font(30,True),fill=INK)
        d.text((985,top),f'目前實際模型 · {name.upper()} '+('沿用視角' if args.inherited_camera else '擬合視角'),font=font(30,True),fill=INK)
        d.text((985,top+40),f'yaw {p["yaw"]:.1f}° / elevation {p["elevation"]:.1f}° / roll {p["roll"]:.1f}°',font=font(20),fill=MUTED)
        canvas.paste(photo.resize((w,h),Image.Resampling.LANCZOS),(45,top+67))
        model=model.resize((w,h),Image.Resampling.LANCZOS)
        canvas.paste(model,(985,top+67),model)
        alignment=Image.open(ROOT/f'build/reference_analysis/v4_camera_alignment_{name}.png').convert('RGB')
        evidence.paste(alignment.resize((w,h),Image.Resampling.LANCZOS),(x,155))
        bw={'a':950,'b':882}[name]
        ed.text((x,1120),f'{name.upper()} 臉部 RMS：{fit["face_rmse_pixels"]:.1f} px（身寬 {100*fit["face_rmse_pixels"]/bw:.2f}%）',font=font(25),fill=MUTED)
        # Identical source ROI in the reference pixel coordinate frame. No
        # separate fitting or resizing of either opening is performed.
        roi={'a':(25,600,1015,1000),'b':(0,590,910,955)}[name]
        sx,sy=full_model.width/photo.width,full_model.height/photo.height
        model_roi=tuple(round(v*([sx,sy][i%2])) for i,v in enumerate(roi))
        photo_detail=photo.crop(roi);model_detail=full_model.crop(model_roi)
        detail_size=(870,round(870*photo_detail.height/photo_detail.width))
        detail_top={'a':160,'b':635}[name]
        od.text((45,detail_top),f'參考照片 {name.upper()} · 音槽局部',font=font(30,True),fill=INK)
        od.text((985,detail_top),f'實際列印網格 · 相同 {name.upper()} 投影區域',font=font(30,True),fill=INK)
        opening.paste(photo_detail.resize(detail_size,Image.Resampling.LANCZOS),(45,detail_top+54))
        model_detail=model_detail.resize(detail_size,Image.Resampling.LANCZOS)
        opening.paste(model_detail,(985,detail_top+54),model_detail)
    d.text((47,2203),'原照無相機校正資料；此為沿用的估計視角，非本版重新校準結果。' if args.inherited_camera else '原照無相機校正資料；視角為估計值。五官對位仍有約 1.5–1.9% 身寬殘差。',font=font(24),fill=MUTED)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    canvas.save(args.out)
    if not args.inherited_camera:
        evidence.save(args.out.parent/'camera_alignment_v4.png')
    od.text((47,1075),'照片與模型採用相同裁切及縮放；沿用 v4 估計相機，保留可見差異。' if args.inherited_camera else '照片與模型採用完全相同的裁切座標及縮放；相機由固定五官估計，保留可見差異。',font=font(25),fill=MUTED)
    opening.save(args.out.parent/'opening_comparison_v4.png')
    if args.fit.resolve()!=(args.out.parent/'camera_fit_v4.json').resolve():
        shutil.copy2(args.fit,args.out.parent/'camera_fit_v4.json')
    print(json.dumps({'comparison':str(args.out),'alignment':str(args.out.parent/'camera_alignment_v4.png'),'camera_fit':str(args.out.parent/'camera_fit_v4.json'),'opening':str(args.out.parent/'opening_comparison_v4.png')},ensure_ascii=False))

if __name__=='__main__':main()
