"""Verify v4 radial circular bores against the final exported STL."""
from pathlib import Path
import sys,json,hashlib,argparse
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'.tools/pythonlibs'))
import numpy as np
import trimesh,manifold3d as m
from radial_circle_slot_v4 import cut_sdf,design_metadata,CENTER_Z,RADIUS,ANGLE_DEG
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
font_manager.fontManager.addfont('C:/Windows/Fonts/msjh.ttc')
plt.rcParams.update({'font.family':'Microsoft JhengHei','axes.unicode_minus':False})
def axes(side):
    a=np.deg2rad(ANGLE_DEG);s=np.sin(a);c=np.cos(a)
    return np.array([side*s,-c,0.]),np.array([side*c,s,0.])
def coords(side,q,u,v):
    n,t=axes(side);q,u,v=np.broadcast_arrays(q,u,v)
    shape=(3,)+tuple(1 for _ in q.shape)
    return n.reshape(shape)*q+t.reshape(shape)*u+np.array([0,0,1]).reshape(shape)*(CENTER_Z+v)
def circle_fit(points):
    mean=points.mean(axis=0);v=points-mean
    cx,cz,k=np.linalg.lstsq(np.c_[2*v,np.ones(len(v))],(v*v).sum(axis=1),rcond=None)[0]
    center=np.array([cx,cz])+mean;r=float(np.sqrt(cx*cx+cz*cz+k));e=np.linalg.norm(points-center,axis=1)-r
    return {'center_uv_mm':center.tolist(),'radius_mm':r,'max_radial_residual_mm':float(np.abs(e).max()),'rms_radial_residual_mm':float(np.sqrt(np.mean(e*e)))}
def expected_height(u):
    low=np.zeros_like(u);high=np.full_like(u,12.)
    for _ in range(42):
        mid=(low+high)/2;inside=cut_sdf(*coords(1,40.,u,mid))<0
        low=np.where(inside,mid,low);high=np.where(inside,high,mid)
    return (low+high)/2

