"""Fit photographic view poses from fixed facial and silhouette landmarks.

The sound opening is deliberately excluded. This is approximate registration
of an uncalibrated photograph to an approximate reconstruction, not calibration.
"""
from pathlib import Path
import sys,json
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'.tools/pythonlibs'))
import numpy as np
import trimesh
from scipy.optimize import least_squares
from PIL import Image,ImageDraw

OUT=ROOT/'build/reference_analysis'
TARGET=np.array([0.,0.,47.5])
NAMES=['eye_left','eye_right','mouth_left','mouth_middle','mouth_right','drop']
XZ=np.array([[-26,53.5],[26,53.5],[-8.28,53],[0,52.2],[9,51.8],[12,38.4]])
Y=-46*np.maximum(1-(np.abs(XZ[:,0])/50)**2.12-(np.abs(XZ[:,1]-34)/49)**2.12,0)**(1/2.12)
Y-=np.array([.2,.2,.45,.45,.45,.45])
XYZ=np.column_stack([XZ[:,0],Y,XZ[:,1]])
REF={
 'a':{'face':[[445.127189,447.26822],[899.333727,436.236718],[620,449],[700,438],[770,445],[821.797651,537.431798]],'bbox':[45,63,995,988],'ears':{'left':[328,64]},'old':[-25,5,0]},
 'b':{'face':[[182.058899,438.284841],[642.065920,510.008842],[306,490],[379,503],[454,517],[480.458425,609.221486]],'bbox':[18,18,900,938],'ears':{'left':[288,20],'right':[695,87]},'old':[12,15,8]}}

def projection(points,p):
    yaw,el,roll,q,scale,tx,ty=p
    yaw,el,roll=np.deg2rad([yaw,el,roll])
    right=np.array([np.cos(yaw),np.sin(yaw),0])
    up=np.array([-np.sin(yaw)*np.sin(el),np.cos(yaw)*np.sin(el),np.cos(el)])
    toward=np.array([np.sin(yaw)*np.cos(el),-np.cos(yaw)*np.cos(el),np.sin(el)])
    rel=points-TARGET
    xy=np.column_stack([rel@right,-rel@up])/(1-q*(rel@toward))[:,None]
    rot=np.array([[np.cos(roll),-np.sin(roll)],[np.sin(roll),np.cos(roll)]])
    return scale*xy@rot.T+np.array([tx,ty])

def data():
    mesh=trimesh.load(ROOT/'build/parts/Body_Blue.ply',process=False)
    vs=np.asarray(mesh.vertices)
    # Only actual outer silhouette can win the projected extrema. Interior,
    # rim, and sound-hole points never contribute fit features.
    return vs[::2],{'left':vs[(vs[:,0]<0)&(vs[:,2]>83)],'right':vs[(vs[:,0]>0)&(vs[:,2]>83)]}

VERTS,EARS=data()

def predictions(p,ref):
    face=projection(XYZ,p)
    verts=projection(VERTS,p)
    bbox=np.r_[verts.min(0),verts.max(0)]
    ears={}
    for k in ref['ears']:
        uv=projection(EARS[k],p)
        ears[k]=uv[np.argmin(uv[:,1])]
    return face,bbox,ears

def residual(p,ref,mode='balanced'):
    face,bbox,ears=predictions(p,ref)
    # Pixel uncertainties include approximate model feature correspondences.
    sigma=np.array([3,3,5,5,5,3])[:,None]
    chunks=[((face-np.array(ref['face']))/sigma).ravel()]
    if mode!='face_only':
        chunks.append((bbox-np.array(ref['bbox']))/np.array([8,10,8,14]))
        for k,v in ears.items(): chunks.append((v-np.array(ref['ears'][k]))/np.array([20,10]))
    return np.concatenate(chunks)

