"""Estimate photo C camera from unchanged v5 face landmarks only.

Neither ear position, silhouette, body width nor opening participates in the fit.
This is approximate orthographic registration of an uncalibrated photograph.
The resulting camera remains fixed for v5/v6 comparison.
"""
from pathlib import Path
import sys,json,hashlib
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'.tools/pythonlibs'))
import numpy as np,trimesh,manifold3d as m
from scipy.optimize import least_squares
from PIL import Image,ImageDraw

CROP=(130,280,980,1080)
TARGET=np.array([0.,0.,47.5])
NAMES=['eye_left','eye_right','mouth_left','mouth_middle','mouth_right','drop']
XZ=np.array([[-26,53.5],[26,53.5],[-8.64,52.4],[0,52.2],[8.64,52.4],[12,41.4]])
PIXELS=np.array([[409.883227,753.233421],[787.299050,723.830471],
                 [540,771],[605,766],[666,763],[699.384409,831.279570]])
SIGMA=np.array([3,3,5,5,5,3])

def fixed_geometry():
    points=[];sources={}
    for i,(x,z) in enumerate(XZ):
        name='Tongue_Drop_Pink' if i==5 else 'Eyes_Mouth_Black'
        path=ROOT/'build/v5_before_ears/parts'/(name+'.ply')
        mesh=trimesh.load_mesh(path,process=False)
        solid=m.Manifold(m.Mesh64(np.asarray(mesh.vertices,dtype=np.float64),np.asarray(mesh.faces,dtype=np.uint64)))
        hits=solid.ray_cast((float(x),-60.,float(z)),(float(x),0.,float(z)))
        y=min(h.position[1] for h in hits)
        points.append([x,y,z]);sources[name]=hashlib.sha256(path.read_bytes()).hexdigest()
    return np.array(points),sources

def project(points,p):
    yaw,elevation,roll,scale,tx,ty=p
    yaw,elevation,roll=np.deg2rad([yaw,elevation,roll])
    right=np.array([np.cos(yaw),np.sin(yaw),0])
    up=np.array([-np.sin(yaw)*np.sin(elevation),np.cos(yaw)*np.sin(elevation),np.cos(elevation)])
    xy=np.column_stack([(points-TARGET)@right,-(points-TARGET)@up])
    rotation=np.array([[np.cos(roll),-np.sin(roll)],[np.sin(roll),np.cos(roll)]])
    return scale*xy@rotation.T+[tx,ty]

def main():
    out=ROOT/'build/reference_analysis';out.mkdir(exist_ok=True)
    crop_dir=ROOT/'build/visual_review';crop_dir.mkdir(exist_ok=True)
    xyz,sources=fixed_geometry()
    ref=PIXELS-np.array(CROP[:2])
    lower=[-35,5,-12,5,100,100];upper=[35,40,12,10,650,650]
    fits=[]
    for yaw in [-20,0,20]:
        for elevation in [10,25,35]:
            fit=least_squares(lambda p:((project(xyz,p)-ref)/SIGMA[:,None]).ravel(),
                              [yaw,elevation,0,7.5,440,340],bounds=(lower,upper),
                              max_nfev=300,ftol=1e-12,xtol=1e-12,gtol=1e-12)
            fits.append(fit)
    fit=min(fits,key=lambda r:r.cost);p=fit.x;pred=project(xyz,p);err=pred-ref
    parameters=dict(zip(['yaw','elevation','roll','pixels_per_mm_at_target','translation_x','translation_y'],p.tolist()))
    parameters['inverse_distance_per_mm']=0.
    result={'parameters':parameters,'target_mm':TARGET.tolist(),'distance_mm':None,
            'weighted_cost':float(fit.cost),'face_rmse_pixels':float(np.sqrt(np.mean(np.sum(err*err,axis=1)))),
            'landmarks':[{'name':name,'reference':r.tolist(),'predicted':q.tolist(),'error_pixels':float(np.linalg.norm(e))}
                         for name,r,q,e in zip(NAMES,ref,pred,err)]}
    report={'method':'Weighted orthographic registration using six unchanged v5 face landmarks only. No ears, silhouette, outline, body width, or sound opening used.',
            'selected_model':'orthographic','selection_reason':'Uncalibrated photo and shallow facial landmarks do not justify fitting an extra perspective-distance parameter.',
            'practical_pose_bounds_degrees':{'yaw':[-35,35],'elevation':[5,40],'roll':[-12,12]},
            'landmark_pixel_uncertainty':dict(zip(NAMES,SIGMA.tolist())),
            'reference_image_sizes':{'c':[CROP[2]-CROP[0],CROP[3]-CROP[1]]},
            'reference_crop_coordinates':{'c':{'source':'YSSRYEWcO19LNrIcAUo_m.webp','crop_xyxy':list(CROP),'resized':False}},
            'fixed_face_xyz_mm':dict(zip(NAMES,xyz.tolist())),
            'fixed_face_source':'frozen v5 mesh, not adjusted to v6 ears','source_part_sha256':sources,
            'results':{'c':{'orthographic':result}},
            'limitations':'Camera is estimated from an approximate reconstruction and manually identified mouth landmarks. Pixel residuals describe these face points only; ears and silhouette remain independent visual checks.'}
    (out/'v6_camera_fit.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    (ROOT/'output/camera_fit_v6.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    photo=Image.open(ROOT/'YSSRYEWcO19LNrIcAUo_m.webp').convert('RGB').crop(CROP)
    photo.save(crop_dir/'reference_c.png')
    overlay=photo.copy();draw=ImageDraw.Draw(overlay)
    for r,q in zip(ref,pred):
        x,y=r;u,v=q
        draw.ellipse((x-6,y-6,x+6,y+6),outline='#fff200',width=2)
        draw.line((u-5,v,u+5,v),fill='#ff00ca',width=2);draw.line((u,v-5,u,v+5),fill='#ff00ca',width=2)
        draw.line((x,y,u,v),fill='white',width=1)
    overlay.save(out/'v6_camera_alignment_c.png')
    overlay.save(ROOT/'output/camera_alignment_v6.png')
    archived=ROOT/'build/v5_before_ears/scene.json'
    scene=json.loads(archived.read_text(encoding='utf-8'))
    for assembly in scene['assemblies']:
        for part in assembly['parts']:
            part['file']=part['file'].replace('build/parts/','build/v5_before_ears/parts/')
    archived.write_text(json.dumps(scene,indent=2),encoding='utf-8')
    print(json.dumps({'pose':parameters,'face_rmse_pixels':result['face_rmse_pixels'],'image_size':report['reference_image_sizes']['c']},indent=2))

if __name__=='__main__':main()
