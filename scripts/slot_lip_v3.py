"""Rounded acoustic-slot geometry in millimetres.

Production uses rounded_envelope_field to sample shell and lip together,
avoiding the tangent seam from separately meshed surfaces. The standalone
cutter is retained as an alternative for explicit Boolean workflows.
"""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'.tools/pythonlibs'))
import numpy as np
import trimesh
import manifold3d as m
from skimage.measure import marching_cubes
from shapely import contains_xy,distance,points

def rounded_envelope_field(x,y,z,poly,outer_sdf,radius=.8,front=-60.,back=-8.):
    """One implicit surface for the shell and lip, avoiding a CSG seam.

    Uses a rounded intersection of the exterior envelope with the complement
    of the slot. Both surfaces share one marching-cubes sampling grid. Negative
    values are solid; the chamber and the flat bottom are subtracted later.
    """
    xx,zz=np.meshgrid(x[:,0,0],z[0,0,:],indexing='ij')
    ds=np.asarray(distance(points(xx,zz),poly.boundary),dtype=np.float32)
    ds[contains_xy(poly,xx,zz)]*=-1
    field=np.empty((x.shape[0],y.shape[1],z.shape[2]),dtype=np.float32)
    eps=.12
    for j in range(0,y.shape[1],20):
        Y=y[:,j:j+20,:]
        phi=outer_sdf(x,Y,z)
        gx=(outer_sdf(x+eps,Y,z)-outer_sdf(x-eps,Y,z))/(2*eps)
        gy=(outer_sdf(x,Y+eps,z)-outer_sdf(x,Y-eps,z))/(2*eps)
        gz=(outer_sdf(x,Y,z+eps)-outer_sdf(x,Y,z-eps))/(2*eps)
        a=phi/np.maximum(np.sqrt(gx*gx+gy*gy+gz*gz),.1)
        b=-np.maximum(ds[:,None,:],np.maximum(front-Y,Y-back))
        # Rounded intersection: a quarter circle joins a=0 and b=0 at r.
        u=np.maximum(a+radius,0);v=np.maximum(b+radius,0)
        field[:,j:j+20,:]=np.minimum(-radius,np.maximum(a,b))+np.sqrt(u*u+v*v)
    return field

def _manifold(mesh):
    return m.Manifold(m.Mesh64(np.ascontiguousarray(mesh.vertices,dtype=np.float64),np.ascontiguousarray(mesh.faces,dtype=np.uint64)))

def _original_cutter(poly,front,back):
    mesh=trimesh.creation.extrude_polygon(poly,back-front,engine='earcut')
    mesh.apply_transform(np.array([[1,0,0,0],[0,0,-1,back],[0,1,0,0],[0,0,0,1]],dtype=float))
    return _manifold(mesh)

def rounded_slot_cutter(poly,outer_sdf,radius=.8,step=.22,front=-60.,back=-8.):
    """Return a watertight Manifold cutter with a rounded exterior slot lip.

    poly uses (x,z) coordinates; outer_sdf(x,y,z) is negative in the body's
    external envelope and must accept broadcast NumPy arrays. This helper does
    not alter the body, inner chamber, cap seats, or color parts itself.

    At the external surface the slot expands by radius. At depth radius the
    expansion is zero, tracing a quarter-circle in local distance coordinates.
    Radius is approximate because the source body is meshed and its implicit
    function is gradient-normalized rather than a globally exact 3D SDF.
    """
    if poly.geom_type!='Polygon' or not poly.is_valid:raise ValueError('Expected one valid Polygon')
    if not (radius>0 and 0<step<=radius/3 and front<back):raise ValueError('Require radius>0, 0<step<=radius/3, front<back')
    x0,z0,x1,z1=poly.bounds
    pad=radius+2*step
    x=np.arange(x0-pad,x1+pad+step*.51,step,dtype=np.float32)
    y=np.arange(front-2*step,back+2*step+step*.51,step,dtype=np.float32)
    z=np.arange(z0-pad,z1+pad+step*.51,step,dtype=np.float32)
    xx,zz=np.meshgrid(x,z,indexing='ij')
    ds=np.asarray(distance(points(xx,zz),poly.boundary),dtype=np.float32)
    ds[contains_xy(poly,xx,zz)]*=-1
    field=np.empty((len(x),len(y),len(z)),dtype=np.float32)
    X=x[:,None,None];Z=z[None,None,:];eps=.12
    for j in range(0,len(y),24):
        Y=y[None,j:j+24,None]
        phi=outer_sdf(X,Y,Z)
        gx=(outer_sdf(X+eps,Y,Z)-outer_sdf(X-eps,Y,Z))/(2*eps)
        gy=(outer_sdf(X,Y+eps,Z)-outer_sdf(X,Y-eps,Z))/(2*eps)
        gz=(outer_sdf(X,Y,Z+eps)-outer_sdf(X,Y,Z-eps))/(2*eps)
        grad=np.maximum(np.sqrt(gx*gx+gy*gy+gz*gz),.1)
        depth=np.clip(-phi/grad,0,radius)
        widen=radius-np.sqrt(np.maximum(radius*radius-(radius-depth)**2,0))
        field[:,j:j+24,:]=np.maximum(ds[:,None,:]-widen,np.maximum(front-Y,Y-back))
    v,f,_,_=marching_cubes(field,0,spacing=(step,step,step),allow_degenerate=False)
    v+=np.array([x[0],y[0],z[0]])
    mesh=trimesh.Trimesh(v,f,process=True)
    if mesh.volume<0:mesh.invert()
    rounded=_manifold(mesh).as_original().set_tolerance(.0002).simplify(.006)
    original=_original_cutter(poly,front,back)
    # Exact original cutter protects the inside slot from voxel undercut errors.
    cutter=rounded+original
    assert cutter.status()==m.Error.NoError
    assert (original-cutter).volume()<1e-8
    return cutter