def solve(ref,kind,mode='balanced'):
    yaw,el,roll=ref['old'];bbox=ref['bbox']
    base=np.array([yaw,el,roll,.0015,(bbox[2]-bbox[0])/100,(bbox[0]+bbox[2])/2,(bbox[1]+bbox[3])/2])
    lo=np.array([-65,-50,-20,0,4,-500,-500.])
    hi=np.array([65,50,30,.006,16,1500,1500.])
    active=[0,1,2,4,5,6] if kind=='orthographic' else list(range(7))
    if kind=='orthographic':base[3]=0
    if kind=='original':active=[4,5,6];base[3]=0
    def full(x):p=base.copy();p[active]=x;return p
    best=None
    for de in [-20,0,20] if kind!='original' else [0]:
        for dq in [0,.003] if kind=='perspective' else [0]:
            init=base.copy();init[1]+=de;init[3]=dq
            r=least_squares(lambda x:residual(full(x),ref,mode),init[active],bounds=(lo[active],hi[active]),max_nfev=250,ftol=1e-9,xtol=1e-9,gtol=1e-9)
            if best is None or r.cost<best.cost:best=r
    p=full(best.x);face,bbox,ears=predictions(p,ref)
    errs=face-np.array(ref['face'])
    return {'parameters':dict(zip(['yaw','elevation','roll','inverse_distance_per_mm','pixels_per_mm_at_target','translation_x','translation_y'],p.tolist())),
            'target_mm':TARGET.tolist(),'distance_mm':float(1/p[3]) if p[3]>1e-7 else None,'weighted_cost':float(best.cost),
            'face_rmse_pixels':float(np.sqrt(np.mean(np.sum(errs**2,axis=1)))),
            'landmarks':[{'name':n,'reference':r,'predicted':m.tolist(),'error_pixels':float(np.linalg.norm(e))} for n,r,m,e in zip(NAMES,ref['face'],face,errs)],
            'bbox_predicted':bbox.tolist(),'ear_tops_predicted':{k:v.tolist() for k,v in ears.items()}}

def overlay(name,result):
    im=Image.open(ROOT/f'build/visual_review/reference_{name}.png').convert('RGB')
    d=ImageDraw.Draw(im)
    for item in result['landmarks']:
        x,y=item['reference'];u,v=item['predicted']
        d.ellipse((x-7,y-7,x+7,y+7),outline='#f6e421',width=3)
        d.line((u-6,v,u+6,v),fill='#e800bf',width=3);d.line((u,v-6,u,v+6),fill='#e800bf',width=3)
        d.line((x,y,u,v),fill='white',width=2)
    # Deliberately avoid plotting/corresponding any sound-gap geometry.
    for key,uv in result['ear_tops_predicted'].items():
        x,y=REF[name]['ears'][key];u,v=uv
        d.ellipse((x-7,y-7,x+7,y+7),outline='#f6e421',width=3)
        d.line((x,y,u,v),fill='white',width=2)
        d.rectangle((u-5,v-5,u+5,v+5),outline='#e800bf',width=3)
    im.save(OUT/f'v4_camera_alignment_{name}.png')

def main():
    all_results={}
    for name,ref in REF.items():
        results={kind:solve(ref,kind) for kind in ['original','orthographic','perspective']}
        # Face-only fit exposes sensitivity to silhouette/model mismatches.
        results['face_only_perspective']=solve(ref,'perspective','face_only')
        all_results[name]=results
        overlay(name,results['orthographic'])
        print(name,{k:{'pose':[v['parameters'][n] for n in ['yaw','elevation','roll']],'distance_mm':v['distance_mm'],'face_rmse_pixels':v['face_rmse_pixels'],'cost':v['weighted_cost']} for k,v in results.items()})
    report={'method':'Weighted least-squares pinhole/orthographic registration; no gap landmarks. Source photographs uncalibrated; estimated camera and reconstruction errors remain.','selected_model':'orthographic','selection_reason':'Perspective adds an unidentifiable distance parameter without material residual improvement; use the simpler orthographic approximation.','reference_crop_coordinates':{'a':'1040x1024 crop from original (1650,880,4250,3440), resize 0.4','b':'910x970 original crop (460,1140,1370,2110)'},'fixed_face_xyz_mm':dict(zip(NAMES,XYZ.tolist())),'results':all_results}
    (OUT/'v4_camera_fit.json').write_text(json.dumps(report,indent=2),encoding='utf-8')

if __name__=='__main__':main()
