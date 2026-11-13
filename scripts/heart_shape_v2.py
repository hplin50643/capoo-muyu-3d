"""Photo-fitted, continuously puffed heart for the Capoo mallet.

The outline was measured from the supplied upright product photograph, mirrored
for symmetry and fitted by a 12-harmonic radial curve (0.52 reference-pixel RMS
before restoring the small lower arc hidden by the shaft).
It is the shallow-notched, round-bottom heart visible in the photo, rather than
a conventional pointed heart. No external photo is required to regenerate it.

Coordinates: x across heart; +y toward shaft; +z toward the white smile.
The front face is a continuous ellipsoidal dome. Only the underside has a tiny
flat bed contact. make_head() returns a manifold3d Manifold; surface_z() gives
the top surface for constructing a surface-following logo.
"""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'.tools/pythonlibs'))
import numpy as np
import trimesh
import manifold3d as mf

# Nonzero coefficients survive x-reflection averaging. Pixel units are retained
# here so that the trace-to-surface derivation remains reproducible.
COEFF=np.array([123.38478014737677,
 0,-5.614907136380867,12.956976494383348,0,
 0,-8.627274450344062,-3.689031831606664,0,
 0,.4579635858892514,1.6587141355534585,0,
 0,-.1694204795376281,-1.4188499368050023,0,
 0,.16583664662381556,.7145238934399905,0,
 0,-.04848072557349352,-.47346998032952137,0])
WIDTH=34.0
DEPTH=20.0
FLAT_CUT=.15

def radius_reference(theta):
    theta=np.asarray(theta)
    r=np.zeros_like(theta,dtype=float)+COEFF[0]
    for k in range(1,13):r+=COEFF[2*k-1]*np.cos(k*theta)+COEFF[2*k]*np.sin(k*theta)
    # The wooden shaft occludes a short strip of the photographed lower rim.
    # Continue that hidden segment as the broad convex ellipse suggested by
    # the visible lower side arcs, avoiding a false second notch at the stem.
    delta=np.abs(np.arctan2(np.sin(theta-np.pi/2),np.cos(theta-np.pi/2)))
    blend=np.clip((.60-delta)/.22,0,1)
    blend=blend*blend*(3-2*blend)
    bottom=1/np.sqrt(np.cos(theta)**2/130.0**2+np.sin(theta)**2/112.0**2)
    r=r*(1-blend)+bottom*blend
    return r

_t=np.linspace(-np.pi,np.pi,16384,endpoint=False)
_r=radius_reference(_t)
SCALE=WIDTH/(2*np.max(_r*np.cos(_t)))
CENTER_Y=-np.min(_r*np.sin(_t))*SCALE
LENGTH=(np.max(_r*np.sin(_t))-np.min(_r*np.sin(_t)))*SCALE
EQUATOR_Z=DEPTH/2-FLAT_CUT

def outline(n=512):
    t=np.linspace(-np.pi,np.pi,n,endpoint=False)
    r=radius_reference(t)*SCALE
    return np.c_[r*np.cos(t),CENTER_Y+r*np.sin(t)]

def base_radius(theta):
    # The central face is ellipsoidal. Blend the shallow two-lobe outline into
    # the outer rim only, so a top notch does not crease the whole smile face.
    return 1/np.sqrt(np.cos(theta)**2/(WIDTH/2)**2+np.sin(theta)**2/(LENGTH/2)**2)

def surface_z(x,y):
    """Upper dome height in mm; returns NaN outside the measured heart outline."""
    x,y=np.asarray(x,dtype=float),np.asarray(y,dtype=float)-CENTER_Y
    theta=np.arctan2(y,x)
    distance=np.hypot(x,y);outer=radius_reference(theta)*SCALE;base=base_radius(theta)
    low=np.zeros_like(distance);high=np.ones_like(distance)
    for _ in range(32):
        mid=(low+high)/2
        value=mid*(base+(outer-base)*mid**3)
        low=np.where(value<distance,mid,low);high=np.where(value>=distance,mid,high)
    rho=(low+high)/2
    with np.errstate(invalid='ignore'):
        return np.where(distance<=outer,EQUATOR_Z+DEPTH/2*np.sqrt(1-rho*rho),np.nan)