def check_design(mesh):
    p=np.random.default_rng(45).uniform([-55,-55,5],[55,20,36],(5000,3));r=p.copy();r[:,2]=2*CENTER_Z-p[:,2]
    err=np.max(np.abs(cut_sdf(*p.T)-cut_sdf(*r.T)));r=p.copy();r[:,0]*=-1
    original=cut_sdf(*p.T);lateral=cut_sdf(*r.T)
    lr=np.max(np.abs(original-lateral))
    theta=np.linspace(-np.arccos(.25),np.arccos(.25),300);u=RADIUS*np.cos(theta);v=RADIUS*np.sin(theta)
    circles={}
    for side in [-1,1]:
        circles['left' if side<0 else 'right']={'cut_sdf_free_arc_max_residual_mm':float(np.abs(cut_sdf(*coords(side,40.,u,v))).max()),**circle_fit(np.c_[u,v])}
    report={'design':design_metadata(),'analytic_cutter_upper_lower_max_residual_mm':float(err),'analytic_cutter_left_right_max_residual_mm':float(lr),'normal_plane_free_circle_fits':circles,'view_note':'R8 circular sections are normal to each horizontal radial axis. Frontal or oblique views may appear elliptical.','tolerance_note':'The analytic cutter is exactly even about z=20.5. The final STL uses a 0.3 mm sampling grid and smoothing; it is measured separately, not claimed bit-exact.'}
    assert err<1e-10
    report['left_right_field_note']='Sequential polynomial smooth unions are not associative off the cut boundary; the left/right scalar-field residual is reported separately and is not asserted zero.'
    report['analytic_cutter_left_right_near_boundary_residual_mm']=float(np.max(np.abs(original-lateral)[np.abs(original)<1]))
    report['analytic_cutter_left_right_sign_mismatch_count']=int(np.sum((original<0)!=(lateral<0)))
    assert all(c['cut_sdf_free_arc_max_residual_mm']<1e-10 for c in circles.values())
    fig,axs=plt.subplots(1,2,figsize=(12.8,5.2),gridspec_kw={'width_ratios':[1,1.1]});fig.patch.set_facecolor('#f4f8fa')
    uu,vv=np.meshgrid(np.linspace(-16,10,401),np.linspace(-11,11,351));d=cut_sdf(*coords(1,40.,uu,vv));ax=axs[0]
    ax.contourf(uu,vv,d,levels=[-100,0],colors=['#204d61']);ax.contour(uu,vv,d,levels=[0],colors=['#3eafcf'],linewidths=1.4)
    th=np.linspace(0,2*np.pi,500);ax.plot(8*np.cos(th),8*np.sin(th),'--',color='#e7ad54',lw=1)
    ax.axhline(0,color='#d99b40',ls='--',lw=1);ax.axvline(0,color='#a1b7c4',ls=':',lw=1);ax.plot(0,0,'+',color='#ffd37c',ms=12)
    ax.text(0,9.5,'Ø16 mm・圓心高度 z = 20.5 mm',ha='center',fontsize=10,color='#24475a')
    ax.set(xlim=(-16,10),ylim=(-11,11),aspect='equal',xlabel='孔軸法向平面的切線座標 u（mm）',ylabel='v = z - 20.5（mm）',title='沿孔軸看：實際切割輪廓')
    ax=axs[1];section=mesh.section(plane_origin=[0,0,CENTER_Z],plane_normal=[0,0,1])
    if section is not None:
        for line in section.discrete:ax.plot(line[:,0],line[:,1],color='#278ba9',lw=1)
    for side in [-1,1]:
        n,t=axes(side);start=n*60;end=n*12
        ax.annotate('',xy=end[:2],xytext=start[:2],arrowprops={'arrowstyle':'->','lw':1.4,'color':'#db9b3e'})
        pos=n*48;ax.plot([pos[0]-t[0]*8,pos[0]+t[0]*8],[pos[1]-t[1]*8,pos[1]+t[1]*8],color='#db9b3e',ls='--',lw=1)
    ax.plot([0,0],[0,-60],':',color='#a1b7c4',lw=1);ax.text(0,-55,'前方・孔軸向兩側各偏 60°',ha='center',fontsize=9,color='#24475a')
    ax.set(aspect='equal',xlabel='x（mm）',ylabel='y（mm）',title='實際 STL 水平剖面：z = 20.5 mm')
    for ax in axs:ax.set_facecolor('#f4f8fa');ax.spines[['top','right']].set_visible(False);ax.tick_params(labelsize=8)
    fig.suptitle('咖波木魚｜徑向真圓孔與上下對稱',fontsize=18,color='#173d52',y=.98)
    fig.text(.5,.025,'圓孔在垂直於孔軸的平面為真圓；正面／斜側視角自然呈橢圓。上下鏡射對稱指切割幾何。',ha='center',fontsize=10,color='#526e7f')
    fig.subplots_adjust(top=.83,bottom=.16,left=.075,right=.98,wspace=.32)
    fig.savefig(ROOT/'output/opening_symmetry_v4.png',dpi=180,facecolor=fig.get_facecolor());plt.close(fig)
    return report