def to_trimesh(solid):
    g=solid.to_mesh64()
    return trimesh.Trimesh(np.asarray(g.vert_properties)[:,:3],np.asarray(g.tri_verts),process=False)

def make_head(azimuth_segments=320,latitude_segments=128):
    t=np.linspace(-np.pi,np.pi,azimuth_segments,endpoint=False)
    r=radius_reference(t)*SCALE
    p=np.linspace(0,np.pi,latitude_segments+1)[1:-1]
    s=np.sin(p)[:,None];base=base_radius(t)
    ring_r=s*(base[None,:]+(r-base)[None,:]*s**3)
    rings=np.stack([ring_r*np.cos(t)[None,:],
                    CENTER_Y+ring_r*np.sin(t)[None,:],
                    np.broadcast_to(DEPTH/2+DEPTH/2*np.cos(p)[:,None],(len(p),len(t)))],axis=2)
    vertices=np.vstack([[0,CENTER_Y,DEPTH],rings.reshape(-1,3),[0,CENTER_Y,0]])
    n=azimuth_segments; ring_count=len(p); bottom=len(vertices)-1
    faces=[]
    for j in range(n):faces.append([0,1+j,1+(j+1)%n])
    for i in range(ring_count-1):
        a=1+i*n;b=a+n
        for j in range(n):
            j1=(j+1)%n
            faces.extend([[a+j,b+j,a+j1],[a+j1,b+j,b+j1]])
    last=1+(ring_count-1)*n
    for j in range(n):faces.append([last+j,bottom,last+(j+1)%n])
    mesh=trimesh.Trimesh(vertices,np.asarray(faces),process=False)
    if mesh.volume<0:mesh.invert()
    assert mesh.is_watertight and mesh.is_winding_consistent
    solid=mf.Manifold(mf.Mesh64(np.ascontiguousarray(mesh.vertices,dtype=np.float64),np.ascontiguousarray(mesh.faces,dtype=np.uint64)))
    solid=solid^mf.Manifold.cube((80,80,40)).translate((-40,-20,FLAT_CUT))
    solid=solid.translate((0,0,-FLAT_CUT)).as_original().simplify(.005)
    assert solid.status()==mf.Error.NoError
    return solid

def make_front_skin(head=None,relief=.35,embed=.9):
    """Surface-following material layer; intersect with a logo XY prism."""
    if head is None:head=make_head()
    return (head.translate((0,0,relief))-head.translate((0,0,-embed)))^mf.Manifold.cube((80,80,30)).translate((-40,-20,EQUATOR_Z))

def render_preview():
    import pyvista as pv
    from PIL import Image,ImageDraw,ImageFont
    solid=make_head();mesh=to_trimesh(solid)
    folder=ROOT/'build';folder.mkdir(exist_ok=True)
    mesh.export(folder/'heart_v2.stl')
    v=pv.PolyData(mesh.vertices,np.c_[np.full(len(mesh.faces),3),mesh.faces].ravel())
    card=Image.new('RGB',(1800,700),'#edf3f5')
    views=[('Photo-fitted front',(0,CENTER_Y,100),(0,-1,0)),
           ('Puffed three-quarter',(45,-28,52),(0,0,1)),
           ('Continuous rounded depth',(60,CENTER_Y,9.4),(0,0,1))]
    for i,(name,eye,up) in enumerate(views):
        plot=pv.Plotter(off_screen=True,window_size=(600,600));plot.set_background('#edf3f5')
        plot.add_mesh(v,color='#F34F70',smooth_shading=True,specular=.2,specular_power=50,ambient=.25)
        plot.camera_position=[eye,(0,CENTER_Y,9.4),up];plot.enable_parallel_projection();plot.reset_camera();plot.camera.zoom(1.25)
        pixels=plot.screenshot(return_img=True);plot.close();card.paste(Image.fromarray(pixels),(i*600,60))
        d=ImageDraw.Draw(card);font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',25);d.text((i*600+20,20),name,font=font,fill='#183849')
    card.save(folder/'heart_v2_preview.png')
    print({'bounds':mesh.bounds.tolist(),'size_mm':mesh.extents.tolist(),'watertight':mesh.is_watertight,'surface_center_z':float(surface_z(0,CENTER_Y)),'equator_z':EQUATOR_Z})

if __name__=='__main__':render_preview()