def check_mesh(report,mesh,path):
    body=m.Manifold(m.Mesh64(np.ascontiguousarray(mesh.vertices,dtype=np.float64),np.ascontiguousarray(mesh.faces,dtype=np.uint64)))
    us=np.arange(-12.,7.801,.2);expected=expected_height(us);sides={};fig,axs=plt.subplots(1,2,figsize=(12.8,5.2))
    for side,ax in zip([-1,1],axs):
        def clear(u,v):return len(body.ray_cast(coords(side,65.,u,v).tolist(),coords(side,12.5,u,v).tolist()))==0
        rows=[]
        for u,h in zip(us,expected):
            if not clear(u,0):continue
            edges=[]
            for sign in [-1,1]:
                low,high=0.,float(h+1.)
                if clear(u,sign*high):break
                for _ in range(16):
                    mid=(low+high)/2
                    if clear(u,sign*mid):low=mid
                    else:high=mid
                edges.append(sign*(low+high)/2)
            if len(edges)==2:rows.append([float(u),*edges,-float(h),float(h)])
        a=np.asarray(rows);sym=a[:,1]+a[:,2];diff=a[:,1:3]-a[:,3:5];free=a[a[:,0]>=2];name='left' if side<0 else 'right'
        sides[name]={'sample_count':len(a),'expected_sample_count':len(us),'max_upper_lower_mismatch_mm':float(np.abs(sym).max()),'rms_upper_lower_mismatch_mm':float(np.sqrt(np.mean(sym*sym))),'upper_lower_abs_mismatch_p50_p90_p95_p99_mm':np.percentile(np.abs(sym),[50,90,95,99]).tolist(),'max_mesh_vs_cutter_edge_difference_mm':float(np.abs(diff).max()),'free_outer_half_circle_fit':circle_fit(np.vstack([free[:,[0,1]],free[:,[0,2]]])),'rows_u_lower_upper_expectedlower_expectedupper_mm':a.tolist()}
        assert len(a)==len(us), 'Some expected aperture samples were blocked or unbounded.'
        assert np.abs(sym).max()<.10, 'Aperture reflection mismatch exceeds 0.10 mm.'
        assert abs(sides[name]['free_outer_half_circle_fit']['radius_mm']-RADIUS)<.05
        assert sides[name]['free_outer_half_circle_fit']['max_radial_residual_mm']<.05
        ax.plot(us,expected,color='#a0b9c7',lw=2,label='解析切割輪廓');ax.plot(us,-expected,color='#a0b9c7',lw=2)
        ax.plot(a[:,0],a[:,2],color='#1687a4',lw=1,label='STL 上緣');ax.plot(a[:,0],a[:,1],color='#1687a4',lw=1)
        ax.plot(a[:,0],-a[:,1],'--',color='#da7057',lw=1,label='STL 下緣鏡射');ax.axhline(0,color='#d99b40',lw=1,ls='--')
        ax.set(aspect='equal',xlim=(-13,9),ylim=(-9,10),xlabel='孔軸法向切線座標 u（mm）',ylabel='v = z - 20.5（mm）',title=('左' if side<0 else '右')+'側圓孔・沿孔軸量測')
        ax.text(.02,.02,f'上下最大差 {np.abs(sym).max():.3f} mm\n95% 分位 {np.percentile(np.abs(sym),95):.3f} mm',transform=ax.transAxes,fontsize=9,color='#526e7f')
    report['actual_mesh_aperture']={'basis':'Clear aperture measured by parallel rays along each bore axis from q=65 to q=12.5 mm; excludes rear wall and external lip silhouette.','source_path':str(path.relative_to(ROOT)),'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'mesh_grid_mm':.3,'sides':sides,'scope_note':'Upper/lower differences include curved-shell interaction, smoothing and tessellation. Exact symmetry and radius apply to the analytic cutter, not the complete curved body.'}
    report['actual_mesh_aperture']['acceptance']={'all_samples_bounded_and_clear':True,'max_upper_lower_difference_limit_mm':.10,'max_fitted_radius_deviation_limit_mm':.05,'max_fitted_circle_radial_residual_limit_mm':.05,'passed':True}
    axs[0].legend(loc='lower left',bbox_to_anchor=(-.05,-.27),ncol=3,frameon=False,fontsize=9)
    fig.suptitle('實際 STL 通孔｜孔軸法向輪廓與上下鏡射',fontsize=18,color='#173d52',y=.98)
    fig.text(.5,.025,'沿各自水平孔軸射線量測；非正面投影。以 0.3 mm 網格離散後，實際邊緣容許小幅偏差。',ha='center',fontsize=10,color='#526e7f')
    fig.subplots_adjust(top=.84,bottom=.23,left=.07,right=.98,wspace=.26);fig.savefig(ROOT/'output/opening_mesh_check_v4.png',dpi=180);plt.close(fig)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--mesh',action='store_true');p.add_argument('--mesh-path',default='output/STL/Capoo_Body.stl');args=p.parse_args()
    path=ROOT/args.mesh_path;mesh=trimesh.load_mesh(path,process=True);report=check_design(mesh)
    if args.mesh:check_mesh(report,mesh,path)
    (ROOT/'output/opening_symmetry_v4.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    if args.mesh:print(json.dumps({k:{a:b for a,b in v.items() if not a.startswith('rows_')} for k,v in report['actual_mesh_aperture']['sides'].items()},indent=2))
